from accounts.security import client_ip
from .models import AuditLog


def record_action(*, actor, action, target=None, details=None, request=None):
    if target is None:
        object_type = "system"
        object_id = ""
        subject = None
    else:
        object_type = target._meta.label_lower
        object_id = str(target.pk)
        subject = target if target._meta.label_lower == "accounts.user" else getattr(target, "player", None)

    remote_addr = client_ip(request) if request is not None else None

    return AuditLog.objects.create(
        actor=actor,
        subject=subject,
        action=action,
        object_type=object_type,
        object_id=object_id,
        details=details or {},
        remote_addr=remote_addr,
    )
