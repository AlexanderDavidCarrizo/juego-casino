import secrets
import uuid

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from accounts.models import User
from transactions.models import Transaction
from wallets.models import Wallet

from .models import Bet, Game, GameResult, GameSession
from .rules import ROULETTE_RED


class InsufficientChips(Exception):
    """The wallet does not have enough available chips."""


class PlayConflict(Exception):
    """An idempotency token was reused with different play data."""


def _token(value):
    try:
        return uuid.UUID(str(value)) if value else uuid.uuid4()
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError("El identificador de partida no es v\u00e1lido.") from exc


def _validate_player_and_stake(player, amount):
    if player.role != User.Role.PLAYER or not player.is_active:
        raise PermissionDenied("Solo un jugador activo puede jugar.")
    maximum = int(getattr(settings, "MAX_BET_AMOUNT", 100000))
    if isinstance(amount, bool) or not isinstance(amount, int) or not 1 <= amount <= maximum:
        raise ValidationError(f"La apuesta debe estar entre 1 y {maximum} fichas.")


def _roulette_round(game, bet_type, selection):
    rules = game.rules["bet_types"]
    if bet_type not in rules:
        raise ValidationError("El tipo de apuesta de ruleta no es v\u00e1lido.")
    if bet_type == "number":
        try:
            number = int(selection)
        except (ValueError, TypeError) as exc:
            raise ValidationError("Eleg\u00ed un n\u00famero del 0 al 36.") from exc
        if str(number) != str(selection) or not 0 <= number <= 36:
            raise ValidationError("Eleg\u00ed un n\u00famero del 0 al 36.")
        selection = str(number)
    elif selection not in rules[bet_type]["choices"]:
        raise ValidationError("La selecci\u00f3n de ruleta no es v\u00e1lida.")

    result = secrets.randbelow(37)
    if bet_type == "number":
        won = result == int(selection)
    elif bet_type == "color":
        color = "green" if result == 0 else "red" if result in ROULETTE_RED else "black"
        won = color == selection
    elif bet_type == "parity":
        won = result != 0 and ("even" if result % 2 == 0 else "odd") == selection
    elif bet_type == "half":
        won = (1 <= result <= 18 if selection == "low" else 19 <= result <= 36)
    else:
        dozen = "first" if 1 <= result <= 12 else "second" if 13 <= result <= 24 else "third" if 25 <= result <= 36 else None
        won = dozen == selection

    payout = rules[bet_type]["gross_payout"] if won else 0
    return selection, {"number": result}, bool(won), payout


def _slots_round(game):
    symbols = game.rules["symbols"]
    reels = [secrets.choice(symbols) for _ in range(3)]
    multiplier = game.rules["triple_payouts"].get(reels[0], 0) if reels[0] == reels[1] == reels[2] else 0
    return "payline", {"reels": reels}, multiplier > 0, multiplier


def _dice_round(game, bet_type, selection):
    bet_types = game.rules["bet_types"]
    if bet_type not in bet_types:
        raise ValidationError("El tipo de apuesta de dados no es v\u00e1lido.")
    if selection != bet_type:
        raise ValidationError("La selecci\u00f3n de dados no coincide con la apuesta.")
    sides = game.rules["sides"]
    dice = [secrets.randbelow(sides) + 1 for _ in range(2)]
    total = sum(dice)
    won = (
        total < 7 if bet_type == "under_7"
        else total == 7 if bet_type == "exact_7"
        else total > 7
    )
    payout = bet_types[bet_type]["gross_payout"] if won else 0
    return selection, {"dice": dice, "total": total}, bool(won), payout


def _same_session(session, player, game_code, amount, bet_type, selection):
    if (
        session.player_id != player.pk
        or session.game.code != game_code
        or session.stake != amount
        or session.bet.bet_type != bet_type
        or session.bet.selection != selection
    ):
        raise PlayConflict("El identificador de partida ya se us\u00f3 con otros datos.")
    return session


def _normalize_selection(game_code, bet_type, selection):
    if game_code == "roulette" and bet_type == "number":
        try:
            number = int(selection)
        except (ValueError, TypeError) as exc:
            raise ValidationError("Eleg\u00ed un n\u00famero del 0 al 36.") from exc
        if str(number) != str(selection) or not 0 <= number <= 36:
            raise ValidationError("Eleg\u00ed un n\u00famero del 0 al 36.")
        return str(number)
    return str(selection)


def play_game(*, player, game_code, amount, bet_type, selection, request_token=None):
    """Play and settle one individual game using the server-side secure RNG."""
    _validate_player_and_stake(player, amount)
    token = _token(request_token)
    selection = _normalize_selection(game_code, bet_type, selection)

    if game_code == "roulette":
        play_round = lambda game: _roulette_round(game, bet_type, selection)
    elif game_code == "slots":
        if bet_type != "spin" or selection != "payline":
            raise ValidationError("La apuesta de tragamonedas no es v\u00e1lida.")
        play_round = _slots_round
    elif game_code == "dice":
        play_round = lambda game: _dice_round(game, bet_type, selection)
    else:
        raise ValidationError("El juego solicitado no existe.")

    try:
        with transaction.atomic():
            wallet = Wallet.objects.select_for_update().get(owner=player)
            existing = (
                GameSession.objects.select_related("game", "bet")
                .filter(request_token=token)
                .first()
            )
            if existing:
                return _same_session(existing, player, game_code, amount, bet_type, selection)

            if wallet.balance < amount:
                raise InsufficientChips("No ten\u00e9s suficientes fichas disponibles para apostar.")
            try:
                game = Game.objects.get(code=game_code, is_enabled=True)
            except Game.DoesNotExist as exc:
                raise ValidationError("El juego solicitado no est\u00e1 habilitado.") from exc

            selection, outcome, won, gross_multiplier = play_round(game)
            payout = amount * gross_multiplier if won else 0
            net_result = payout - amount
            session = GameSession.objects.create(
                request_token=token,
                player=player,
                game=game,
                status=GameSession.Status.SETTLED,
                stake=amount,
                payout=payout,
                net_result=net_result,
                bet_selection={"type": bet_type, "selection": selection},
            )
            balance_before_bet = wallet.balance
            reserved_before = wallet.reserved
            wallet.balance -= amount
            wallet.total_bet += amount
            if won:
                wallet.balance += payout
                wallet.total_won += payout
            else:
                wallet.total_lost += amount
            wallet.save(
                update_fields=("balance", "total_bet", "total_won", "total_lost", "updated_at")
            )

            Transaction.objects.create(
                operation_id=uuid.uuid5(session.pk, "bet"),
                wallet=wallet,
                actor=player,
                transaction_type=Transaction.Type.BET,
                amount=amount,
                balance_before=balance_before_bet,
                balance_after=balance_before_bet - amount,
                reserved_before=reserved_before,
                reserved_after=reserved_before,
                reason=f"Apuesta a {game.name} - partida {session.pk}",
            )
            if won and payout:
                Transaction.objects.create(
                    operation_id=uuid.uuid5(session.pk, "payout"),
                    wallet=wallet,
                    actor=player,
                    transaction_type=Transaction.Type.WIN,
                    amount=payout,
                    balance_before=balance_before_bet - amount,
                    balance_after=balance_before_bet - amount + payout,
                    reserved_before=reserved_before,
                    reserved_after=reserved_before,
                    reason=f"Premio de {game.name} - partida {session.pk}",
                )

            Bet.objects.create(
                session=session,
                bet_type=bet_type,
                selection=selection,
                amount=amount,
                payout=payout,
                won=won,
            )
            GameResult.objects.create(session=session, outcome=outcome)
            return session
    except IntegrityError:
        existing = (
            GameSession.objects.select_related("game", "bet")
            .filter(request_token=token)
            .first()
        )
        if existing:
            return _same_session(existing, player, game_code, amount, bet_type, selection)
        raise
