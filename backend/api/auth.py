"""Authentication helpers for configured OpsMind credentials and JWTs."""
from __future__ import annotations

from core.config import settings
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.authentication import JWTAuthentication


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
