from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .models import User


def role_required(*roles):
    allowed_roles = set(roles)

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.user.role not in allowed_roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapped

    return decorator


def manageable_accounts(actor):
    queryset = User.objects.all()
    if actor.role == User.Role.CEO:
        return queryset.exclude(role=User.Role.CEO)
    if actor.role == User.Role.ADMIN:
        return queryset.filter(role=User.Role.PLAYER, managed_by=actor)
    return queryset.none()


def can_create_role(actor, role):
    if actor.role == User.Role.CEO:
        return role in {User.Role.ADMIN, User.Role.PLAYER}
    return actor.role == User.Role.ADMIN and role == User.Role.PLAYER
