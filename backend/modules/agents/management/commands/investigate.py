from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Run a workflow synchronously from the CLI, e.g. investigate --incident INC-1003"

    def add_arguments(self, parser):
        parser.add_argument("--workflow", default="investigation")
        parser.add_argument("--request", default="")
        parser.add_argument("--incident", default="")
        parser.add_argument("--ticket", default="")
        parser.add_argument("--tenant", default="default")

    def handle(self, *args, **o):
        from modules.agents.runner import start_run
        from modules.gateway.catalog import effective_models_for_default_user

        req = o["request"] or (f"Investigate incident {o['incident']}, find similar historical incidents and prepare a resolution plan."
                               if o["incident"] else f"Triage ticket {o['ticket']}")
        run = start_run(user=None, workflow=o["workflow"], request=req, models=effective_models_for_default_user(),
                        incident_key=o["incident"], ticket_key=o["ticket"], tenant=o["tenant"], background=False)
        run.refresh_from_db()
        self.stdout.write(self.style.SUCCESS(f"run {run.id}: {run.status}"))
        self.stdout.write((run.state_summary.get("report") or {}).get("markdown", run.error))
