from rest_framework_simplejwt.authentication import JWTAuthentication

from . import context


class AuditJWTAuthentication(JWTAuthentication):
    """Normal JWT login check, plus remembers who the caller is for audit entries."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            context.set_actor(result[0])
        return result
