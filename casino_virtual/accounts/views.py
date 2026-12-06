from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.views import PasswordChangeView
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from two_factor.utils import default_device
from two_factor.views import LoginView as TwoFactorLoginView

from .forms import AccountCreateForm, AccountUpdateForm, CasinoAuthenticationForm
from .models import User
from .permissions import can_create_role, manageable_accounts, role_required
from wallets.models import Wallet
from transactions.models import Transaction
from requests_manager.models import DepositRequest, WithdrawalRequest
from games.models import Game, GameSession
from audit.services import record_action


class CasinoLoginView(TwoFactorLoginView):
    def get_form_list(self):
        form_list = super().get_form_list()
        form_list[self.AUTH_STEP] = CasinoAuthenticationForm
        return form_list

    def done(self, form_list, **kwargs):
        user = self.get_user()
        if (
            user
            and user.role in {User.Role.CEO, User.Role.ADMIN}
            and not default_device(user)
        ):
            login(self.request, user)
            self.request.session["totp_setup_user_id"] = str(user.pk)
            self.request.session["next"] = self.get_success_url()
            return redirect("two_factor:setup")
        return super().done(form_list, **kwargs)

    def get_success_url(self):
        redirect_to = self.get_redirect_url()
        if redirect_to:
            return redirect_to
        user = self.get_user()
        if user and user.role == User.Role.PLAYER:
            return reverse("accounts:player_home")
        return reverse("accounts:home")


class CasinoPasswordChangeView(PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")


@role_required(User.Role.CEO, User.Role.ADMIN)
def account_home(request):
    accounts = (
        User.objects.select_related("wallet").all().order_by("role", "username")
        if request.user.role == User.Role.CEO
        else manageable_accounts(request.user).select_related("wallet").order_by("username")
    )
    players = accounts.filter(role=User.Role.PLAYER)
    wallets = Wallet.objects.filter(owner__in=players)
    pending_deposits = DepositRequest.objects.filter(player__in=players, status=DepositRequest.Status.PENDING)
    pending_withdrawals = WithdrawalRequest.objects.filter(player__in=players, status=WithdrawalRequest.Status.PENDING)
    context = {
        "accounts": accounts,
        "player_count": players.count(),
        "admin_count": accounts.filter(role=User.Role.ADMIN).count() if request.user.role == User.Role.CEO else 0,
        "chips_in_circulation": wallets.aggregate(total=Sum("balance") + Sum("reserved"))["total"] or 0,
        "pending_request_count": pending_deposits.count() + pending_withdrawals.count(),
        "recent_transactions": Transaction.objects.filter(wallet__owner__in=players).select_related("wallet__owner", "actor")[:8],
        "recent_games": GameSession.objects.filter(player__in=players).select_related("player", "game").order_by("-played_at")[:8],
        "game_stats": Game.objects.annotate(
            session_count=Count("sessions", filter=Q(sessions__player__in=players)),
            total_stake=Sum("sessions__stake", filter=Q(sessions__player__in=players)),
            player_net=Sum("sessions__net_result", filter=Q(sessions__player__in=players)),
        ).order_by("id"),
    }
    return render(request, "accounts/list.html", context)


@role_required(User.Role.PLAYER)
def player_home(request):
    wallet = Wallet.objects.get(owner=request.user)
    recent_games = GameSession.objects.filter(player=request.user).select_related("game", "bet")[:5]
    return render(
        request,
        "accounts/player_home.html",
        {"wallet": wallet, "recent_games": recent_games},
    )


@role_required(User.Role.CEO, User.Role.ADMIN)
@transaction.atomic
def account_create(request):
    form = AccountCreateForm(request.POST or None, actor=request.user)
    if request.method == "POST" and form.is_valid():
        role = form.cleaned_data["role"]
        if not can_create_role(request.user, role):
            raise PermissionDenied
        account = form.save(commit=False)
        account.created_by = request.user
        if request.user.role == User.Role.ADMIN:
            account.managed_by = request.user
        account.save()
        form.save_m2m()
        record_action(
            actor=request.user,
            action="user.created",
            target=account,
            details={"role": account.role},
            request=request,
        )
        messages.success(request, "La cuenta se creó correctamente.")
        return redirect("accounts:home")
    return render(request, "accounts/create.html", {"form": form})


def _target_account(actor, pk):
    if actor.role not in {User.Role.CEO, User.Role.ADMIN}:
        raise PermissionDenied
    return get_object_or_404(manageable_accounts(actor), pk=pk)


@role_required(User.Role.CEO, User.Role.ADMIN)
@transaction.atomic
def account_update(request, pk):
    account = _target_account(request.user, pk)
    form = AccountUpdateForm(request.POST or None, instance=account)
    if request.method == "POST" and form.is_valid():
        form.save()
        record_action(
            actor=request.user,
            action="user.updated",
            target=account,
            details={"changed_fields": form.changed_data},
            request=request,
        )
        messages.success(request, "Los datos de la cuenta se actualizaron.")
        return redirect("accounts:home")
    return render(
        request,
        "accounts/edit.html",
        {"account": account, "form": form},
    )


@role_required(User.Role.CEO, User.Role.ADMIN)
@transaction.atomic
def account_deactivate(request, pk):
    account = _target_account(request.user, pk)
    if account.pk == request.user.pk or account.role == User.Role.CEO:
        raise PermissionDenied
    if request.method == "POST":
        account.is_active = False
        account.deleted_at = account.deleted_at or timezone.now()
        account.save(update_fields=("is_active", "deleted_at"))
        record_action(actor=request.user, action="user.deactivated", target=account, request=request)
        messages.success(request, "La cuenta se desactivó; su historial se conserva.")
        return redirect("accounts:home")
    return render(request, "accounts/deactivate.html", {"account": account})


@role_required(User.Role.CEO, User.Role.ADMIN, User.Role.PLAYER)
@transaction.atomic
def profile(request):
    form = AccountUpdateForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "El perfil se actualizó.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form})


def post_logout(request):
    if request.method != "POST":
        raise PermissionDenied
    logout(request)
    return redirect("accounts:login")
