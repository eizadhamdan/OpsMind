from __future__ import annotations

from django.db import connection
from rest_framework.response import Response
from rest_framework.views import APIView

from core.config import settings


def _check(fn):
    try:
        detail = fn()
        return {"ok": True, "detail": detail or "ok"}
    except Exception as exc:  # pragma: no cover - environment dependent
        return {"ok": False, "detail": str(exc)[:300]}


class HealthView(APIView):
    def get(self, request):
        from core.storage import get_storage
        from modules.knowledge.graph.store import get_graph_store
        from modules.knowledge.vectorstore import get_vector_store

        def db():
            with connection.cursor() as c:
                c.execute("SELECT 1")
            return connection.vendor

        def redis():
            if not settings.redis_url:
                return "not configured (using in-process cache)"
            import redis as r

            r.Redis.from_url(settings.redis_url).ping()
            return "ok"

        checks = {
            "database": _check(db),
            "qdrant": _check(lambda: get_vector_store().describe()),
            "graph": _check(lambda: get_graph_store().describe()),
            "redis": _check(redis),
            "storage": _check(lambda: type(get_storage()).__name__),
            "gemini": {"ok": bool(settings.gemini_api_key) or settings.mock_llm,
                       "detail": "mock mode" if settings.llm_offline else "API key configured"},
            "celery": {"ok": True, "detail": "enabled" if settings.use_celery else "in-process threads"},
            "phoenix": {"ok": True, "detail": settings.phoenix_endpoint if settings.phoenix_enabled else "disabled"},
            "colpali": {"ok": True, "detail": settings.colpali_mode},
        }
        return Response(checks)
