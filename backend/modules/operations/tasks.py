import logging

from celery import shared_task

from core.context import current_tenant
from core.models import Job

log = logging.getLogger(__name__)


def _post_load(job: Job, version_ids: list[str], start: float, tenant: str) -> dict:
    """Shared tail: ingest documents, index incidents for similarity, sync the knowledge graph."""
    from modules.knowledge.graph.sync import sync_graph
    from modules.knowledge.ingestion.pipeline import ingest_version
    from modules.knowledge.incident_index import index_incidents

    out = {"ingested": 0, "failed": []}
    sync_graph(tenant)  # entity nodes must exist before documents link to them
    span = 0.9 - start
    for i, vid in enumerate(version_ids):
        job.update(progress=start + span * i / max(1, len(version_ids)), message=f"ingesting document {i + 1}/{len(version_ids)}")
        try:
            ingest_version(vid)
            out["ingested"] += 1
        except Exception as exc:  # keep going; failures are visible in the job result
            log.exception("ingestion failed for %s", vid)
            out["failed"].append({"version_id": vid, "error": str(exc)[:300]})
    job.update(progress=0.92, message="indexing incidents for similarity search")
    out["incidents_indexed"] = index_incidents(tenant)
    job.update(progress=0.96, message="syncing knowledge graph")
    out["graph"] = sync_graph(tenant)
    return out


@shared_task(name="modules.operations.tasks.generate_data_task")
def generate_data_task(job_id: str) -> None:
    from modules.operations.models import Incident
    from modules.operations.synthetic.generator import GenerateParams, enrich_incidents, generate_batch

    job = Job.objects.get(id=job_id)
    p = dict(job.params)
    ingest = p.pop("ingest", True)
    current_tenant.set(p.get("tenant", "default"))
    job.update(status=Job.Status.RUNNING, message="generating synthetic data")
    try:
        params = GenerateParams(**p)
        result = generate_batch(params, progress=lambda f, m: job.update(progress=f * 0.5, message=m))
        if params.enrich:
            ids = list(Incident.objects.filter(batch__name=params.batch, tenant=params.tenant)
                       .values_list("id", flat=True)[: params.enrich])
            job.update(message=f"enriching {len(ids)} incidents with Gemini")
            result["enriched"] = enrich_incidents(ids)
        if ingest:
            result["post_load"] = _post_load(job, result.get("document_version_ids", []), 0.5, params.tenant)
        job.update(status=Job.Status.SUCCEEDED, progress=1.0, message="done", result=result)
    except Exception as exc:
        log.exception("generate_data failed")
        job.update(status=Job.Status.FAILED, message=str(exc))


@shared_task(name="modules.operations.tasks.fetch_public_task")
def fetch_public_task(job_id: str) -> None:
    from modules.operations.synthetic.public_sources import fetch_public_sources

    job = Job.objects.get(id=job_id)
    tenant = job.params.get("tenant", "default")
    current_tenant.set(tenant)
    job.update(status=Job.Status.RUNNING, message="downloading public sources")
    try:
        result = fetch_public_sources(tenant, progress=lambda f, m: job.update(progress=f * 0.4, message=m))
        if job.params.get("ingest", True):
            result["post_load"] = _post_load(job, result["document_version_ids"], 0.4, tenant)
        job.update(status=Job.Status.SUCCEEDED, progress=1.0, message="done", result=result)
    except Exception as exc:
        log.exception("fetch_public failed")
        job.update(status=Job.Status.FAILED, message=str(exc))
