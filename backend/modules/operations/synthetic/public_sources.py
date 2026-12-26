"""Downloads public technical material listed in config/public_sources.yaml (incremental, deduplicated)."""
from __future__ import annotations

import logging
import re
from datetime import UTC, datetime

import httpx

from core.config import DATA_DIR
from core.yaml_config import load_yaml
from modules.operations.models import DataBatch, Incident

log = logging.getLogger(__name__)
ENTRY_RE = re.compile(r"^\s*(?:[-*]\s*)?\[(?P<company>[^\]]+)\]\((?P<url>[^)]+)\)\.?\s*(?P<text>.+)$")


def parse_postmortems(markdown: str) -> list[dict]:
    entries, category = [], "uncategorized"
    for line in markdown.splitlines():
        if line.startswith("## "):
            category = line[3:].strip().lower()
            continue
        m = ENTRY_RE.match(line)
        if m and len(m["text"]) > 40:
            entries.append({"company": m["company"].strip(), "url": m["url"], "text": m["text"].strip(), "category": category})
    return entries


def fetch_public_sources(tenant: str = "default", progress=lambda f, m: None) -> dict:
    from modules.knowledge.ingestion.registry import register_document

    sources = load_yaml("public_sources.yaml").get("sources", [])
    out_dir = DATA_DIR / "raw" / "public"
    out_dir.mkdir(parents=True, exist_ok=True)
    batch, _ = DataBatch.objects.get_or_create(tenant=tenant, name="public-sources", defaults={"kind": "public"})
    version_ids, public_incidents = [], 0
    for i, src in enumerate(sources):
        progress(i / max(1, len(sources)), f"downloading {src['name']}")
        try:
            resp = httpx.get(src["url"], timeout=60, follow_redirects=True)
            resp.raise_for_status()
        except Exception as exc:
            log.warning("Could not download %s: %s", src["url"], exc)
            continue
        data = resp.content
        ext = "pdf" if src["kind"] == "pdf" else "md"
        safe = re.sub(r"[^a-z0-9]+", "-", src["name"].lower()).strip("-")
        (out_dir / f"{safe}.{ext}").write_bytes(data)
        vid = register_document(title=src["name"], data=data, filename=f"{safe}.{ext}", doc_type=src.get("doc_type", "manual"),
                                source_type="public", metadata={"url": src["url"]}, tenant=tenant, ingest=False)
        if vid:
            version_ids.append(vid)
        if src["kind"] == "postmortems":
            for n, e in enumerate(parse_postmortems(data.decode("utf-8", errors="ignore"))):
                key = f"PUB-{n + 1:04d}"
                _, created = Incident.objects.get_or_create(
                    tenant=tenant, key=key, defaults=dict(
                        title=f"{e['company']}: {e['category']}"[:256], description=e["text"], status="resolved",
                        severity=2, opened_at=datetime(2020, 1, 1, tzinfo=UTC), source="public", batch=batch,
                        labels={"category": e["category"], "url": e["url"], "company": e["company"]}))
                public_incidents += int(created)
    batch.counts = {"documents": len(version_ids), "public_incidents": Incident.objects.filter(tenant=tenant, source="public").count()}
    batch.save(update_fields=["counts"])
    return {"document_version_ids": version_ids, "new_public_incidents": public_incidents}
