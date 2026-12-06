import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("games", "0003_immutable_game_history"),
    ]

    operations = [
        migrations.CreateModel(
            name="FutureMatch",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("settlement_token", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("status", models.CharField(choices=[("draft", "Borrador"), ("open", "Abierta"), ("locked", "Cerrada"), ("settled", "Liquidada"), ("cancelled", "Cancelada")], default="draft", max_length=16)),
                ("stake", models.PositiveBigIntegerField()),
                ("min_players", models.PositiveSmallIntegerField(default=2)),
                ("max_players", models.PositiveSmallIntegerField(default=2)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("creator", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_future_matches", to=settings.AUTH_USER_MODEL)),
                ("game", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="future_matches", to="games.game")),
            ],
            options={"ordering": ("-created_at", "-id")},
        ),
        migrations.CreateModel(
            name="MatchPlayer",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("status", models.CharField(choices=[("joined", "Unido"), ("ready", "Confirmado"), ("settled", "Liquidado"), ("withdrawn", "Retirado")], default="joined", max_length=16)),
                ("joined_at", models.DateTimeField(auto_now_add=True)),
                ("match", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="participants", to="multiplayer.futurematch")),
                ("player", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="future_match_participations", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("joined_at", "id")},
        ),
        migrations.CreateModel(
            name="MatchBet",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("settlement_token", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("amount", models.PositiveBigIntegerField()),
                ("selection", models.JSONField(default=dict)),
                ("status", models.CharField(choices=[("pending", "Pendiente"), ("locked", "Cerrada"), ("settled", "Liquidada")], default="pending", max_length=16)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("participant", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="bet", to="multiplayer.matchplayer")),
            ],
            options={"ordering": ("created_at", "id")},
        ),
        migrations.AddConstraint(
            model_name="futurematch",
            constraint=models.CheckConstraint(condition=models.Q(("stake__gt", 0)), name="future_match_stake_positive"),
        ),
        migrations.AddConstraint(
            model_name="futurematch",
            constraint=models.CheckConstraint(condition=models.Q(("min_players__gte", 2)), name="future_match_min_players_gte2"),
        ),
        migrations.AddConstraint(
            model_name="futurematch",
            constraint=models.CheckConstraint(condition=models.Q(("max_players__gte", models.F("min_players"))), name="future_match_max_gte_min"),
        ),
        migrations.AddConstraint(
            model_name="matchplayer",
            constraint=models.UniqueConstraint(fields=("match", "player"), name="future_match_player_unique"),
        ),
        migrations.AddIndex(
            model_name="matchplayer",
            index=models.Index(fields=["player", "joined_at"], name="future_match_player_time_idx"),
        ),
        migrations.AddConstraint(
            model_name="matchbet",
            constraint=models.CheckConstraint(condition=models.Q(("amount__gt", 0)), name="future_match_bet_amount_positive"),
        ),
    ]
