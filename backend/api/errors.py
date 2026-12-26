import logging

from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_handler

log = logging.getLogger(__name__)


def exception_handler(exc, context):
    response = drf_handler(exc, context)
    if response is not None:
        return response
    log.exception("Unhandled API error")
    return Response({"detail": f"{type(exc).__name__}: {exc}"}, status=500)
