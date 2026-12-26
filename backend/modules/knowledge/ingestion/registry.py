"""Register a document version (content-addressed, append-only versioning)."""
from __future__ import annotations

import mimetypes

from django.db import transaction

from core.dispatch import dispatch
from core.storage import get_storage
from core.text import sha256
from modules.knowledge.models import Document, DocumentVersion


def register_document(*, title: str, data: bytes, filename: str, doc_type: str = "manual",
                      source_type: str = "upload", metadata: dict | None = None, tenant: str = "default",
                      ingest: bool = True) -> str | None:
    """Returns the new DocumentVersion id, or None when identical content is already registered."""
    digest = sha256(data)
    with transaction.atomic():
        doc, _ = Document.objects.select_for_update().get_or_create(
            tenant=tenant, title=title[:300],
            defaults={"doc_type": doc_type, "source_type": source_type, "metadata": metadata or {}})
        if doc.versions.filter(sha256=digest).exists():
            return None
        number = (doc.versions.order_by("-version").values_list("version", flat=True).first() or 0) + 1
        key = f"{tenant}/docs/{doc.id}/v{number}/{filename}"
        get_storage().put(key, data, mimetypes.guess_type(filename)[0])
        version = DocumentVersion.objects.create(
            tenant=tenant, document=doc, version=number, sha256=digest, file_key=key, filename=filename,
            mime=mimetypes.guess_type(filename)[0] or "application/octet-stream")
        if metadata:
            doc.metadata = {**doc.metadata, **metadata}
            doc.save(update_fields=["metadata"])
    if ingest:
        dispatch("modules.knowledge.tasks.ingest_version_task", str(version.id))
    return str(version.id)
