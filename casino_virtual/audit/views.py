from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import render

from accounts.models import User
from accounts.permissions import manageable_accounts

from .models import AuditLog


def audit_history(request):
    if not request.user.is_authenticated or request.user.role not in {User.Role.CEO, User.Role.ADMIN}:
        raise PermissionDenied
    logs = AuditLog.objects.select_related("actor", "subject")
    if request.user.role == User.Role.ADMIN:
        logs = logs.filter(subject__in=manageable_accounts(request.user)) | logs.filter(actor=request.user)
    return render(request, "audit/history.html", {"page_obj": Paginator(logs, 50).get_page(request.GET.get("page"))})
