from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied

from .models import User


class RoleRequiredMixin(LoginRequiredMixin):
    """Reject authenticated users whose role does not match the view."""

    allowed_role = None

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.role != self.allowed_role:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class AdminRequiredMixin(RoleRequiredMixin):
    allowed_role = User.Role.ADMIN


class StudentRequiredMixin(RoleRequiredMixin):
    allowed_role = User.Role.STUDENT
