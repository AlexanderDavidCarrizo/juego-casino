from django.db import IntegrityError, transaction
from django.core.exceptions import ValidationError
from time import time
from django.test import TestCase, override_settings
from django.urls import reverse
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice

from accounts.models import User
from requests_manager.services import submit_withdrawal_request
from transactions.models import Transaction
from transactions.services import adjust_player_balance
from tests.helpers import force_verified_login, post_login, submit_wizard_form


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
)
class AccountPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ceo = User.objects.create_superuser(
            username="ceo",
            email="ceo@example.test",
            password="Ceo-password-852!",
        )
        cls.admin = User.objects.create_user(
            username="admin-one",
            email="admin-one@example.test",
            password="Admin-password-852!",
            role=User.Role.ADMIN,
        )
        cls.other_admin = User.objects.create_user(
            username="admin-two",
            email="admin-two@example.test",
            password="Admin-password-852!",
            role=User.Role.ADMIN,
        )
        cls.player = User.objects.create_user(
            username="player-one",
            email="player-one@example.test",
            password="Player-password-852!",
            role=User.Role.PLAYER,
            managed_by=cls.admin,
            created_by=cls.admin,
        )
        cls.other_player = User.objects.create_user(
            username="player-two",
            email="player-two@example.test",
            password="Player-password-852!",
            role=User.Role.PLAYER,
            managed_by=cls.other_admin,
            created_by=cls.other_admin,
        )

    def test_admin_only_lists_players_assigned_to_them(self):
        force_verified_login(self.client, self.admin)

        response = self.client.get(reverse("accounts:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "player-one")
        self.assertNotContains(response, "player-two")
        self.assertNotContains(response, "admin-two")

    def test_dashboard_counts_reserved_chips_in_circulation(self):
        adjust_player_balance(
            actor=self.ceo,
            player=self.player,
            amount=100,
            direction=Transaction.Type.CREDIT,
            reason="Dashboard total check",
        )
        submit_withdrawal_request(player=self.player, amount=40)
        force_verified_login(self.client, self.ceo)

        response = self.client.get(reverse("accounts:home"))

        self.assertEqual(response.context["chips_in_circulation"], 100)

    def test_admin_can_create_only_players_and_player_is_assigned_to_them(self):
        force_verified_login(self.client, self.admin)

        response = self.client.post(
            reverse("accounts:create"),
            {
                "username": "new-player",
                "email": "new-player@example.test",
                "first_name": "New",
                "last_name": "Player",
                "role": User.Role.PLAYER,
                "password": "New-player-password-852!",
                "password_confirm": "New-player-password-852!",
            },
        )

        self.assertRedirects(response, reverse("accounts:home"))
        created = User.objects.get(username="new-player")
        self.assertEqual(created.role, User.Role.PLAYER)
        self.assertEqual(created.managed_by, self.admin)
        self.assertEqual(created.created_by, self.admin)

    def test_ceo_can_create_an_admin(self):
        force_verified_login(self.client, self.ceo)

        response = self.client.post(
            reverse("accounts:create"),
            {
                "username": "new-admin",
                "email": "new-admin@example.test",
                "first_name": "New",
                "last_name": "Admin",
                "role": User.Role.ADMIN,
                "password": "New-admin-password-852!",
                "password_confirm": "New-admin-password-852!",
            },
        )

        self.assertRedirects(response, reverse("accounts:home"))
        created = User.objects.get(username="new-admin")
        self.assertEqual(created.role, User.Role.ADMIN)
        self.assertEqual(created.created_by, self.ceo)
        self.assertIsNone(created.managed_by)

    def test_admin_cannot_create_another_admin(self):
        force_verified_login(self.client, self.admin)

        response = self.client.post(
            reverse("accounts:create"),
            {
                "username": "forbidden-admin",
                "email": "forbidden@example.test",
                "role": User.Role.ADMIN,
                "password": "New-admin-password-852!",
                "password_confirm": "New-admin-password-852!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="forbidden-admin").exists())

    def test_admin_cannot_edit_or_deactivate_another_admins_player(self):
        force_verified_login(self.client, self.admin)

        edit_response = self.client.get(
            reverse("accounts:update", args=(self.other_player.pk,))
        )
        deactivate_response = self.client.post(
            reverse("accounts:deactivate", args=(self.other_player.pk,))
        )

        self.assertEqual(edit_response.status_code, 404)
        self.assertEqual(deactivate_response.status_code, 404)
        self.other_player.refresh_from_db()
        self.assertTrue(self.other_player.is_active)

    def test_player_cannot_open_account_management(self):
        self.client.force_login(self.player)

        response = self.client.get(reverse("accounts:create"))

        self.assertEqual(response.status_code, 403)

    def test_login_redirects_by_role_and_logout_uses_post(self):
        response = post_login(self.client, "player-one", "Player-password-852!")

        self.assertRedirects(response, reverse("accounts:player_home"))
        logout_response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(logout_response, reverse("accounts:login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_inactive_user_cannot_sign_in(self):
        self.player.soft_delete()

        response = post_login(self.client, "player-one", "Player-password-852!")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_management_login_forces_totp_setup_before_admin_routes(self):
        response = post_login(
            self.client,
            "admin-one",
            "Admin-password-852!",
            url_name="two_factor:login",
        )

        self.assertRedirects(response, reverse("two_factor:setup"))
        setup = self.client.get(reverse("two_factor:setup"))
        self.assertEqual(setup.status_code, 200)
        protected = self.client.get(reverse("accounts:home"))
        self.assertRedirects(protected, reverse("two_factor:setup"))

    def test_enrolled_admin_must_submit_a_valid_totp_before_dashboard(self):
        device = TOTPDevice.objects.create(
            user=self.admin,
            name="default",
            key="1" * 40,
            confirmed=True,
        )
        login_page = self.client.get(reverse("accounts:login"))
        password_step = submit_wizard_form(
            self.client,
            login_page,
            {"username": "admin-one", "password": "Admin-password-852!"},
        )

        self.assertEqual(password_step.status_code, 200)
        self.assertEqual(password_step.context["wizard"]["steps"].current, "token")
        totp = TOTP(device.bin_key, device.step, device.t0, device.digits, device.drift)
        totp.time = time()
        token_step = submit_wizard_form(
            self.client,
            password_step,
            {"otp_token": str(totp.token()).zfill(device.digits)},
        )

        self.assertRedirects(token_step, reverse("accounts:home"))
        self.assertTrue(self.client.session.get("otp_device_id"))
        self.assertEqual(self.client.get(reverse("accounts:home")).status_code, 200)

    def test_unverified_existing_management_session_is_logged_out(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("accounts:home"))

        self.assertEqual(response.status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(response.url.split("?", 1)[0], reverse("two_factor:login"))

    def test_root_redirects_to_login(self):
        response = self.client.get("/")

        self.assertRedirects(response, reverse("accounts:login"))

    def test_player_can_change_their_password(self):
        self.client.force_login(self.player)

        response = self.client.post(
            reverse("accounts:password_change"),
            {
                "old_password": "Player-password-852!",
                "new_password1": "Updated-player-password-852!",
                "new_password2": "Updated-player-password-852!",
            },
        )

        self.assertRedirects(response, reverse("accounts:profile"))
        self.client.logout()
        self.assertTrue(self.client.login(
            username="player-one",
            password="Updated-player-password-852!",
        ))

    def test_deactivation_is_logical_and_retains_account(self):
        force_verified_login(self.client, self.admin)

        response = self.client.post(
            reverse("accounts:deactivate", args=(self.player.pk,))
        )

        self.assertRedirects(response, reverse("accounts:home"))
        self.player.refresh_from_db()
        self.assertFalse(self.player.is_active)
        self.assertIsNotNone(self.player.deleted_at)
        self.assertTrue(User.objects.filter(pk=self.player.pk).exists())

    def test_account_delete_is_blocked_and_requires_soft_delete(self):
        with self.assertRaises(ValidationError):
            self.player.delete()
        with self.assertRaises(ValidationError):
            User.objects.filter(pk=self.player.pk).delete()
        self.player.refresh_from_db()
        self.assertTrue(self.player.is_active)

    def test_default_django_admin_route_is_not_exposed(self):
        force_verified_login(self.client, self.ceo)
        self.assertEqual(self.client.get("/admin/").status_code, 404)

    def test_only_one_ceo_can_exist(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create_superuser(
                    username="second-ceo",
                    email="second-ceo@example.test",
                    password="Second-ceo-password-852!",
                )

