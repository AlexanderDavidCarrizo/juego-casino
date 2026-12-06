from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from accounts.models import User
from accounts.permissions import manageable_accounts, role_required
from transactions.models import Transaction
from transactions.services import (
    IdempotencyConflict,
    InsufficientBalance,
    adjust_player_balance,
)

from .forms import WalletAdjustmentForm
from .models import Wallet


@role_required(User.Role.PLAYER)
def my_wallet(request):
    wallet = get_object_or_404(Wallet, owner=request.user)
    transactions = Paginator(wallet.transactions.select_related("actor"), 50).get_page(request.GET.get("page"))
    return render(
        request,
        "wallets/detail.html",
        {"wallet": wallet, "transactions": transactions, "can_adjust": False},
    )


def _managed_player(actor, user_id):
    account = get_object_or_404(manageable_accounts(actor), pk=user_id)
    if account.role != User.Role.PLAYER:
        raise PermissionDenied
    return account


@role_required(User.Role.CEO, User.Role.ADMIN)
def account_wallet(request, user_id):
    player = _managed_player(request.user, user_id)
    wallet = get_object_or_404(Wallet, owner=player)
    transactions = Paginator(wallet.transactions.select_related("actor"), 100).get_page(request.GET.get("page"))
    return render(
        request,
        "wallets/detail.html",
        {
            "wallet": wallet,
            "transactions": transactions,
            "can_adjust": player.is_active,
        },
    )


@role_required(User.Role.CEO, User.Role.ADMIN)
def adjust_account_wallet(request, user_id):
    player = _managed_player(request.user, user_id)
    if not player.is_active:
        raise PermissionDenied
    form = WalletAdjustmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            adjust_player_balance(
                actor=request.user,
                player=player,
                amount=form.cleaned_data["amount"],
                direction=form.cleaned_data["direction"],
                reason=form.cleaned_data["reason"],
                operation_id=form.cleaned_data["operation_id"],
                request=request,
            )
        except InsufficientBalance as exc:
            form.add_error("amount", str(exc))
        except IdempotencyConflict as exc:
            form.add_error(None, str(exc))
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "El movimiento se registró correctamente.")
            return redirect("wallets:account", user_id=player.pk)
    return render(
        request,
        "wallets/adjust.html",
        {"player": player, "form": form},
    )


@role_required(User.Role.CEO, User.Role.ADMIN)
def transaction_ledger(request):
    players = manageable_accounts(request.user).filter(role=User.Role.PLAYER)
    transactions = Transaction.objects.filter(wallet__owner__in=players).select_related(
        "wallet__owner", "actor"
    )
    transaction_type = request.GET.get("type", "")
    valid_types = {value for value, _ in Transaction.Type.choices}
    if transaction_type in valid_types:
        transactions = transactions.filter(transaction_type=transaction_type)
    else:
        transaction_type = ""

    player_id = request.GET.get("player", "")
    selected_player = None
    if player_id.isdigit():
        selected_player = players.filter(pk=player_id).first()
        if selected_player:
            transactions = transactions.filter(wallet__owner=selected_player)
        else:
            player_id = ""
    else:
        player_id = ""

    page_obj = Paginator(transactions, 50).get_page(request.GET.get("page"))
    return render(
        request,
        "wallets/ledger.html",
        {
            "page_obj": page_obj,
            "players": players.order_by("username"),
            "selected_player": selected_player,
            "player_filter": player_id,
            "type_filter": transaction_type,
            "type_choices": Transaction.Type.choices,
        },
    )
