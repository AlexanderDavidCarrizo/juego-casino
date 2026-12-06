import hashlib
import hmac
import ipaddress
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import LoginAttempt


LOGIN_WINDOW = timedelta(minutes=15)
MAX_LOGIN_FAILURES = 10


def client_ip(request):
    """Return the direct client IP, trusting Vercel's sanitized header on Vercel."""
    if settings.VERCEL:
        candidates = [request.META.get("HTTP_X_REAL_IP", ""), request.META.get("REMOTE_ADDR", "")]
    else:
        candidates = [request.META.get("REMOTE_ADDR", "")]
    for candidate in candidates:
        try:
            return str(ipaddress.ip_address(candidate.strip()))
        except ValueError:
            continue
    return None


def _key(request):
    digest = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        (client_ip(request) or "unknown").encode("utf-8"),
        hashlib.sha256,
    )
    return digest.hexdigest()


def is_login_rate_limited(request, *, now=None):
    now = now or timezone.now()
    key = _key(request)
    with transaction.atomic():
        LoginAttempt.objects.filter(window_started_at__lt=now - LOGIN_WINDOW).delete()
        attempt = LoginAttempt.objects.select_for_update().filter(key=key).first()
        if attempt is None:
            return False
        if now - attempt.window_started_at >= LOGIN_WINDOW:
            attempt.delete()
            return False
        return attempt.failures >= MAX_LOGIN_FAILURES


def record_failed_login(request, *, now=None):
    now = now or timezone.now()
    key = _key(request)
    with transaction.atomic():
        attempt, _ = LoginAttempt.objects.select_for_update().get_or_create(
            key=key,
            defaults={"failures": 0, "window_started_at": now},
        )
        if now - attempt.window_started_at >= LOGIN_WINDOW:
            attempt.failures = 0
            attempt.window_started_at = now
        attempt.failures = min(attempt.failures + 1, MAX_LOGIN_FAILURES)
        attempt.save(update_fields=("failures", "window_started_at", "updated_at"))


def clear_login_failures(request):
    LoginAttempt.objects.filter(key=_key(request)).delete()
