from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Role


class IsAdminOrHR(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role in (Role.ADMIN, Role.HR))


class IsAdminOrHRWriteOrReadOnly(BasePermission):
    """Any logged-in user can read. Only Admin and HR can create, change or delete."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return user.role in (Role.ADMIN, Role.HR)


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == Role.ADMIN)
