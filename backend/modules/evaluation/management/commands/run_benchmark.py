import json

from django.core.management.base import BaseCommand

from modules.evaluation.registry import SUITES


class Command(BaseCommand):
    help = "Run a benchmark suite synchronously and save results to evaluation/results/."

    def add_arguments(self, parser):
        parser.add_argument("--suite", required=True, choices=list(SUITES))
        parser.add_argument("--params", default="{}", help='JSON, e.g. \'{"limit": 10}\'')
        parser.add_argument("--tenant", default="default")

    def handle(self, *args, **o):
        from modules.evaluation.models import BenchmarkRun
        from modules.evaluation.tasks import run_benchmark_task

        br = BenchmarkRun.objects.create(tenant=o["tenant"], suite=o["suite"], params=json.loads(o["params"]))
        run_benchmark_task.run(str(br.id))
        br.refresh_from_db()
        self.stdout.write(self.style.SUCCESS(f"{br.status}: {br.message}"))
        self.stdout.write(json.dumps(br.results.get("metrics", {}), indent=2, default=str))
        for t in br.results.get("tables", []):
            self.stdout.write(f"\n## {t['title']}")
            for r in t["rows"]:
                self.stdout.write(json.dumps(r, default=str))
