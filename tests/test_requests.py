import uuid

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from requests_manager.models import DepositRequest, WithdrawalRequest
from requests_manager.services import (
    InvalidRequestTransition,
    RequestConflict,
    cancel_request,
    review_request,
    submit_deposit_request,
    submit_withdrawal_request,
)
from transactions.models import Transaction
from transactions.services import InsufficientBalance, adjust_player_balance
from wallets.models import Wallet


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
)
class ChipRequestTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ceo = User.objects.create_superuser(
            username="request-ceo",
            email="request-ceo@example.test",
            password="Ceo-password-852!",
        )
        cls.admin = User.objects.create_user(
            username="request-admin",
            email="request-admin@example.test",
            password="Admin-password-852!",
            role=User.Role.ADMIN,
        )
        cls.other_admin = User.objects.create_user(
            username="request-admin-two",
            email="request-admin-two@example.test",
            password="Admin-password-852!",
            role=User.Role.ADMIN,
        )
        cls.player = User.objects.create_user(
            username="request-player",
            email="request-player@example.test",
            password="Player-password-852!",
            role=User.Role.PLAYER,
            managed_by=cls.admin,
            created_by=cls.admin,
        )
        cls.other_player = User.objects.create_user(
            username="request-player-two",
            email="request-player-two@example.test",
            password="Player-password-852!",
            role=User.Role.PLAYER,
            managed_by=cls.other_admin,
            created_by=cls.other_admin,
        )

    def setUp(self):
        adjust_player_balance(
            actor=self.admin,
            player=self.player,
            amount=500,
            direction=Transaction.Type.CREDIT,
            reason="Saldo de prueba",
        )

    def test_deposit_is_pending_until_admin_completes_it(self):
        request = submit_deposit_request(player=self.player, amount=125)
        self.assertEqual(request.status, DepositRequest.Status.PENDING)
        self.player.wallet.refresh_from_db()
        self.assertEqual(self.player.wallet.balance, 500)

        review_request(
            actor=self.admin,
            request_kind="deposit",
            request_id=request.pk,
            action="approve",
        )
        self.player.wallet.refresh_from_db()
        self.assertEqual(self.player.wallet.balance, 500)

        completed = review_request(
            actor=self.admin,
            request_kind="deposit",
            request_id=request.pk,
            action="complete",
        )
        replay = review_request(
            actor=self.admin,
            request_kind="deposit",
            request_id=request.pk,
            action="complete",
        )
        self.player.wallet.refresh_from_db()
        self.assertEqual(completed.status, DepositRequest.Status.COMPLETED)
        self.assertEqual(replay.pk, request.pk)
        self.assertEqual(self.player.wallet.balance, 625)
        self.assertEqual(
            Transaction.objects.filter(transaction_type=Transaction.Type.DEPOSIT).count(),
            1,
        )

    def test_rejected_deposit_does_not_credit_wallet(self):
        request = submit_deposit_request(player=self.player, amount=125)
        review_request(
            actor=self.admin,
            request_kind="deposit",
            request_id=request.pk,
            action="reject",
            note="No corresponde",
        )

        self.player.wallet.refresh_from_db()
        self.assertEqual(self.player.wallet.balance, 500)
        self.assertEqual(request.__class__.objects.get(pk=request.pk).status, DepositRequest.Status.REJECTED)

    def test_withdrawal_reserves_funds_and_cancel_returns_them(self):
        request = submit_withdrawal_request(player=self.player, amount=200)
        wallet = Wallet.objects.get(owner=self.player)
        self.assertEqual((wallet.balance, wallet.reserved), (300, 200))

        review_request(
            actor=self.admin,
            request_kind="withdrawal",
            request_id=request.pk,
            action="approve",
        )
        cancel_request(player=self.player, request_kind="withdrawal", request_id=request.pk)
        wallet.refresh_from_db()
        self.assertEqual((wallet.balance, wallet.reserved), (500, 0))
        self.assertEqual(
            Transaction.objects.filter(transaction_type=Transaction.Type.RELEASE).count(),
            1,
        )

    def test_completed_withdrawal_consumes_reserved_chips(self):
        request = submit_withdrawal_request(player=self.player, amount=200)
        review_request(
            actor=self.admin,
            request_kind="withdrawal",
            request_id=request.pk,
            action="approve",
        )
        review_request(
            actor=self.admin,
            request_kind="withdrawal",
            request_id=request.pk,
            action="complete",
        )

        wallet = Wallet.objects.get(owner=self.player)
        self.assertEqual((wallet.balance, wallet.reserved), (300, 0))
        transaction_row = Transaction.objects.get(transaction_type=Transaction.Type.WITHDRAWAL)
        self.assertEqual((transaction_row.balance_before, transaction_row.balance_after), (300, 300))
        self.assertEqual((transaction_row.reserved_before, transaction_row.reserved_after), (200, 0))

    def test_rejected_approved_withdrawal_releases_reservation(self):
        request = submit_withdrawal_request(player=self.player, amount=200)
        review_request(
            actor=self.admin,
            request_kind="withdrawal",
            request_id=request.pk,
            action="approve",
        )
        review_request(
            actor=self.admin,
            request_kind="withdrawal",
            request_id=request.pk,
            action="reject",
            note="Operación externa rechazada",
        )

        wallet = Wallet.objects.get(owner=self.player)
        self.assertEqual((wallet.balance, wallet.reserved), (500, 0))

    def test_withdrawal_cannot_reserve_more_than_available(self):
        with self.assertRaises(InsufficientBalance):
            submit_withdrawal_request(player=self.player, amount=501)

        wallet = Wallet.objects.get(owner=self.player)
        self.assertEqual((wallet.balance, wallet.reserved), (500, 0))

    def test_request_token_makes_submission_idempotent(self):
        token = uuid.uuid4()
        first = submit_deposit_request(player=self.player, amount=100, request_token=token)
        replay = submit_deposit_request(player=self.player, amount=100, request_token=token)
        self.assertEqual(first.pk, replay.pk)
        self.assertEqual(DepositRequest.objects.count(), 1)

        with self.assertRaises(RequestConflict):
            submit_deposit_request(player=self.player, amount=101, request_token=token)

    def test_requests_cannot_be_deleted_through_model_or_queryset(self):
        request = submit_deposit_request(player=self.player, amount=100)
        with self.assertRaises(ValidationError):
            request.delete()
        with self.assertRaises(ValidationError):
            DepositRequest.objects.filter(pk=request.pk).delete()
        with self.assertRaises(ValidationError):
            DepositRequest.objects.filter(pk=request.pk).update(status=DepositRequest.Status.COMPLETED)
        self.assertTrue(DepositRequest.objects.filter(pk=request.pk).exists())

    def test_admin_cannot_review_another_admins_request(self):
        request = submit_deposit_request(player=self.other_player, amount=100)

        with self.assertRaises(PermissionDenied):
            review_request(
                actor=self.admin,
                request_kind="deposit",
                request_id=request.pk,
                action="approve",
            )

    def test_inactive_admin_cannot_review_a_request(self):
        request = submit_deposit_request(player=self.player, amount=100)
        inactive_admin = User.objects.get(pk=self.admin.pk)
        inactive_admin.is_active = False
        with self.assertRaises(PermissionDenied):
            review_request(
                actor=inactive_admin,
                request_kind="deposit",
                request_id=request.pk,
                action="approve",
            )

    def test_inactive_player_cannot_cancel_a_request(self):
        request = submit_deposit_request(player=self.player, amount=100)
        inactive_player = User.objects.get(pk=self.player.pk)
        inactive_player.is_active = False
        with self.assertRaises(PermissionDenied):
            cancel_request(player=inactive_player, request_kind="deposit", request_id=request.pk)

    def test_pending_request_cannot_be_completed_without_approval(self):
        request = submit_deposit_request(player=self.player, amount=100)

        with self.assertRaises(InvalidRequestTransition):
            review_request(
                actor=self.admin,
                request_kind="deposit",
                request_id=request.pk,
                action="complete",
            )
        self.player.wallet.refresh_from_db()
        self.assertEqual(self.player.wallet.balance, 500)

    def test_player_can_submit_withdrawal_from_screen_and_sees_request(self):
        self.client.force_login(self.player)
        response = self.client.post(
            reverse("requests_manager:create_withdrawal"),
            {"request_token": str(uuid.uuid4()), "amount": "150"},
        )

        self.assertRedirects(response, reverse("requests_manager:mine"))
        request = WithdrawalRequest.objects.get(player=self.player)
        self.assertContains(
            self.client.get(reverse("requests_manager:mine")),
            request.get_status_display(),
        )
        self.assertEqual(Wallet.objects.get(owner=self.player).reserved, 150)

