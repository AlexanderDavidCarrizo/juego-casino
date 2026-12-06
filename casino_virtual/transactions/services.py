import uuid

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from accounts.models import User
from accounts.permissions import manageable_accounts
from wallets.models import Wallet
from audit.services import record_action

from .models import Transaction


class InsufficientBalance(Exception):
    pass


class IdempotencyConflict(Exception):
    pass


def _validate_adjustment(actor, player, amount, direction, reason):
    if not actor.is_active or actor.role not in {User.Role.CEO, User.Role.ADMIN}:
        raise PermissionDenied("El usuario no puede realizar ajustes de saldo.")
    if player.role != User.Role.PLAYER or not player.is_active:
        raise PermissionDenied("Solo se puede ajustar una cuenta de jugador activa.")
    if not manageable_accounts(actor).filter(pk=player.pk).exists():
        raise PermissionDenied("El jugador no pertenece al alcance de este usuario.")
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise ValidationError("El importe debe ser un entero positivo de fichas.")
    if direction not in {Transaction.Type.CREDIT, Transaction.Type.DEBIT}:
        raise ValidationError("El tipo de ajuste no es válido.")
    reason = reason.strip()
    if not reason or len(reason) > 500:
        raise ValidationError("Indicá un motivo de hasta 500 caracteres.")
    return reason


def _same_operation(existing, wallet, actor, amount, direction, reason):
    if (
        existing.wallet_id != wallet.pk
        or existing.actor_id != actor.pk
        or existing.amount != amount
        or existing.transaction_type != direction
        or existing.reason != reason
    ):
        raise IdempotencyConflict("El identificador de operación ya se usó con otros datos.")
    return existing


def adjust_player_balance(*, actor, player, amount, direction, reason, operation_id=None, request=None):
    """Atomically adjust available chips, with row locking and idempotent replay."""
    reason = _validate_adjustment(actor, player, amount, direction, reason)
    try:
        operation_id = uuid.UUID(str(operation_id)) if operation_id else uuid.uuid4()
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError("El identificador de operación no es válido.") from exc

    try:
        with transaction.atomic():
            wallet = Wallet.objects.select_for_update().get(owner=player)
            existing = Transaction.objects.filter(operation_id=operation_id).first()
            if existing:
                return _same_operation(existing, wallet, actor, amount, direction, reason)

            before = wallet.balance
            after = before + amount if direction == Transaction.Type.CREDIT else before - amount
            if after < 0:
                raise InsufficientBalance("El jugador no tiene fichas disponibles suficientes.")

            wallet.balance = after
            wallet.save(update_fields=("balance", "updated_at"))
            entry = Transaction.objects.create(
                operation_id=operation_id,
                wallet=wallet,
                actor=actor,
                transaction_type=direction,
                amount=amount,
                balance_before=before,
                balance_after=after,
                reserved_before=wallet.reserved,
                reserved_after=wallet.reserved,
                reason=reason,
            )
            record_action(
                actor=actor,
                action="wallet.balance_adjusted",
                target=player,
                details={
                    "direction": direction,
                    "amount": amount,
                    "balance_before": before,
                    "balance_after": after,
                    "reason": reason,
                },
                request=request,
            )
            return entry
    except IntegrityError:
        existing = Transaction.objects.filter(operation_id=operation_id).first()
        if existing:
            wallet = Wallet.objects.get(owner=player)
            return _same_operation(existing, wallet, actor, amount, direction, reason)
        raise
