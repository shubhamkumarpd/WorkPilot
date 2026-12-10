from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from audit.models import Action
from audit.services import record

from .models import User
from .permissions import IsAdminOrHR
from .serializers import UserSerializer


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    return Response({"status": "ok"})


class LoginView(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        username = request.data.get("username", "") if hasattr(request.data, "get") else ""
        username = username[:150] if isinstance(username, str) else ""
        user = User.objects.filter(username=username).first() if username else None
        try:
            response = super().post(request, *args, **kwargs)
        except AuthenticationFailed:
            # Only a real username is stored: a mistyped password in the username box must not land in the log.
            record(Action.LOGIN_FAILED, actor=None, entity="accounts.user",
                   object_id=user.pk if user else "", object_repr=user.get_username() if user else "unknown user")
            raise
        if user is not None:
            record(Action.LOGIN, actor=user, entity="accounts.user", object_id=user.pk, object_repr=user.get_username())
        return response


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def logout(request):
    """Blacklist the refresh token so it cannot be used again."""
    try:
        token = RefreshToken(request.data.get("refresh", ""))
        user = User.objects.filter(pk=token.get("user_id")).first()
        token.blacklist()
    except TokenError:
        return Response({"detail": "Invalid token"}, status=status.HTTP_400_BAD_REQUEST)
    if user is not None:
        record(Action.LOGOUT, actor=user, entity="accounts.user", object_id=user.pk, object_repr=user.get_username())
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
def me(request):
    return Response(UserSerializer(request.user).data)


class UserPagination(PageNumberPagination):
    page_size = 25


class UserListView(ListAPIView):
    queryset = User.objects.order_by("id")
    serializer_class = UserSerializer
    permission_classes = [IsAdminOrHR]
    pagination_class = UserPagination
