from functools import wraps

from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.exceptions import PermissionDenied

from apps.accounts.models import User


def is_moderator(user) -> bool:
    return bool(
        user
        and user.is_authenticated
        and (
            user.is_superuser
            or user.is_staff
            or user.role in (User.Role.MODERATOR, User.Role.ADMIN)
        )
    )


def role_required(*allowed_roles: str):
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if user.is_authenticated and (
                user.is_superuser or user.is_staff or user.role in allowed_roles
            ):
                return view_func(request, *args, **kwargs)
            raise PermissionDenied

        return wrapper

    return decorator


moderator_required = role_required(User.Role.MODERATOR, User.Role.ADMIN)


class ModeratorRequiredMixin(UserPassesTestMixin):
    raise_exception = True

    def test_func(self) -> bool:
        return is_moderator(self.request.user)
