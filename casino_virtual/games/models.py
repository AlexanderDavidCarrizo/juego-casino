import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class ImmutableGameHistoryQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("El historial de partidas es inmutable.")

    def delete(self):
        raise ValidationError("No se puede borrar el historial de partidas.")


class ImmutableGameHistoryManager(models.Manager.from_queryset(ImmutableGameHistoryQuerySet)):
    pass


class Game(models.Model):
    code = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=80)
    is_enabled = models.BooleanField(default=True)
    rules = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)

    def __str__(self):
        return self.name


class GameSession(models.Model):
    objects = ImmutableGameHistoryManager()

    class Status(models.TextChoices):
        SETTLED = "settled", "Finalizada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    player = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="game_sessions",
    )
    game = models.ForeignKey(Game, on_delete=models.PROTECT, related_name="sessions")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SETTLED)
    stake = models.PositiveBigIntegerField()
    payout = models.PositiveBigIntegerField(default=0)
    net_result = models.BigIntegerField(default=0)
    bet_selection = models.JSONField(default=dict)
    played_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-played_at", "-id")
        indexes = [models.Index(fields=("player", "played_at"), name="game_player_played_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(stake__gt=0), name="game_stake_positive"),
            models.CheckConstraint(condition=Q(payout__gte=0), name="game_payout_nonnegative"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Las sesiones de juego son inmutables.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("No se pueden borrar sesiones de juego.")


class Bet(models.Model):
    objects = ImmutableGameHistoryManager()

    BET_TYPES = [
        ("number", "Número"), ("color", "Color"), ("parity", "Paridad"),
        ("half", "Mitad"), ("dozen", "Docena"), ("spin", "Giro"),
        ("under_7", "Menos de 7"), ("exact_7", "Exactamente 7"), ("over_7", "Más de 7"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.OneToOneField(GameSession, on_delete=models.PROTECT, related_name="bet")
    bet_type = models.CharField(max_length=24, choices=BET_TYPES)
    selection = models.CharField(max_length=32)
    amount = models.PositiveBigIntegerField()
    payout = models.PositiveBigIntegerField(default=0)
    won = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="game_bet_amount_positive"),
            models.CheckConstraint(condition=Q(payout__gte=0), name="game_bet_payout_nonnegative"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Las apuestas son inmutables.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("No se pueden borrar apuestas.")


class GameResult(models.Model):
    objects = ImmutableGameHistoryManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.OneToOneField(GameSession, on_delete=models.PROTECT, related_name="result")
    outcome = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Los resultados de juego son inmutables.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("No se pueden borrar resultados de juego.")
