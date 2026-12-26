import json
import logging

from celery import shared_task
from django.utils import timezone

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

    def progress(f: float, msg: str):
        BenchmarkRun.objects.filter(id=run_id).update(progress=max(0, min(1, f)), message=msg[:500])

    try:
        module = SUITES[br.suite][0]
        models = effective_models_for_default_user(br.params.get("models"))
        results = module.run(br.params, progress, br.tenant, models)
        results["models"] = models
        br.results = json.loads(json.dumps(results, default=str))
        br.status = "succeeded"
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
