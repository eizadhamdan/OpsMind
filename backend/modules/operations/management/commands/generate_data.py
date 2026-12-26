from django.core.management.base import BaseCommand

from core.models import Job


class Command(BaseCommand):
    help = "Append a new synthetic data batch (incidents, tickets, releases, telemetry, PDFs) and ingest it."

    def add_arguments(self, parser):
        parser.add_argument("--batch", required=True, help="Unique batch name, e.g. batch-002")
        parser.add_argument("--incidents", type=int, default=40)
        parser.add_argument("--tickets", type=int, default=60)
        parser.add_argument("--days", type=int, default=45)
        parser.add_argument("--seed", type=int, default=7)
        parser.add_argument("--no-docs", action="store_true")
        parser.add_argument("--no-ingest", action="store_true")
        parser.add_argument("--enrich", type=int, default=0, help="Rewrite N incident descriptions with Gemini")
        parser.add_argument("--tenant", default="default")

    def handle(self, *args, **o):
        from modules.operations.tasks import generate_data_task

        params = {"batch": o["batch"], "incidents": o["incidents"], "tickets": o["tickets"], "days": o["days"],
                  "seed": o["seed"], "with_documents": not o["no_docs"], "enrich": o["enrich"],
                  "ingest": not o["no_ingest"], "tenant": o["tenant"]}
        job = Job.objects.create(tenant=o["tenant"], kind="generate_data", params=params)
        generate_data_task.run(str(job.id))
        job.refresh_from_db()
        self.stdout.write(self.style.SUCCESS(f"{job.status}: {job.message}"))
        self.stdout.write(str(job.result))
