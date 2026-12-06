"""Dormant database schema for a future multiplayer release.

This app deliberately has no views, URLs, admin registrations, or services.
The tables are not a playable or enabled feature.
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class FutureMatch(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        OPEN = "open", "Abierta"
        LOCKED = "locked", "Cerrada"
        SETTLED = "settled", "Liquidada"
        CANCELLED = "cancelled", "Cancelada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    settlement_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    game = models.ForeignKey("games.Game", on_delete=models.PROTECT, related_name="future_matches")
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_future_matches",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    stake = models.PositiveBigIntegerField()
    min_players = models.PositiveSmallIntegerField(default=2)
    max_players = models.PositiveSmallIntegerField(default=2)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "-id")
        constraints = [
            models.CheckConstraint(condition=Q(stake__gt=0), name="future_match_stake_positive"),
            models.CheckConstraint(condition=Q(min_players__gte=2), name="future_match_min_players_gte2"),
            models.CheckConstraint(condition=Q(max_players__gte=models.F("min_players")), name="future_match_max_gte_min"),
        ]


class MatchPlayer(models.Model):
    class Status(models.TextChoices):
        JOINED = "joined", "Unido"
        READY = "ready", "Confirmado"
        SETTLED = "settled", "Liquidado"
        WITHDRAWN = "withdrawn", "Retirado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    match = models.ForeignKey(FutureMatch, on_delete=models.PROTECT, related_name="participants")
    player = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="future_match_participations",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.JOINED)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("joined_at", "id")
        constraints = [
            models.UniqueConstraint(fields=("match", "player"), name="future_match_player_unique"),
        ]
        indexes = [
            models.Index(fields=("player", "joined_at"), name="future_match_player_time_idx"),
        ]


class MatchBet(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pendiente"
        LOCKED = "locked", "Cerrada"
        SETTLED = "settled", "Liquidada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    settlement_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    participant = models.OneToOneField(MatchPlayer, on_delete=models.PROTECT, related_name="bet")
    amount = models.PositiveBigIntegerField()
    selection = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "id")
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="future_match_bet_amount_positive"),
        ]

