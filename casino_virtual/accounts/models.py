from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone


class ProtectedUserQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError("Las cuentas se desactivan con baja lógica; no se borran físicamente.")


class CasinoUserManager(DjangoUserManager.from_queryset(ProtectedUserQuerySet)):
    use_in_migrations = True

    @transaction.atomic
    def create_user(self, username, email=None, password=None, **extra_fields):
        role = extra_fields.get("role", "player")
        if role == "ceo" or extra_fields.get("is_staff") or extra_fields.get("is_superuser"):
            raise ValueError("Solo createsuperuser puede crear la cuenta CEO.")
        return super().create_user(username, email, password, **extra_fields)

    @transaction.atomic
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        requested_role = extra_fields.setdefault("role", "ceo")
        if requested_role != "ceo":
            raise ValueError("La cuenta superusuario debe tener rol CEO.")
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        CEO = "ceo", "CEO"
        ADMIN = "admin", "Administrador"
        PLAYER = "player", "Jugador"

    role = models.CharField(max_length=16, choices=Role.choices, default=Role.PLAYER)
    created_by = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="created_accounts",
    )
    managed_by = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="managed_players",
    )
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = CasinoUserManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("role",),
                condition=Q(role="ceo"),
                name="accounts_single_ceo_role",
            ),
            models.CheckConstraint(
                condition=Q(is_superuser=False) | Q(role="ceo"),
                name="accounts_only_ceo_superuser",
            ),
            models.CheckConstraint(
                condition=Q(is_staff=False) | Q(role="ceo"),
                name="accounts_only_ceo_staff",
            ),
            models.CheckConstraint(
                condition=~Q(role="ceo") | Q(is_staff=True, is_superuser=True),
                name="accounts_ceo_is_superuser",
            ),
        ]

    def soft_delete(self):
        self.is_active = False
        self.deleted_at = self.deleted_at or timezone.now()
        self.save(update_fields=("is_active", "deleted_at"))

    def restore(self):
        self.is_active = True
        self.deleted_at = None
        self.save(update_fields=("is_active", "deleted_at"))

    def delete(self, *args, **kwargs):
        raise ValidationError("Las cuentas se desactivan con baja lógica; no se borran físicamente.")


class LoginAttempt(models.Model):
    key = models.CharField(max_length=64, unique=True)
    failures = models.PositiveSmallIntegerField(default=0)
    window_started_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=("window_started_at",), name="login_attempt_window_idx")]

