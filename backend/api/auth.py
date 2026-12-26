"""Login with the single username/password configured in .env (default admin:admin)."""
from __future__ import annotations

import hmac

from django.contrib.auth import get_user_model
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import RefreshToken

from core.config import settings


class QueryTokenJWTAuthentication(JWTAuthentication):
    """JWT from the Authorization header, or ?token= (needed for EventSource and <img> tags)."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            return result
        raw = request.query_params.get("token") if hasattr(request, "query_params") else None
        if not raw:
            return None
        validated = self.get_validated_token(raw)
        return self.get_user(validated), validated


def ensure_admin_user():
    User = get_user_model()
    user, _ = User.objects.get_or_create(username=settings.username, defaults={"is_staff": True, "is_superuser": True})
    return user


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []

    def post(self, request):
        username = str(request.data.get("username", ""))
        password = str(request.data.get("password", ""))
        ok = hmac.compare_digest(username, settings.username) and hmac.compare_digest(password, settings.password)
        if not ok:
            return Response({"detail": "Invalid username or password"}, status=status.HTTP_401_UNAUTHORIZED)
        user = ensure_admin_user()
        refresh = RefreshToken.for_user(user)
        return Response({"access": str(refresh.access_token), "refresh": str(refresh),
                         "user": {"username": user.username, "roles": ["admin", "approver", "engineer"]}})


class MeView(APIView):
    def get(self, request):
        return Response({"username": request.user.username, "roles": ["admin", "approver", "engineer"],
                         "tenant": getattr(request, "tenant", settings.default_tenant)})


def authenticate_raw_token(raw: str | None):
    """Used by async SSE views that bypass DRF."""
    if not raw:
        return None
    auth = JWTAuthentication()
    try:
        token = auth.get_validated_token(raw)
        return auth.get_user(token)
    except Exception:
        return None
