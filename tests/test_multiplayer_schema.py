from django.test import TestCase, override_settings

from accounts.models import User
from games.models import Game
from multiplayer.models import FutureMatch, MatchBet, MatchPlayer


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class DormantMultiplayerSchemaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="future-match-admin",
            email="future-match-admin@example.test",
            password="Admin-password-852!",
            role=User.Role.ADMIN,
        )
        cls.player = User.objects.create_user(
            username="future-match-player",
            email="future-match-player@example.test",
            password="Player-password-852!",
            role=User.Role.PLAYER,
            managed_by=cls.admin,
            created_by=cls.admin,
        )

    def test_schema_models_exist_without_any_multiplayer_route(self):
        self.assertTrue(FutureMatch._meta.managed)
        self.assertTrue(MatchPlayer._meta.managed)
        self.assertTrue(MatchBet._meta.managed)
        self.assertEqual(self.client.get("/multiplayer/").status_code, 404)
        self.client.force_login(self.player)
        self.assertEqual(self.client.get("/games/multiplayer/").status_code, 404)

    def test_schema_can_represent_a_draft_without_enabling_a_game(self):
        match = FutureMatch.objects.create(
            game=Game.objects.get(code="roulette"),
            creator=self.player,
            stake=10,
        )
        participant = MatchPlayer.objects.create(match=match, player=self.player)
        wager = MatchBet.objects.create(
            participant=participant,
            amount=10,
            selection={"type": "number", "value": 7},
        )

        self.assertEqual(match.status, FutureMatch.Status.DRAFT)
        self.assertEqual(participant.status, MatchPlayer.Status.JOINED)
        self.assertEqual(wager.status, MatchBet.Status.PENDING)
        self.assertTrue(Game.objects.get(code="roulette").is_enabled)
