from core.config import settings
from core.context import current_tenant


class TenantMiddleware:
    """Resolves the tenant (X-Tenant header, default from env) and exposes it via contextvars."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        tenant = request.headers.get("X-Tenant") or settings.default_tenant
        request.tenant = tenant
        token = current_tenant.set(tenant)
        try:
            return self.get_response(request)
        finally:
            current_tenant.reset(token)
