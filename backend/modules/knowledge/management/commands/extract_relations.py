from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Optional: LLM relation extraction from documents into the knowledge graph (uses Gemini quota)."

    def add_arguments(self, parser):
        parser.add_argument("--tenant", default="default")
        parser.add_argument("--limit", type=int, default=5)

    def handle(self, *args, **o):
        from modules.knowledge.graph.sync import llm_extract_relations
        from modules.knowledge.models import Document

        for doc in Document.objects.filter(tenant=o["tenant"], current_version__isnull=False)[: o["limit"]]:
            self.stdout.write(f"{doc.title}: {llm_extract_relations(doc)} relations")
