from pathlib import Path

from django.core.management.base import BaseCommand

from modules.knowledge.ingestion.pipeline import ingest_version
from modules.knowledge.ingestion.registry import register_document

EXTS = {".pdf", ".md", ".markdown", ".txt", ".csv", ".png", ".jpg", ".jpeg"}


class Command(BaseCommand):
    help = "Register and ingest documents from a file or folder (new content -> new version; duplicates skipped)."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--doc-type", default="manual")
        parser.add_argument("--tenant", default="default")

    def handle(self, *args, **o):
        root = Path(o["path"])
        files = [root] if root.is_file() else [p for p in root.rglob("*") if p.suffix.lower() in EXTS]
        for f in files:
            vid = register_document(title=f.stem, data=f.read_bytes(), filename=f.name, doc_type=o["doc_type"],
                                    source_type="upload", tenant=o["tenant"], ingest=False)
            if not vid:
                self.stdout.write(f"skip (unchanged): {f.name}")
                continue
            stats = ingest_version(vid)
            self.stdout.write(self.style.SUCCESS(f"ingested {f.name}: {stats.get('pages')} pages, {stats.get('chunks')} chunks"))
