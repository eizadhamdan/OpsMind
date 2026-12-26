"""Authentication-related API views."""
from __future__ import annotations

import hmac

from core.config import settings
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from api.auth import ensure_admin_user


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
