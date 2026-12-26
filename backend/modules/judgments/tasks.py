from celery import shared_task

from core.models import Job


@shared_task(name="modules.judgments.tasks.train_classifiers_task")
def train_classifiers_task(job_id: str) -> None:
    from modules.judgments.datasets import train_classifiers

    job = Job.objects.get(id=job_id)
    job.update(status=Job.Status.RUNNING, message="training")
    try:
        job.update(status=Job.Status.SUCCEEDED, progress=1, message="done", result=train_classifiers(job.params["tenant"]))
    except Exception as exc:
        job.update(status=Job.Status.FAILED, message=str(exc))
