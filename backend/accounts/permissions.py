from rest_framework.permissions import BasePermission

from .models import Role


class IsAdminOrHR(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role in (Role.ADMIN, Role.HR))
