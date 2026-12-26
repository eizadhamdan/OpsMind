from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Rebuild the knowledge graph from PostgreSQL."

    def add_arguments(self, parser):
        parser.add_argument("--tenant", default="default")
        parser.add_argument("--clear", action="store_true")

    def handle(self, *args, **o):
        from modules.knowledge.graph.store import get_graph_store
        from modules.knowledge.graph.sync import link_document, sync_graph
        from modules.knowledge.models import Document

        if o["clear"]:
            get_graph_store().clear(o["tenant"])
        self.stdout.write(str(sync_graph(o["tenant"])))
        for doc in Document.objects.filter(tenant=o["tenant"], current_version__isnull=False):
            link_document(doc, list(doc.current_version.pages.all()))
        self.stdout.write(self.style.SUCCESS("graph synced"))
