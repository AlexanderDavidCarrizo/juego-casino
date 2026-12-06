import uuid
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from games.models import Bet, Game, GameResult, GameSession
from games.services import InsufficientChips, PlayConflict, play_game
from transactions.models import Transaction
from transactions.services import adjust_player_balance
from tests.helpers import force_verified_login
from wallets.models import Wallet


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
    MAX_BET_AMOUNT=100000,
)
class IndividualGameTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="games-admin", email="games-admin@example.test", password="Admin-password-852!",
            role=User.Role.ADMIN,
        )
        cls.player = User.objects.create_user(
            username="games-player", email="games-player@example.test", password="Player-password-852!",
            role=User.Role.PLAYER, managed_by=cls.admin, created_by=cls.admin,
        )
        cls.other_player = User.objects.create_user(
            username="games-other", email="games-other@example.test", password="Player-password-852!",
            role=User.Role.PLAYER, managed_by=cls.admin, created_by=cls.admin,
        )
        cls.other_admin = User.objects.create_user(
            username="games-admin-two", email="games-admin-two@example.test", password="Admin-password-852!",
            role=User.Role.ADMIN,
        )
        cls.out_of_scope_player = User.objects.create_user(
            username="games-out-of-scope", email="games-out-of-scope@example.test", password="Player-password-852!",
            role=User.Role.PLAYER, managed_by=cls.other_admin, created_by=cls.other_admin,
        )

    def setUp(self):
        self.wallet = Wallet.objects.get(owner=self.player)
        adjust_player_balance(
            actor=self.admin,
            player=self.player,
            amount=1000,
            direction=Transaction.Type.CREDIT,
            reason="Test chip balance",
        )

    def play(self, *, game_code="roulette", amount=10, bet_type="number", selection="1", token=None):
        return play_game(
            player=self.player,
            game_code=game_code,
            amount=amount,
            bet_type=bet_type,
            selection=selection,
            request_token=token,
        )

    def test_roulette_win_uses_server_result_and_records_payout(self):
        with patch("games.services.secrets.randbelow", return_value=1):
            session = self.play()

        self.assertEqual(session.result.outcome, {"number": 1})
        self.assertTrue(session.bet.won)
        self.assertEqual((session.stake, session.payout, session.net_result), (10, 360, 350))
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 1350)
        self.assertEqual((self.wallet.total_bet, self.wallet.total_won, self.wallet.total_lost), (10, 360, 0))
        self.assertEqual(
            list(Transaction.objects.filter(wallet=self.wallet).order_by("created_at").values_list("transaction_type", flat=True)),
            [Transaction.Type.CREDIT, Transaction.Type.BET, Transaction.Type.WIN],
        )

    def test_roulette_zero_loses_even_or_color_bets(self):
        with patch("games.services.secrets.randbelow", return_value=0):
            session = self.play(bet_type="color", selection="red")
        self.assertFalse(session.bet.won)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 990)
        self.assertEqual(self.wallet.total_lost, 10)

    def test_roulette_bet_types_pay_their_gross_multipliers(self):
        cases = [
            ("color", "red", 14, 2),
            ("parity", "even", 2, 2),
            ("parity", "odd", 1, 2),
            ("half", "low", 18, 2),
            ("half", "high", 19, 2),
            ("dozen", "first", 12, 3),
            ("dozen", "second", 13, 3),
            ("dozen", "third", 25, 3),
        ]
        for bet_type, selection, result, multiplier in cases:
            with self.subTest(bet_type=bet_type, selection=selection), patch(
                "games.services.secrets.randbelow", return_value=result
            ):
                session = self.play(bet_type=bet_type, selection=selection)
                self.assertTrue(session.bet.won)
                self.assertEqual(session.payout, 10 * multiplier)

    def test_slots_all_triple_symbols_use_their_pay_table(self):
        multipliers = {"seven": 12, "diamond": 10, "star": 5, "bell": 4, "cherry": 3, "lemon": 2}
        for symbol, multiplier in multipliers.items():
            with self.subTest(symbol=symbol), patch("games.services.secrets.choice", return_value=symbol):
                session = self.play(game_code="slots", bet_type="spin", selection="payline")
                self.assertEqual(session.payout, 10 * multiplier)

    def test_dice_low_and_high_payouts(self):
        cases = [("under_7", [1, 2]), ("over_7", [4, 4])]
        for bet_type, values in cases:
            with self.subTest(bet_type=bet_type), patch(
                "games.services.secrets.randbelow", side_effect=values
            ):
                session = self.play(game_code="dice", bet_type=bet_type, selection=bet_type)
                self.assertTrue(session.bet.won)
                self.assertEqual(session.payout, 20)

    def test_slots_three_matching_symbols_pay_table_multiplier(self):
        with patch("games.services.secrets.choice", return_value="diamond"):
            session = self.play(game_code="slots", bet_type="spin", selection="payline")
        self.assertEqual(session.result.outcome["reels"], ["diamond"] * 3)
        self.assertEqual(session.payout, 100)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 1090)

    def test_slots_two_matching_symbols_do_not_win(self):
        with patch("games.services.secrets.choice", side_effect=["star", "star", "bell"]):
            session = self.play(game_code="slots", bet_type="spin", selection="payline")
        self.assertFalse(session.bet.won)
        self.assertEqual(session.payout, 0)

    def test_dice_exact_seven_pays_five_times_gross(self):
        with patch("games.services.secrets.randbelow", side_effect=[2, 3]):
            session = self.play(game_code="dice", bet_type="exact_7", selection="exact_7")
        self.assertEqual(session.result.outcome, {"dice": [3, 4], "total": 7})
        self.assertEqual(session.payout, 50)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 1040)

    def test_request_token_replay_does_not_charge_twice(self):
        token = uuid.uuid4()
        with patch("games.services.secrets.randbelow", return_value=1):
            first = self.play(token=token)
            replay = self.play(token=token)
        self.assertEqual(first.pk, replay.pk)
        self.assertEqual(GameSession.objects.filter(player=self.player).count(), 1)
        self.assertEqual(Transaction.objects.filter(wallet=self.wallet, transaction_type=Transaction.Type.BET).count(), 1)

    def test_request_token_cannot_be_reused_for_different_bet(self):
        token = uuid.uuid4()
        with patch("games.services.secrets.randbelow", return_value=1):
            self.play(token=token)
            with self.assertRaises(PlayConflict):
                self.play(token=token, amount=20)

    def test_invalid_stake_or_selection_does_not_create_a_session(self):
        with self.assertRaises(ValidationError):
            self.play(amount=0)
        with self.assertRaises(ValidationError):
            self.play(selection="37")
        self.assertEqual(GameSession.objects.filter(player=self.player).count(), 0)

    def test_configured_maximum_bet_is_enforced(self):
        with self.settings(MAX_BET_AMOUNT=50):
            with self.assertRaises(ValidationError):
                self.play(amount=51)

    def test_disabled_games_cannot_be_played(self):
        Game.objects.filter(code="roulette").update(is_enabled=False)
        with self.assertRaises(ValidationError):
            self.play()
        self.assertEqual(GameSession.objects.filter(player=self.player).count(), 0)

    def test_game_records_cannot_be_changed_or_deleted_through_models(self):
        with patch("games.services.secrets.randbelow", return_value=1):
            session = self.play()
        session.stake = 999
        with self.assertRaises(ValidationError):
            session.save()
        with self.assertRaises(ValidationError):
            session.delete()
        session.bet.selection = "2"
        with self.assertRaises(ValidationError):
            session.bet.save()
        with self.assertRaises(ValidationError):
            session.result.delete()
        with self.assertRaises(ValidationError):
            GameSession.objects.filter(pk=session.pk).update(stake=999)
        with self.assertRaises(ValidationError):
            Bet.objects.filter(pk=session.bet.pk).delete()

    def test_player_cannot_bet_more_than_available_balance(self):
        with self.assertRaises(InsufficientChips):
            self.play(amount=1001)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 1000)
        self.assertEqual(GameSession.objects.filter(player=self.player).count(), 0)

    def test_only_active_players_can_play(self):
        with self.assertRaises(PermissionDenied):
            play_game(
                player=self.admin, game_code="roulette", amount=10,
                bet_type="number", selection="1",
            )
        self.assertEqual(GameSession.objects.count(), 0)

    def test_game_history_and_result_are_private_to_the_player(self):
        with patch("games.services.secrets.randbelow", return_value=1):
            session = self.play()
        self.client.force_login(self.other_player)
        self.assertEqual(self.client.get(reverse("games:history")).status_code, 200)
        self.assertEqual(self.client.get(reverse("games:result", args=(session.pk,))).status_code, 404)

    def test_player_can_open_game_and_submit_a_bet(self):
        self.client.force_login(self.player)
        self.assertEqual(self.client.get(reverse("games:home")).status_code, 200)
        response = self.client.get(reverse("games:play", args=("roulette",)))
        self.assertEqual(response.status_code, 200)
        token = response.context["form"].initial["request_token"]
        with patch("games.services.secrets.randbelow", return_value=1):
            posted = self.client.post(
                reverse("games:play", args=("roulette",)),
                {"request_token": str(token), "amount": "10", "bet_type": "number", "selection": "1"},
            )
        self.assertEqual(posted.status_code, 302)
        self.assertEqual(GameSession.objects.filter(player=self.player).count(), 1)

    def test_administrators_cannot_open_player_game_lobby(self):
        force_verified_login(self.client, self.admin)
        self.assertEqual(self.client.get(reverse("games:home")).status_code, 403)

    def test_administrator_game_operations_are_limited_to_managed_players(self):
        with patch("games.services.secrets.randbelow", return_value=1):
            self.play()
        adjust_player_balance(
            actor=self.other_admin,
            player=self.out_of_scope_player,
            amount=100,
            direction=Transaction.Type.CREDIT,
            reason="Other scope",
        )
        with patch("games.services.secrets.randbelow", return_value=1):
            play_game(
                player=self.out_of_scope_player,
                game_code="roulette",
                amount=10,
                bet_type="number",
                selection="1",
            )

        force_verified_login(self.client, self.admin)
        response = self.client.get(reverse("games:operations"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.player.username)
        self.assertNotContains(response, self.out_of_scope_player.username)

        self.client.force_login(self.player)
        self.assertEqual(self.client.get(reverse("games:operations")).status_code, 403)

