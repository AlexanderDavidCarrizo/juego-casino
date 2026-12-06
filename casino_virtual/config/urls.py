from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import include, path


def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok", "database": "ok"})


def index(request):
    return redirect("accounts:login")


urlpatterns = [
    path("", index, name="index"),
    path("health/", health, name="health"),
    path("", include("accounts.two_factor_urls")),
    path("accounts/", include("accounts.urls")),
    path("wallet/", include("wallets.urls")),
    path("requests/", include("requests_manager.urls")),
    path("games/", include("games.urls")),
    path("audit/", include("audit.urls")),
]

