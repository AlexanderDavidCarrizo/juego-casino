from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class ProtectedWalletQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("El saldo solo puede cambiarse mediante los servicios de billetera.")

    def delete(self):
        raise ValidationError("Las billeteras forman parte del historial permanente y no se pueden borrar.")


class WalletManager(models.Manager.from_queryset(ProtectedWalletQuerySet)):
    pass


class Wallet(models.Model):
    objects = WalletManager()

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="wallet",
    )
    balance = models.BigIntegerField(default=0)
    reserved = models.BigIntegerField(default=0)
    total_bet = models.BigIntegerField(default=0)
    total_won = models.BigIntegerField(default=0)
    total_lost = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(balance__gte=0), name="wallet_balance_nonnegative"),
            models.CheckConstraint(condition=Q(reserved__gte=0), name="wallet_reserved_nonnegative"),
            models.CheckConstraint(condition=Q(total_bet__gte=0), name="wallet_total_bet_nonnegative"),
            models.CheckConstraint(condition=Q(total_won__gte=0), name="wallet_total_won_nonnegative"),
            models.CheckConstraint(condition=Q(total_lost__gte=0), name="wallet_total_lost_nonnegative"),
        ]

    def __str__(self):
        return f"Billetera de {self.owner.username}"

    def delete(self, *args, **kwargs):
        raise ValidationError("Las billeteras forman parte del historial permanente y no se pueden borrar.")
