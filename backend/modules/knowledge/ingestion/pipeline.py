"""Document ingestion pipeline.

  file ─► parse (text layer, page render, table/figure/scan detection)
       ─► OCR scanned pages (Gemini vision) ─► describe diagram/table pages (Gemini vision)
       ─► chunk ─► dense text embeddings (gemini-embedding) ─► Qdrant
       ─► page-image embeddings (gemini-embedding-2, multimodal) ─► Qdrant
       ─► optional ColBERT multivectors / ColPali page multivectors ─► Qdrant
       ─► entity linking into the knowledge graph
Each stage is timed and counted so the benchmark can report indexing cost.
"""
from __future__ import annotations

import logging
import time
from contextlib import contextmanager

from django.core.cache import cache
from django.db import transaction

from core.config import settings
from core.storage import get_storage
from modules.gateway import catalog
from modules.knowledge.ingestion import parser
from modules.knowledge.ingestion.chunker import chunk_text, estimate_tokens
from modules.knowledge.models import Chunk, DocumentVersion, Page
from modules.knowledge.vectorstore import get_vector_store

log = logging.getLogger(__name__)


@contextmanager
def _timed(stats: dict, name: str):
    t = time.perf_counter()
    yield
    stats.setdefault("timings_ms", {})[name] = round((time.perf_counter() - t) * 1000, 1)


def bump_corpus_version(tenant: str) -> None:
    key = f"bm25:ver:{tenant}"
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, None)


def ingest_version(version_id: str, models: dict | None = None) -> dict:
    models = models or catalog.effective_models_for_default_user()
    v = DocumentVersion.objects.select_related("document").get(id=version_id)
    tenant, doc = v.tenant, v.document
    v.status = DocumentVersion.Status.PROCESSING
    v.error = ""
    v.save(update_fields=["status", "error"])
    stats: dict = {"ocr_pages": 0, "captioned_pages": 0}
    storage = get_storage()
    try:
        data = storage.get(v.file_key)
        name = v.filename.lower()
        fitz_doc = None
        with _timed(stats, "parse"):
            if name.endswith(".pdf"):
                pages, fitz_doc = parser.parse_pdf(data)
            elif name.endswith((".md", ".markdown", ".txt")):
                pages = parser.parse_markdown(data)
            elif name.endswith(".csv"):
                pages = parser.parse_csv(data)
            elif name.endswith((".png", ".jpg", ".jpeg", ".webp")):
                pages = parser.parse_image(data)
            else:
                raise ValueError(f"Unsupported file type: {v.filename}")

        # wipe partial state from a previous failed attempt (idempotent re-ingestion)
        Page.objects.filter(version=v).delete()
        for coll in ("chunks", "pages_visual", "chunks_colbert", "pages_colpali"):
            get_vector_store().delete(coll, filters={"version_id": str(v.id)})

        from modules.knowledge.ingestion import vision

        page_rows: list[tuple[Page, parser.ParsedPage]] = []
        with _timed(stats, "vision"):
            for pp in pages:
                ocr, caption = "", ""
                if pp.is_scanned and pp.image_png:
                    try:
                        ocr = vision.ocr_page(pp.image_png, models.get("vision"))
                        stats["ocr_pages"] += 1
                    except Exception as exc:
                        log.warning("OCR failed p%s: %s", pp.number, exc)
                if settings.vision_captions_enabled and pp.image_png and (pp.has_figure or pp.has_table) and not pp.is_scanned:
                    try:
                        caption = vision.describe_page(pp.image_png, models.get("vision"))
                        stats["captioned_pages"] += 1
                    except Exception as exc:
                        log.warning("caption failed p%s: %s", pp.number, exc)
                image_key = ""
                if pp.image_png:
                    image_key = f"{tenant}/pages/{v.id}/p{pp.number}.png"
                    storage.put(image_key, pp.image_png, "image/png")
                page = Page(tenant=tenant, document=doc, version=v, number=pp.number, text=pp.text, ocr_text=ocr,
                            caption=caption, image_key=image_key, width=pp.width, height=pp.height,
                            is_scanned=pp.is_scanned, has_table=pp.has_table, has_figure=pp.has_figure,
                            complexity=pp.complexity)
                page_rows.append((page, pp))
        with transaction.atomic():
            Page.objects.bulk_create([p for p, _ in page_rows])
        page_rows = [(Page.objects.get(version=v, number=p.number), pp) for p, pp in page_rows]

        chunks: list[Chunk] = []
        with _timed(stats, "chunk"):
            for page, pp in page_rows:
                for source, body in (("text", page.text), ("ocr", page.ocr_text), ("caption", page.caption)):
                    for piece in chunk_text(body):
                        bboxes = parser.find_bboxes(pp.highlight_source, piece) if source == "text" else []
                        chunks.append(Chunk(tenant=tenant, document=doc, version=v, page=page, ordinal=len(chunks),
                                            text=piece, source=source, bboxes=bboxes, token_estimate=estimate_tokens(piece)))
            Chunk.objects.bulk_create(chunks)
            chunks = list(Chunk.objects.filter(version=v).order_by("ordinal"))
        stats.update(pages=len(page_rows), chunks=len(chunks), tokens=sum(c.token_estimate for c in chunks))

        store = get_vector_store()
        from modules.gateway.gateway import get_gateway

        gw = get_gateway()
        emb_model = models.get("embedding")
        base_payload = {"tenant": tenant, "document_id": str(doc.id), "version_id": str(v.id), "is_current": False}
        with _timed(stats, "embed_text"):
            if chunks:
                vecs = gw.embed([f"{doc.title}\n{c.text}" for c in chunks], task="document", model=emb_model,
                                purpose="ingest.embed_chunks")
                store.upsert("chunks", [(_uuid("chunk", c.id), vec,
                                         {**base_payload, "chunk_id": c.id, "page_id": c.page_id})
                                        for c, vec in zip(chunks, vecs, strict=True)], size=settings.embedding_dim)
        stats["embedding_model"] = emb_model

        multimodal = bool(catalog.model_info(emb_model).get("multimodal"))
        if settings.visual_embeddings_enabled and multimodal:
            with _timed(stats, "embed_pages_visual"):
                imgs = [(p, pp.image_png) for p, pp in page_rows if pp.image_png]
                if imgs:
                    vecs = gw.embed([{"image": png, "mime": "image/png"} for _, png in imgs], task="document",
                                    model=emb_model, purpose="ingest.embed_pages", batch_size=6)
                    store.upsert("pages_visual", [(_uuid("page", p.id), vec, {**base_payload, "page_id": p.id})
                                                  for (p, _), vec in zip(imgs, vecs, strict=True)], size=settings.embedding_dim)
                    stats["visual_pages"] = len(imgs)

        if settings.colbert_enabled and chunks:
            with _timed(stats, "embed_colbert"):
                from modules.knowledge.encoders import colbert

                mvs = colbert.embed_documents([c.text for c in chunks])
                store.upsert("chunks_colbert", [(_uuid("chunk", c.id), mv, {**base_payload, "chunk_id": c.id, "page_id": c.page_id})
                                                for c, mv in zip(chunks, mvs, strict=True)], size=colbert.DIM, multivector=True, batch=16)

        from modules.knowledge.encoders import colpali

        if colpali.enabled():
            with _timed(stats, "embed_colpali"):
                imgs = [(p, pp.image_png) for p, pp in page_rows if pp.image_png]
                for i in range(0, len(imgs), 4):
                    part = imgs[i:i + 4]
                    mvs = colpali.embed_pages([png for _, png in part])
                    store.upsert("pages_colpali", [(_uuid("page", p.id), mv, {**base_payload, "page_id": p.id})
                                                   for (p, _), mv in zip(part, mvs, strict=True)], size=colpali.DIM,
                                 multivector=True, batch=4)
                stats["colpali_pages"] = len(imgs)

        with _timed(stats, "graph_link"):
            from modules.knowledge.graph.sync import link_document

            stats["graph_links"] = link_document(doc, [p for p, _ in page_rows])

        _make_current(v)
        if fitz_doc is not None:
            fitz_doc.close()
        stats["total_ms"] = round(sum(stats.get("timings_ms", {}).values()), 1)
        v.status = DocumentVersion.Status.INDEXED
        v.page_count = len(page_rows)
        v.embedding_model = emb_model or ""
        v.index_stats = stats
        v.save(update_fields=["status", "page_count", "embedding_model", "index_stats"])
        bump_corpus_version(tenant)
        return stats
    except Exception as exc:
        v.status = DocumentVersion.Status.FAILED
        v.error = str(exc)[:4000]
        v.index_stats = stats
        v.save(update_fields=["status", "error", "index_stats"])
        raise


def _uuid(kind: str, pk: int) -> str:
    import uuid

    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"opsmind:{kind}:{pk}"))


def _make_current(v: DocumentVersion) -> None:
    store = get_vector_store()
    old = list(DocumentVersion.objects.filter(document=v.document, is_current=True).exclude(id=v.id))
    for o in old:
        for coll in ("chunks", "pages_visual", "chunks_colbert", "pages_colpali"):
            store.set_payload(coll, {"is_current": False}, {"version_id": str(o.id)})
    DocumentVersion.objects.filter(id__in=[o.id for o in old]).update(is_current=False)
    for coll in ("chunks", "pages_visual", "chunks_colbert", "pages_colpali"):
        store.set_payload(coll, {"is_current": True}, {"version_id": str(v.id)})
    v.is_current = True
    v.save(update_fields=["is_current"])
    v.document.current_version = v
    v.document.save(update_fields=["current_version"])
