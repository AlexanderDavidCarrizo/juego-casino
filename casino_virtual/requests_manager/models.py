import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class ProtectedRequestQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Las solicitudes deben cambiar de estado mediante el servicio de solicitudes.")

    def delete(self):
        raise ValidationError("Las solicitudes forman parte del historial permanente y no se pueden borrar.")


class RequestManager(models.Manager.from_queryset(ProtectedRequestQuerySet)):
    pass


class ChipRequest(models.Model):
    objects = RequestManager()

    class Status(models.TextChoices):
        PENDING = "pending", "Pendiente"
        APPROVED = "approved", "Aprobada"
        REJECTED = "rejected", "Rechazada"
        COMPLETED = "completed", "Completada"
        CANCELLED = "cancelled", "Cancelada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    player = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="%(class)s_requests",
    )
    amount = models.PositiveBigIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="%(class)s_decisions",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="%(class)s_completions",
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=500, blank=True)

    class Meta:
        abstract = True
        ordering = ("-created_at", "-id")
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="%(class)s_amount_gt0"),
        ]
        indexes = [
            models.Index(
                fields=("player", "status", "created_at"),
                name="%(class)s_ps_idx",
            ),
        ]

    def delete(self, *args, **kwargs):
        raise ValidationError("Las solicitudes forman parte del historial permanente y no se pueden borrar.")


class DepositRequest(ChipRequest):
    class Meta(ChipRequest.Meta):
        abstract = False


class WithdrawalRequest(ChipRequest):
    class Meta(ChipRequest.Meta):
        abstract = False
