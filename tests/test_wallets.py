import uuid

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from transactions.models import Transaction
from transactions.services import (
    IdempotencyConflict,
    InsufficientBalance,
    adjust_player_balance,
)
from tests.helpers import force_verified_login
from wallets.models import Wallet


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
)
class WalletTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ceo = User.objects.create_superuser(
            username="wallet-ceo",
            email="wallet-ceo@example.test",
            password="Ceo-password-852!",
        )
        cls.admin = User.objects.create_user(
            username="wallet-admin",
            email="wallet-admin@example.test",
            password="Admin-password-852!",
            role=User.Role.ADMIN,
        )
        cls.other_admin = User.objects.create_user(
            username="wallet-admin-two",
            email="wallet-admin-two@example.test",
            password="Admin-password-852!",
            role=User.Role.ADMIN,
        )
        cls.player = User.objects.create_user(
            username="wallet-player",
            email="wallet-player@example.test",
            password="Player-password-852!",
            role=User.Role.PLAYER,
            created_by=cls.admin,
            managed_by=cls.admin,
        )
        cls.other_player = User.objects.create_user(
            username="wallet-player-two",
            email="wallet-player-two@example.test",
            password="Player-password-852!",
            role=User.Role.PLAYER,
            created_by=cls.other_admin,
            managed_by=cls.other_admin,
        )

    def adjust(self, **kwargs):
        defaults = {
            "actor": self.admin,
            "player": self.player,
            "amount": 100,
            "direction": Transaction.Type.CREDIT,
            "reason": "Prueba aprobada",
        }
        defaults.update(kwargs)
        return adjust_player_balance(**defaults)

    def test_new_player_gets_a_wallet_and_credit_records_balances(self):
        wallet = Wallet.objects.get(owner=self.player)
        self.assertEqual(wallet.balance, 0)

        entry = self.adjust()

        wallet.refresh_from_db()
        self.assertEqual(wallet.balance, 100)
        self.assertEqual(entry.balance_before, 0)
        self.assertEqual(entry.balance_after, 100)
        self.assertEqual(entry.actor, self.admin)
        self.assertEqual(entry.wallet, wallet)

    def test_wallet_cannot_be_deleted_through_model_or_queryset(self):
        with self.assertRaises(ValidationError):
            self.player.wallet.delete()
        with self.assertRaises(ValidationError):
            Wallet.objects.filter(owner=self.player).delete()
        with self.assertRaises(ValidationError):
            Wallet.objects.filter(owner=self.player).update(balance=10**9)
        self.assertTrue(Wallet.objects.filter(owner=self.player).exists())

    def test_debit_cannot_make_balance_negative(self):
        self.adjust()

        with self.assertRaises(InsufficientBalance):
            self.adjust(amount=101, direction=Transaction.Type.DEBIT)

        self.player.wallet.refresh_from_db()
        self.assertEqual(self.player.wallet.balance, 100)
        self.assertEqual(Transaction.objects.count(), 1)

    def test_replayed_operation_is_applied_only_once(self):
        operation_id = uuid.uuid4()
        first = self.adjust(operation_id=operation_id)
        replay = self.adjust(operation_id=operation_id)

        self.player.wallet.refresh_from_db()
        self.assertEqual(first.pk, replay.pk)
        self.assertEqual(self.player.wallet.balance, 100)
        self.assertEqual(Transaction.objects.count(), 1)

    def test_operation_id_cannot_be_reused_for_different_details(self):
        operation_id = uuid.uuid4()
        self.adjust(operation_id=operation_id)

        with self.assertRaises(IdempotencyConflict):
            self.adjust(operation_id=operation_id, amount=200)

    def test_actor_must_manage_the_player(self):
        with self.assertRaises(PermissionDenied):
            self.adjust(actor=self.other_admin, player=self.player)
        with self.assertRaises(PermissionDenied):
            self.adjust(actor=self.player)

        inactive_admin = User.objects.get(pk=self.admin.pk)
        inactive_admin.is_active = False
        with self.assertRaises(PermissionDenied):
            self.adjust(actor=inactive_admin)

    def test_transaction_rows_cannot_be_changed_or_deleted_through_the_model(self):
        entry = self.adjust()

        entry.reason = "Alterado"
        with self.assertRaises(ValidationError):
            entry.save()
        with self.assertRaises(ValidationError):
            entry.delete()
        with self.assertRaises(ValidationError):
            Transaction.objects.filter(pk=entry.pk).update(reason="Bulk edit")
        with self.assertRaises(ValidationError):
            Transaction.objects.filter(pk=entry.pk).delete()

    def test_only_owner_can_open_player_wallet(self):
        self.client.force_login(self.player)
        own_response = self.client.get(reverse("wallets:mine"))
        self.assertEqual(own_response.status_code, 200)

        force_verified_login(self.client, self.other_admin)
        forbidden_scope = self.client.get(
            reverse("wallets:account", args=(self.player.pk,))
        )
        self.assertEqual(forbidden_scope.status_code, 404)

    def test_global_transaction_ledger_is_scoped_to_managed_players(self):
        self.adjust(amount=25)
        adjust_player_balance(
            actor=self.other_admin,
            player=self.other_player,
            amount=50,
            direction=Transaction.Type.CREDIT,
            reason="Other scope",
        )

        force_verified_login(self.client, self.admin)
        admin_response = self.client.get(reverse("wallets:ledger"))
        self.assertEqual(admin_response.status_code, 200)
        self.assertContains(admin_response, self.player.username)
        self.assertNotContains(admin_response, self.other_player.username)

        force_verified_login(self.client, self.ceo)
        ceo_response = self.client.get(reverse("wallets:ledger"))
        self.assertContains(ceo_response, self.player.username)
        self.assertContains(ceo_response, self.other_player.username)

        self.client.force_login(self.player)
        self.assertEqual(self.client.get(reverse("wallets:ledger")).status_code, 403)

    def test_admin_adjustment_view_uses_server_side_service(self):
        force_verified_login(self.client, self.admin)

        response = self.client.post(
            reverse("wallets:adjust", args=(self.player.pk,)),
            {
                "operation_id": str(uuid.uuid4()),
                "direction": Transaction.Type.CREDIT,
                "amount": "250",
                "reason": "Acreditación autorizada",
            },
        )

        self.assertRedirects(response, reverse("wallets:account", args=(self.player.pk,)))
        self.player.wallet.refresh_from_db()
        self.assertEqual(self.player.wallet.balance, 250)

