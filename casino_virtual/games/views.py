import uuid

from django.core.exceptions import PermissionDenied, ValidationError
from django.conf import settings
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from accounts.models import User
from accounts.permissions import manageable_accounts, role_required
from wallets.models import Wallet

from .forms import GameBetForm, ROULETTE_SELECTIONS
from .models import Game, GameSession
from .services import InsufficientChips, PlayConflict, play_game


GAME_DETAILS = {
    "roulette": {
        "title": "Ruleta europea",
        "description": "Elegí un número, color, paridad, mitad o docena. El servidor gira del 0 al 36.",
        "eyebrow": "RULETA",
        "icon": "◉",
    },
    "slots": {
        "title": "Tragamonedas",
        "description": "Tres rodillos, símbolos y premios definidos por la tabla del juego.",
        "eyebrow": "TRAGAMONEDAS",
        "icon": "✦",
    },
    "dice": {
        "title": "Dados",
        "description": "Lanzá dos dados y apostá a menos de 7, exactamente 7 o más de 7.",
        "eyebrow": "DADOS",
        "icon": "⚄",
    },
}


@role_required(User.Role.PLAYER)
def game_lobby(request):
    enabled_codes = set(Game.objects.filter(is_enabled=True).values_list("code", flat=True))
    games = [
        {**details, "code": code}
        for code, details in GAME_DETAILS.items()
        if code in enabled_codes
    ]
    wallet = get_object_or_404(Wallet, owner=request.user)
    return render(request, "games/home.html", {"games": games, "wallet": wallet})


@role_required(User.Role.PLAYER)
def play_game_view(request, game_code):
    if game_code not in GAME_DETAILS:
        from django.http import Http404

        raise Http404
    game = get_object_or_404(Game, code=game_code, is_enabled=True)
    wallet = get_object_or_404(Wallet, owner=request.user)
    form = GameBetForm(
        request.POST or None,
        game_code=game_code,
        initial={"request_token": uuid.uuid4()},
    )
    if request.method == "POST" and form.is_valid():
        try:
            session = play_game(
                player=request.user,
                game_code=game_code,
                amount=form.cleaned_data["amount"],
                bet_type=form.cleaned_data["bet_type"],
                selection=form.cleaned_data["selection"],
                request_token=form.cleaned_data["request_token"],
            )
        except InsufficientChips as exc:
            form.add_error("amount", str(exc))
        except (PlayConflict, ValidationError) as exc:
            form.add_error(None, exc)
        else:
            return redirect("games:result", session_id=session.pk)

    return render(
        request,
        "games/play.html",
        {
            "game": game,
            "details": GAME_DETAILS[game_code],
            "wallet": wallet,
            "form": form,
            "max_bet": settings.MAX_BET_AMOUNT,
            "selection_options": ROULETTE_SELECTIONS,
        },
    )


@role_required(User.Role.PLAYER)
def game_history(request):
    sessions = (
        GameSession.objects.filter(player=request.user)
        .select_related("game", "bet", "result")
    )
    return render(
        request,
        "games/history.html",
        {"sessions": Paginator(sessions, 50).get_page(request.GET.get("page"))},
    )


@role_required(User.Role.CEO, User.Role.ADMIN)
def game_operations(request):
    players = manageable_accounts(request.user).filter(role=User.Role.PLAYER)
    sessions = GameSession.objects.filter(player__in=players).select_related(
        "player", "game", "bet", "result"
    )
    player_filter = request.GET.get("player", "")
    selected_player = players.filter(pk=player_filter).first() if player_filter.isdigit() else None
    if selected_player:
        sessions = sessions.filter(player=selected_player)
    else:
        player_filter = ""
    game_code = request.GET.get("game", "")
    if game_code in set(Game.objects.values_list("code", flat=True)):
        sessions = sessions.filter(game__code=game_code)
    else:
        game_code = ""
    return render(
        request,
        "games/operations.html",
        {
            "page_obj": Paginator(sessions, 50).get_page(request.GET.get("page")),
            "players": players.order_by("username"),
            "games": Game.objects.order_by("name"),
            "player_filter": player_filter,
            "game_filter": game_code,
        },
    )


@role_required(User.Role.PLAYER)
def game_result(request, session_id):
    session = get_object_or_404(
        GameSession.objects.select_related("game", "bet", "result"),
        pk=session_id,
        player=request.user,
    )
    return render(request, "games/result.html", {"session": session})
