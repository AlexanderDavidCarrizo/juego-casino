import uuid

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from accounts.permissions import manageable_accounts
from transactions.models import Transaction
from transactions.services import IdempotencyConflict, InsufficientBalance
from wallets.models import Wallet
from audit.services import record_action

from .models import DepositRequest, WithdrawalRequest


class InvalidRequestTransition(Exception):
    pass


class RequestConflict(Exception):
    pass


REQUEST_MODELS = {
    "deposit": DepositRequest,
    "withdrawal": WithdrawalRequest,
}


def _validate_player(player, amount):
    if player.role != User.Role.PLAYER or not player.is_active:
        raise PermissionDenied("Solo los jugadores activos pueden solicitar movimientos.")
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise ValidationError("El importe debe ser un entero positivo de fichas.")


def _validated_token(token):
    try:
        return uuid.UUID(str(token)) if token else uuid.uuid4()
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError("El identificador de solicitud no es válido.") from exc


def _resolve_duplicate(existing, player, amount):
    if existing.player_id != player.pk or existing.amount != amount:
        raise RequestConflict("El identificador ya se usó para otra solicitud.")
    return existing


def _return_duplicate_after_race(model, token, player, amount, error):
    existing = model.objects.filter(request_token=token).first()
    if existing:
        return _resolve_duplicate(existing, player, amount)
    raise error


def submit_deposit_request(*, player, amount, request_token=None, http_request=None):
    _validate_player(player, amount)
    token = _validated_token(request_token)
    try:
        with transaction.atomic():
            existing = DepositRequest.objects.filter(request_token=token).first()
            if existing:
                return _resolve_duplicate(existing, player, amount)
            request = DepositRequest.objects.create(
                player=player,
                amount=amount,
                request_token=token,
            )
            record_action(
                actor=player,
                action="request.submitted",
                target=request,
                details={"kind": "deposit", "amount": amount},
                request=http_request,
            )
            return request
    except IntegrityError as exc:
        return _return_duplicate_after_race(DepositRequest, token, player, amount, exc)


def submit_withdrawal_request(*, player, amount, request_token=None, http_request=None):
    _validate_player(player, amount)
    token = _validated_token(request_token)
    try:
        with transaction.atomic():
            wallet = Wallet.objects.select_for_update().get(owner=player)
            existing = WithdrawalRequest.objects.filter(request_token=token).first()
            if existing:
                return _resolve_duplicate(existing, player, amount)
            if wallet.balance < amount:
                raise InsufficientBalance("No tenés suficientes fichas disponibles para reservar.")

            request = WithdrawalRequest(
                player=player,
                amount=amount,
                request_token=token,
            )
            balance_before = wallet.balance
            reserved_before = wallet.reserved
            wallet.balance -= amount
            wallet.reserved += amount
            wallet.save(update_fields=("balance", "reserved", "updated_at"))
            request.save()
            Transaction.objects.create(
                operation_id=uuid.uuid5(request.pk, "withdrawal-reserve"),
                wallet=wallet,
                actor=player,
                transaction_type=Transaction.Type.RESERVE,
                amount=amount,
                balance_before=balance_before,
                balance_after=wallet.balance,
                reserved_before=reserved_before,
                reserved_after=wallet.reserved,
                reason=f"Reserva para retiro {request.pk}",
            )
            record_action(
                actor=player,
                action="request.submitted",
                target=request,
                details={"kind": "withdrawal", "amount": amount},
                request=http_request,
            )
            return request
    except IntegrityError as exc:
        return _return_duplicate_after_race(WithdrawalRequest, token, player, amount, exc)


def _authorize_reviewer(actor, request):
    if not actor.is_active or actor.role not in {User.Role.CEO, User.Role.ADMIN}:
        raise PermissionDenied("El usuario no puede gestionar solicitudes.")
    if request.player.role != User.Role.PLAYER:
        raise PermissionDenied
    if not manageable_accounts(actor).filter(pk=request.player_id).exists():
        raise PermissionDenied("La solicitud pertenece a otro administrador.")


def _request_model(request_kind):
    try:
        return REQUEST_MODELS[request_kind]
    except KeyError as exc:
        raise ValidationError("El tipo de solicitud no es válido.") from exc


def _record_wallet_change(*, request, actor, transaction_type, amount, reason, release=False, complete=False):
    wallet = Wallet.objects.select_for_update().get(owner=request.player)
    if release:
        if wallet.reserved < amount:
            raise InvalidRequestTransition("La reserva de fichas no coincide con la solicitud.")
        balance_before = wallet.balance
        reserved_before = wallet.reserved
        wallet.balance += amount
        wallet.reserved -= amount
    elif complete:
        if wallet.reserved < amount:
            raise InvalidRequestTransition("La reserva de fichas no coincide con la solicitud.")
        balance_before = wallet.balance
        reserved_before = wallet.reserved
        wallet.reserved -= amount
    else:
        balance_before = wallet.balance
        reserved_before = wallet.reserved
        wallet.balance += amount

    wallet.save(update_fields=("balance", "reserved", "updated_at"))
    return Transaction.objects.create(
        operation_id=uuid.uuid5(request.pk, transaction_type),
        wallet=wallet,
        actor=actor,
        transaction_type=transaction_type,
        amount=amount,
        balance_before=balance_before,
        balance_after=wallet.balance,
        reserved_before=reserved_before,
        reserved_after=wallet.reserved,
        reason=reason,
    )


def review_request(*, actor, request_kind, request_id, action, note="", http_request=None):
    model = _request_model(request_kind)
    note = note.strip()
    if len(note) > 500:
        raise ValidationError("La nota puede tener hasta 500 caracteres.")
    if action == "reject" and not note:
        raise ValidationError("Indicá un motivo para rechazar la solicitud.")

    with transaction.atomic():
        request = model.objects.select_for_update().select_related("player").get(pk=request_id)
        _authorize_reviewer(actor, request)
        now = timezone.now()

        if action == "approve":
            if request.status == model.Status.APPROVED:
                return request
            if request.status != model.Status.PENDING:
                raise InvalidRequestTransition("Solo se pueden aprobar solicitudes pendientes.")
            request.status = model.Status.APPROVED
            request.decided_by = actor
            request.decided_at = now
            request.review_note = note
        elif action == "reject":
            if request.status == model.Status.REJECTED:
                return request
            if request.status not in {model.Status.PENDING, model.Status.APPROVED}:
                raise InvalidRequestTransition("La solicitud ya no se puede rechazar.")
            if request_kind == "withdrawal":
                _record_wallet_change(
                    request=request,
                    actor=actor,
                    transaction_type=Transaction.Type.RELEASE,
                    amount=request.amount,
                    reason=f"Devolución por rechazo de retiro {request.pk}",
                    release=True,
                )
            request.status = model.Status.REJECTED
            request.decided_by = actor
            request.decided_at = now
            request.review_note = note
        elif action == "complete":
            if request.status == model.Status.COMPLETED:
                return request
            if request.status != model.Status.APPROVED:
                raise InvalidRequestTransition("La solicitud debe estar aprobada antes de completarse.")
            transaction_type = (
                Transaction.Type.DEPOSIT
                if request_kind == "deposit"
                else Transaction.Type.WITHDRAWAL
            )
            _record_wallet_change(
                request=request,
                actor=actor,
                transaction_type=transaction_type,
                amount=request.amount,
                reason=f"Solicitud de {request_kind} completada {request.pk}",
                complete=request_kind == "withdrawal",
            )
            request.status = model.Status.COMPLETED
            request.completed_by = actor
            request.completed_at = now
            if note:
                request.review_note = note
        else:
            raise ValidationError("La acción no es válida.")

        request.save(
            update_fields=(
                "status",
                "decided_by",
                "decided_at",
                "completed_by",
                "completed_at",
                "review_note",
            )
        )
        record_action(
            actor=actor,
            action={"approve": "request.approved", "reject": "request.rejected", "complete": "request.completed"}[action],
            target=request,
            details={"kind": request_kind, "amount": request.amount, "status": request.status},
            request=http_request,
        )
        return request


def cancel_request(*, player, request_kind, request_id, http_request=None):
    model = _request_model(request_kind)
    with transaction.atomic():
        request = model.objects.select_for_update().select_related("player").get(pk=request_id)
        if request.player_id != player.pk or player.role != User.Role.PLAYER or not player.is_active:
            raise PermissionDenied
        if request.status == model.Status.CANCELLED:
            return request
        if request.status not in {model.Status.PENDING, model.Status.APPROVED}:
            raise InvalidRequestTransition("La solicitud ya no se puede cancelar.")
        if request_kind == "withdrawal":
            _record_wallet_change(
                request=request,
                actor=player,
                transaction_type=Transaction.Type.RELEASE,
                amount=request.amount,
                reason=f"Devolución por cancelación de retiro {request.pk}",
                release=True,
            )
        request.status = model.Status.CANCELLED
        request.decided_by = player
        request.decided_at = timezone.now()
        request.save(update_fields=("status", "decided_by", "decided_at"))
        record_action(
            actor=player,
            action="request.cancelled",
            target=request,
            details={"kind": request_kind, "amount": request.amount},
            request=http_request,
        )
        return request
