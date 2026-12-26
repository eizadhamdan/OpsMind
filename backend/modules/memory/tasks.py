from celery import shared_task

from core.models import Job


@shared_task(name="modules.memory.tasks.expire_memories")
def expire_memories() -> int:
    from modules.memory.lifecycle import expire

    return expire()


@shared_task(name="modules.memory.tasks.consolidate_memories")
def consolidate_memories() -> int:
    from modules.memory.lifecycle import consolidate
    from modules.memory.models import MemoryItem

    tenants = set(MemoryItem.objects.values_list("tenant", flat=True))
    return sum(len(consolidate(t)) for t in tenants)


@shared_task(name="modules.memory.tasks.maintenance_task")
def maintenance_task(job_id: str, action: str) -> None:
    from modules.gateway.catalog import effective_models_for_default_user
    from modules.memory import lifecycle
    from modules.memory.memo.trainer import train

    job = Job.objects.get(id=job_id)
    tenant = job.params.get("tenant", "default")
    job.update(status=Job.Status.RUNNING, message=action)
    try:
        models = effective_models_for_default_user()
        if action == "consolidate":
            result = {"clusters": lifecycle.consolidate(tenant, models)}
        elif action == "expire":
            result = {"expired": lifecycle.expire(tenant)}
        else:
            result = train(tenant, models)
        job.update(status=Job.Status.SUCCEEDED, progress=1, message="done", result=result)
    except Exception as exc:
        job.update(status=Job.Status.FAILED, message=str(exc))
