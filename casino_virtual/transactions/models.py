import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from wallets.models import Wallet


class ImmutableTransactionQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("El historial de movimientos es inmutable.")

    def delete(self):
        raise ValidationError("No se pueden borrar movimientos del historial.")


class ImmutableTransactionManager(models.Manager.from_queryset(ImmutableTransactionQuerySet)):
    pass


class Transaction(models.Model):
    objects = ImmutableTransactionManager()

    class Type(models.TextChoices):
        CREDIT = "credit", "Carga administrativa"
        DEBIT = "debit", "Descuento administrativo"
        BET = "bet", "Apuesta"
        WIN = "win", "Premio"
        LOSS = "loss", "Pérdida"
        RESERVE = "reserve", "Reserva"
        RELEASE = "release", "Devolución de reserva"
        DEPOSIT = "deposit", "Carga completada"
        WITHDRAWAL = "withdrawal", "Retiro completado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    operation_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="transactions")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="wallet_transactions",
    )
    transaction_type = models.CharField(max_length=16, choices=Type.choices)
    amount = models.PositiveBigIntegerField()
    balance_before = models.BigIntegerField()
    balance_after = models.BigIntegerField()
    reserved_before = models.BigIntegerField(default=0)
    reserved_after = models.BigIntegerField(default=0)
    reason = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = [models.Index(fields=("wallet", "created_at"), name="txn_wallet_created_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="txn_amount_positive"),
            models.CheckConstraint(condition=Q(balance_before__gte=0), name="txn_before_nonnegative"),
            models.CheckConstraint(condition=Q(balance_after__gte=0), name="txn_after_nonnegative"),
            models.CheckConstraint(condition=Q(reserved_before__gte=0), name="txn_reserved_before_nonnegative"),
            models.CheckConstraint(condition=Q(reserved_after__gte=0), name="txn_reserved_after_nonnegative"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("El historial de movimientos es inmutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("No se pueden borrar movimientos del historial.")

    def __str__(self):
        return f"{self.get_transaction_type_display()} · {self.amount} fichas"
