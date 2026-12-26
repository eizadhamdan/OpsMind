from django.core.management.base import BaseCommand

from core.models import Job


class Command(BaseCommand):
    help = "Download public sources from config/public_sources.yaml and ingest them (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument("--no-ingest", action="store_true")
        parser.add_argument("--tenant", default="default")

    def handle(self, *args, **o):
        from modules.operations.tasks import fetch_public_task

        job = Job.objects.create(tenant=o["tenant"], kind="fetch_public",
                                 params={"tenant": o["tenant"], "ingest": not o["no_ingest"]})
        fetch_public_task.run(str(job.id))
        job.refresh_from_db()
        self.stdout.write(self.style.SUCCESS(f"{job.status}: {job.message}"))
        self.stdout.write(str(job.result))
