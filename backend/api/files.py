import mimetypes

from django.http import HttpResponse, Http404
from rest_framework.views import APIView

from core.storage import get_storage


class FileView(APIView):
    """Streams stored artifacts (page images, PDFs). Auth via header or ?token=."""

    def get(self, request, key: str):
        try:
            data = get_storage().get(key)
        except Exception as exc:
            raise Http404("File not found") from exc
        ctype = mimetypes.guess_type(key)[0] or "application/octet-stream"
        resp = HttpResponse(data, content_type=ctype)
        resp["Cache-Control"] = "private, max-age=3600"
        return resp
