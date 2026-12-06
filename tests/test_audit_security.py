from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection, transaction
from django.test import TestCase, override_settings
from django.test import RequestFactory
from django.urls import reverse

from accounts.models import User
from accounts.security import client_ip
from audit.models import AuditLog
from games.models import Bet, GameResult, GameSession
from games.services import play_game
from requests_manager.models import DepositRequest
from requests_manager.services import submit_deposit_request
from transactions.models import Transaction
from transactions.services import adjust_player_balance
from wallets.models import Wallet
from tests.helpers import force_verified_login, post_login


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class AuditAndLoginSecurityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ceo = User.objects.create_superuser(
            username="audit-ceo", email="audit-ceo@example.test", password="Ceo-password-852!",
        )
        cls.admin = User.objects.create_user(
            username="audit-admin", email="audit-admin@example.test", password="Admin-password-852!",
            role=User.Role.ADMIN,
        )
        cls.player = User.objects.create_user(
            username="audit-player", email="audit-player@example.test", password="Player-password-852!",
            role=User.Role.PLAYER, created_by=cls.admin, managed_by=cls.admin,
        )

    def test_failed_login_attempts_are_rate_limited_by_client_ip(self):
        for _ in range(10):
            response = post_login(self.client, "audit-player", "wrong")
            self.assertEqual(response.status_code, 200)
        limited = post_login(self.client, "audit-player", "wrong")
        self.assertContains(limited, "Demasiados intentos")

        self.assertEqual(
            post_login(self.client, "audit-player", "Player-password-852!").status_code,
            200,
        )

    def test_client_ip_uses_trusted_deployment_source(self):
        request = RequestFactory().post(
            "/accounts/login/",
            HTTP_X_REAL_IP="203.0.113.8",
            HTTP_X_FORWARDED_FOR="198.51.100.44",
            REMOTE_ADDR="10.0.0.2",
        )

        with override_settings(VERCEL=True):
            self.assertEqual(client_ip(request), "203.0.113.8")
        with override_settings(VERCEL=False):
            self.assertEqual(client_ip(request), "10.0.0.2")

    def test_successful_login_clears_failed_attempt_counter(self):
        post_login(self.client, "audit-player", "wrong")
        response = post_login(self.client, "audit-player", "Player-password-852!")
        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.client.session.get("_auth_user_id") is None)

    def test_administrative_actions_are_visible_with_role_scoping(self):
        log = AuditLog.objects.create(
            actor=self.admin,
            subject=self.player,
            action="user.updated",
            object_type="accounts.user",
            object_id=str(self.player.pk),
            details={"changed_fields": ["email"]},
        )
        force_verified_login(self.client, self.admin)
        self.assertContains(self.client.get(reverse("audit:history")), "user.updated")

        self.client.force_login(self.player)
        self.assertEqual(self.client.get(reverse("audit:history")).status_code, 403)

        force_verified_login(self.client, self.ceo)
        self.assertContains(self.client.get(reverse("audit:history")), log.object_id)

    def test_audit_records_cannot_be_updated_or_deleted(self):
        log = AuditLog.objects.create(
            actor=self.admin,
            action="wallet.balance_adjusted",
            object_type="accounts.user",
            object_id=str(self.player.pk),
        )
        log.action = "changed"
        with self.assertRaises(ValidationError):
            log.save()
        with self.assertRaises(ValidationError):
            log.delete()
        with self.assertRaises(ValidationError):
            AuditLog.objects.filter(pk=log.pk).update(action="bulk edit")
        with self.assertRaises(ValidationError):
            AuditLog.objects.filter(pk=log.pk).delete()

    def test_postgres_triggers_reject_direct_bulk_history_updates(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL trigger check")
        adjustment = adjust_player_balance(
            actor=self.admin,
            player=self.player,
            amount=100,
            direction=Transaction.Type.CREDIT,
            reason="Trigger test",
        )
        audit = AuditLog.objects.filter(action="wallet.balance_adjusted").get()
        with patch("games.services.secrets.randbelow", return_value=0):
            session = play_game(
                player=self.player,
                game_code="roulette",
                amount=10,
                bet_type="number",
                selection="0",
            )
        chip_request = submit_deposit_request(player=self.player, amount=5)

        updates = [
            (Transaction, adjustment.pk, "reason", "changed"),
            (AuditLog, audit.pk, "action", "changed"),
            (GameSession, session.pk, "stake", 9),
            (Bet, session.bet.pk, "selection", "2"),
            (GameResult, session.result.pk, "outcome", '{"number":2}'),
        ]
        for model, pk, field, value in updates:
            table = connection.ops.quote_name(model._meta.db_table)
            column = connection.ops.quote_name(field)
            with self.subTest(model=model.__name__), self.assertRaises(DatabaseError):
                with transaction.atomic(), connection.cursor() as cursor:
                    cursor.execute(f"UPDATE {table} SET {column} = %s WHERE id = %s", [value, pk])

        deletes = [
            (User, self.player.pk),
            (Wallet, self.player.wallet.pk),
            (DepositRequest, chip_request.pk),
            (Transaction, adjustment.pk),
            (AuditLog, audit.pk),
            (GameSession, session.pk),
            (Bet, session.bet.pk),
            (GameResult, session.result.pk),
        ]
        for model, pk in deletes:
            table = connection.ops.quote_name(model._meta.db_table)
            with self.subTest(delete_model=model.__name__), self.assertRaises(DatabaseError):
                with transaction.atomic(), connection.cursor() as cursor:
                    cursor.execute(f"DELETE FROM {table} WHERE id = %s", [pk])
