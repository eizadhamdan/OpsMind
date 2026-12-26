from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "One-time setup after migrate: admin user, vector collections, graph index, prompt registry, health report."

    def handle(self, *args, **o):
        from api.auth import ensure_admin_user
        from core.config import settings
        from modules.gateway.prompts import all_prompts, get_prompt

        user = ensure_admin_user()
        self.stdout.write(f"admin user: {user.username}")
        for p in all_prompts():
            get_prompt(p.name)
        self.stdout.write(f"prompts registered: {len(all_prompts())}")
        try:
            from modules.knowledge.vectorstore import get_vector_store

            vs = get_vector_store()
            for name in ("chunks", "pages_visual", "incidents", "memories"):
                vs.ensure(name, settings.embedding_dim)
            self.stdout.write(self.style.SUCCESS(f"qdrant: {vs.describe()}"))
        except Exception as exc:
            self.stdout.write(self.style.ERROR(f"qdrant: {exc}"))
        try:
            from modules.knowledge.graph.store import get_graph_store

            self.stdout.write(self.style.SUCCESS(f"graph: {get_graph_store().describe()}"))
        except Exception as exc:
            self.stdout.write(self.style.ERROR(f"graph: {exc}"))
        try:
            from modules.agents.checkpointer import get_checkpointer

            self.stdout.write(self.style.SUCCESS(f"checkpointer: {type(get_checkpointer()).__name__}"))
        except Exception as exc:
            self.stdout.write(self.style.ERROR(f"checkpointer: {exc}"))
        mode = "MOCK (no API calls)" if settings.llm_offline else "Gemini API"
        self.stdout.write(self.style.SUCCESS(f"model provider: {mode}"))
