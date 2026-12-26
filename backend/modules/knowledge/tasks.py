from celery import shared_task


@shared_task(name="modules.knowledge.tasks.ingest_version_task", autoretry_for=(ConnectionError,), max_retries=2)
def ingest_version_task(version_id: str) -> dict:
    from modules.knowledge.ingestion.pipeline import ingest_version
    from modules.knowledge.models import DocumentVersion

    from core.context import current_tenant

    v = DocumentVersion.objects.get(id=version_id)
    current_tenant.set(v.tenant)
    return ingest_version(version_id)
