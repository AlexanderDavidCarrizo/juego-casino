from urllib.parse import urlencode

from django.contrib.auth import logout
from django.shortcuts import redirect
from django.urls import reverse
from two_factor.utils import default_device

from .models import User


class ManagementTwoFactorMiddleware:
    """Require a verified OTP session for every CEO/admin route."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if (
            not user.is_authenticated
            or user.role not in {User.Role.CEO, User.Role.ADMIN}
        ):
            return self.get_response(request)

        if user.is_verified():
            request.session.pop("totp_setup_user_id", None)
            return self.get_response(request)

        login_paths = {
            reverse("accounts:login"),
            reverse("two_factor:login"),
            reverse("accounts:logout"),
        }
        if request.path_info in login_paths:
            return self.get_response(request)

        enrollment_paths = {
            reverse("two_factor:setup"),
            reverse("two_factor:qr"),
        }
        enrollment_owner = request.session.get("totp_setup_user_id")
        if (
            not default_device(user)
            and enrollment_owner == str(user.pk)
        ):
            if request.path_info in enrollment_paths:
                return self.get_response(request)
            return redirect("two_factor:setup")

        next_url = request.get_full_path()
        logout(request)
        login_url = reverse("two_factor:login")
        return redirect(f"{login_url}?{urlencode({'next': next_url})}")
