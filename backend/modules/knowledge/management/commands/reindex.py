from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Rebuild derived indexes from PostgreSQL (e.g. after changing the embedding model or dimension)."

    def add_arguments(self, parser):
        parser.add_argument("--what", choices=["documents", "incidents", "memories", "all"], default="all")
        parser.add_argument("--tenant", default="default")
        parser.add_argument("--drop", action="store_true", help="Drop collections first (required if dimension changed)")

    def handle(self, *args, **o):
        from modules.knowledge.incident_index import index_incidents
        from modules.knowledge.ingestion.pipeline import ingest_version
        from modules.knowledge.models import DocumentVersion
        from modules.knowledge.vectorstore import get_vector_store

        store = get_vector_store()
        if o["what"] in ("documents", "all"):
            if o["drop"]:
                for c in ("chunks", "pages_visual", "chunks_colbert", "pages_colpali"):
                    store.drop(c)
            for v in DocumentVersion.objects.filter(tenant=o["tenant"], is_current=True):
                ingest_version(str(v.id))
                self.stdout.write(f"reindexed {v.document.title} v{v.version}")
        if o["what"] in ("incidents", "all"):
            if o["drop"]:
                store.drop("incidents")
            self.stdout.write(f"incidents: {index_incidents(o['tenant'], only_missing=False)}")
        if o["what"] in ("memories", "all"):
            from modules.memory.store import reindex_memories

            if o["drop"]:
                store.drop("memories")
            self.stdout.write(f"memories: {reindex_memories(o['tenant'])}")
