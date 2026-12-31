import json
import logging
import subprocess
from django.utils import timezone
from celery import shared_task

from core.config import EVAL_DIR
from core.context import current_tenant

log = logging.getLogger(__name__)


@shared_task(name="modules.evaluation.tasks.run_benchmark_task")
def run_benchmark_task(run_id: str) -> None:
    from modules.evaluation.models import BenchmarkRun
    from modules.evaluation.registry import SUITES
    from modules.gateway.catalog import effective_models_for_default_user

    br = BenchmarkRun.objects.get(id=run_id)
    current_tenant.set(br.tenant)
    br.status = "running"
    br.save(update_fields=["status"])
    started_at = timezone.now()

    def progress(f: float, msg: str):
        BenchmarkRun.objects.filter(id=run_id).update(progress=max(0, min(1, f)), message=msg[:500])

    try:
        module = SUITES[br.suite][0]
        models = effective_models_for_default_user(br.params.get("models"))
        results = module.run(br.params, progress, br.tenant, models)
        results["models"] = models
        benchmark_status = results.get("benchmark_status", "completed")
        try:
            git_commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False,
                                        cwd=str(EVAL_DIR.parent)).stdout.strip()
        except Exception:
            git_commit = ""
        results["execution_metadata"] = {
            "benchmark_id": str(br.id),
            "suite": br.suite,
            "git_commit": git_commit,
            "dataset_version": br.params.get("dataset_version", "synthetic-current"),
            "split_strategy": br.params.get("split_strategy", "suite-default"),
            "random_seed": br.params.get("seed", 42),
            "model": models,
            "parameters": br.params,
            "started_at": started_at.isoformat(),
            "completed_at": timezone.now().isoformat(),
            "status": benchmark_status,
        }
        br.results = json.loads(json.dumps(results, default=str))
        br.status = benchmark_status if benchmark_status in {"completed", "partial"} else "succeeded"
        out = EVAL_DIR / "results" / f"{br.suite}_{timezone.now():%Y%m%d_%H%M%S}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"suite": br.suite, "params": br.params, **br.results}, indent=2, default=str), encoding="utf-8")
    except Exception as exc:
        log.exception("benchmark failed")
        br.status = "failed"
        br.message = str(exc)[:2000]
    br.progress = 1.0
    br.finished_at = timezone.now()
    br.save()
