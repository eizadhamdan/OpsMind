from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Recover runs whose worker died (continues from the last LangGraph checkpoint)."

    def add_arguments(self, parser):
        parser.add_argument("--stale-minutes", type=int, default=10)

    def handle(self, *args, **o):
        from modules.agents.runner import resume_stuck_runs

        self.stdout.write(str(resume_stuck_runs(o["stale_minutes"])))
