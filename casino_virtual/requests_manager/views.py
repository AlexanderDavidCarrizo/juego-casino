from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render

from accounts.models import User
from accounts.permissions import manageable_accounts, role_required
from transactions.services import InsufficientBalance

from .forms import ChipRequestForm, RequestReviewForm
from .models import DepositRequest, WithdrawalRequest
from .services import (
    InvalidRequestTransition,
    RequestConflict,
    cancel_request,
    review_request,
    submit_deposit_request,
    submit_withdrawal_request,
)


@role_required(User.Role.PLAYER)
def my_requests(request):
    deposits = DepositRequest.objects.filter(player=request.user)
    withdrawals = WithdrawalRequest.objects.filter(player=request.user)
    return render(
        request,
        "requests_manager/mine.html",
        {"deposits": deposits, "withdrawals": withdrawals},
    )


@role_required(User.Role.PLAYER)
def create_deposit(request):
    form = ChipRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            submit_deposit_request(
                player=request.user,
                amount=form.cleaned_data["amount"],
                request_token=form.cleaned_data["request_token"],
                http_request=request,
            )
        except RequestConflict as exc:
            form.add_error(None, str(exc))
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "La solicitud de carga quedó pendiente de revisión.")
            return redirect("requests_manager:mine")
    return render(request, "requests_manager/create.html", {"form": form, "kind": "deposit"})


@role_required(User.Role.PLAYER)
def create_withdrawal(request):
    form = ChipRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            submit_withdrawal_request(
                player=request.user,
                amount=form.cleaned_data["amount"],
                request_token=form.cleaned_data["request_token"],
                http_request=request,
            )
        except InsufficientBalance as exc:
            form.add_error("amount", str(exc))
        except RequestConflict as exc:
            form.add_error(None, str(exc))
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Las fichas quedaron reservadas y la solicitud está pendiente.")
            return redirect("requests_manager:mine")
    return render(request, "requests_manager/create.html", {"form": form, "kind": "withdrawal"})


def _request_queryset(actor, model):
    accounts = manageable_accounts(actor)
    return model.objects.filter(player__in=accounts).select_related("player", "decided_by", "completed_by")


@role_required(User.Role.CEO, User.Role.ADMIN)
def manage_requests(request):
    deposits = _request_queryset(request.user, DepositRequest)
    withdrawals = _request_queryset(request.user, WithdrawalRequest)
    status = request.GET.get("status", "")
    valid_statuses = {value for value, _ in DepositRequest.Status.choices}
    if status in valid_statuses:
        deposits = deposits.filter(status=status)
        withdrawals = withdrawals.filter(status=status)
    else:
        status = ""
    return render(
        request,
        "requests_manager/manage.html",
        {
            "deposits": deposits,
            "withdrawals": withdrawals,
            "status_filter": status,
            "status_choices": DepositRequest.Status.choices,
        },
    )


def _review_view(request, request_kind, model, pk):
    chip_request = get_object_or_404(_request_queryset(request.user, model), pk=pk)
    form = RequestReviewForm(
        request.POST or None,
        request_status=chip_request.status,
        initial={"note": chip_request.review_note},
    )
    if request.method == "POST" and form.is_valid():
        try:
            review_request(
                actor=request.user,
                request_kind=request_kind,
                request_id=chip_request.pk,
                action=form.cleaned_data["action"],
                note=form.cleaned_data["note"],
                http_request=request,
            )
        except InvalidRequestTransition as exc:
            form.add_error(None, str(exc))
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "La solicitud se actualizó.")
            return redirect("requests_manager:manage")
    return render(
        request,
        "requests_manager/review.html",
        {"chip_request": chip_request, "form": form, "kind": request_kind},
    )


@role_required(User.Role.CEO, User.Role.ADMIN)
def review_deposit(request, pk):
    return _review_view(request, "deposit", DepositRequest, pk)


@role_required(User.Role.CEO, User.Role.ADMIN)
def review_withdrawal(request, pk):
    return _review_view(request, "withdrawal", WithdrawalRequest, pk)


def _cancel_view(request, request_kind, model, pk):
    chip_request = get_object_or_404(model, pk=pk, player=request.user)
    if request.method != "POST":
        return render(
            request,
            "requests_manager/cancel.html",
            {"chip_request": chip_request, "kind": request_kind},
        )
    try:
        cancel_request(
            player=request.user,
            request_kind=request_kind,
            request_id=chip_request.pk,
            http_request=request,
        )
    except InvalidRequestTransition as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "La solicitud se canceló.")
    return redirect("requests_manager:mine")


@role_required(User.Role.PLAYER)
def cancel_deposit(request, pk):
    return _cancel_view(request, "deposit", DepositRequest, pk)


@role_required(User.Role.PLAYER)
def cancel_withdrawal(request, pk):
    return _cancel_view(request, "withdrawal", WithdrawalRequest, pk)
