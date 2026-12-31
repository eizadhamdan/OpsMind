"""Read-only investigation tools. Ordinary deterministic functions: no agent needed for these."""
from __future__ import annotations

from datetime import timedelta
from statistics import mean

from django.utils.dateparse import parse_datetime

from modules.agents.tools.registry import ToolContext, tool
from modules.operations.models import Incident, LogLine, Release, Service, TelemetryPoint


def _svc(tenant: str, key: str) -> Service | None:
    key = (key or "").removeprefix("svc:").strip()
    return Service.objects.filter(tenant=tenant, key=key).first()


@tool("search_documents", "Hybrid multimodal search over technical documents (manuals, runbooks, release notes, "
      "architecture diagrams, postmortems). Returns evidence with ids like E7.",
      {"query": {"type": "string", "description": "what to look for"}, "k": {"type": "integer"}}, ["query"])
def search_documents(args: dict, ctx: ToolContext):
    from modules.knowledge.retrieval.service import search

    res = search(args["query"], tenant=ctx.tenant, k=int(args.get("k", 4)), models=ctx.models)
    out = []
    for e in res.evidence:
        target_key = ctx.incident_key or ""
        if e.doc_type == "postmortem":
            continue
        if target_key and (target_key in e.document_title or target_key in e.text):
            continue
        if "root cause" in e.text.lower() and "postmortem" in e.document_title.lower():
            continue
        eid = f"E{len(ctx.evidence) + 1}"
        item = {**e.__dict__, "id": eid}
        if not any(x["page_id"] == e.page_id for x in ctx.evidence):
            ctx.evidence.append(item)
        else:
            eid = next(x["id"] for x in ctx.evidence if x["page_id"] == e.page_id)
        out.append({"id": eid, "document": e.document_title, "page": e.page_number, "text": e.text[:700]})
    return {"results": out}


@tool("find_similar_incidents", "Vector search for historical incidents similar to a description.",
      {"description": {"type": "string"}, "k": {"type": "integer"}}, ["description"])
def find_similar(args: dict, ctx: ToolContext):
    from modules.knowledge.incident_index import similar_incidents

    return {"incidents": [{k: v for k, v in i.items() if k != "description"}
                          for i in similar_incidents(args["description"], ctx.tenant, int(args.get("k", 5)), ctx.incident_key,
                                                     ctx.models.get("embedding"))]}


@tool("get_incident", "Get an incident by key (e.g. INC-1042) including logs and linked release.",
      {"key": {"type": "string"}}, ["key"])
def get_incident(args: dict, ctx: ToolContext):
    i = Incident.objects.filter(tenant=ctx.tenant, key=args["key"]).select_related("service", "component", "release", "customer").first()
    if not i:
        return {"error": "not found"}
    return {"key": i.key, "title": i.title, "description": i.description, "status": i.status, "severity": i.severity,
            "opened_at": i.opened_at.isoformat(), "service": i.service.key if i.service else None,
            "component": i.component.key if i.component else None, "release": i.release.version if i.release else None,
            "customer": i.customer.name if i.customer else None, "sla_breached": i.sla_breached,
            "logs": [f"{log.ts.isoformat()} {log.level} {log.message}" for log in i.logs.all()[:15]]}


@tool("query_incidents", "Query historical incidents with filters (service key, component key, status, look-back days).",
      {"service": {"type": "string"}, "component": {"type": "string"}, "status": {"type": "string"},
       "days": {"type": "integer"}, "limit": {"type": "integer"}})
def query_incidents(args: dict, ctx: ToolContext):
    qs = Incident.objects.filter(tenant=ctx.tenant).select_related("service", "component", "release")
    if args.get("service"):
        qs = qs.filter(service__key=args["service"].removeprefix("svc:"))
    if args.get("component"):
        qs = qs.filter(component__key__icontains=args["component"].removeprefix("cmp:"))
    if args.get("status"):
        qs = qs.filter(status=args["status"])
    if args.get("days") and (latest := qs.first()):
        qs = qs.filter(opened_at__gte=latest.opened_at - timedelta(days=int(args["days"])))
    return {"incidents": [{"key": i.key, "title": i.title, "opened_at": i.opened_at.date().isoformat(), "status": i.status,
                           "component": i.component.key if i.component else None,
                           "release": i.release.version if i.release else None}
                          for i in qs[: int(args.get("limit", 10))]]}


@tool("get_release_changes", "List recent releases of a service and the component changes in each.",
      {"service": {"type": "string"}, "version": {"type": "string"}, "limit": {"type": "integer"}}, ["service"])
def get_release_changes(args: dict, ctx: ToolContext):
    qs = Release.objects.filter(tenant=ctx.tenant, service__key=args["service"].removeprefix("svc:")).prefetch_related("changes__component")
    if args.get("version"):
        qs = qs.filter(version=args["version"])
    return {"releases": [{"version": r.version, "released_at": r.released_at.isoformat(),
                          "changes": [{"component": c.component.key if c.component else None, "type": c.change_type,
                                       "description": c.description, "risk": c.risk} for c in r.changes.all()]}
                         for r in qs[: int(args.get("limit", 3))]]}


@tool("query_telemetry", "Summarize a service metric around an incident or time (baseline vs peak, anomaly ratio). "
      "Metrics: error_rate, db_connections, memory_mb, http_429_rate, queue_lag, disk_used_pct, latency_p95_ms, replica_lag_s.",
      {"service": {"type": "string"}, "metric": {"type": "string"}, "incident_key": {"type": "string"},
       "around": {"type": "string", "description": "ISO timestamp"}, "hours": {"type": "integer"}}, ["service"])
def query_telemetry(args: dict, ctx: ToolContext):
    svc = _svc(ctx.tenant, args["service"])
    if not svc:
        return {"error": "unknown service"}
    center = None
    if args.get("incident_key"):
        inc = Incident.objects.filter(tenant=ctx.tenant, key=args["incident_key"]).first()
        center = inc.opened_at if inc else None
    center = center or (parse_datetime(args["around"]) if args.get("around") else None)
    qs = TelemetryPoint.objects.filter(tenant=ctx.tenant, service=svc)
    if args.get("metric"):
        qs = qs.filter(metric=args["metric"])
    if center:
        h = int(args.get("hours", 24))
        qs = qs.filter(ts__gte=center - timedelta(hours=h), ts__lte=center + timedelta(hours=h))
    pts = list(qs.order_by("ts").values("metric", "ts", "value")[:2000])
    if not pts:
        return {"metrics": {}, "note": "no telemetry found"}
    out = {}
    for m in {p["metric"] for p in pts}:
        series = [p for p in pts if p["metric"] == m]
        before = [p["value"] for p in series if center and p["ts"] < center] or [p["value"] for p in series[: len(series) // 3 or 1]]
        peak = max(series, key=lambda p: p["value"])
        base = mean(before) if before else 0.0
        out[m] = {"baseline": round(base, 3), "peak": round(peak["value"], 3), "peak_at": peak["ts"].isoformat(),
                  "anomaly_ratio": round(peak["value"] / base, 2) if base else None, "points": len(series)}
    return {"service": svc.key, "metrics": out}


@tool("search_logs", "Search service log lines (optionally only those linked to an incident).",
      {"service": {"type": "string"}, "contains": {"type": "string"}, "incident_key": {"type": "string"},
       "limit": {"type": "integer"}}, ["service"])
def search_logs(args: dict, ctx: ToolContext):
    qs = LogLine.objects.filter(tenant=ctx.tenant, service__key=args["service"].removeprefix("svc:"))
    if args.get("incident_key"):
        qs = qs.filter(incident__key=args["incident_key"])
    if args.get("contains"):
        qs = qs.filter(message__icontains=args["contains"])
    return {"lines": [f"{x.ts.isoformat()} {x.level} {x.message}" for x in qs.order_by("-ts")[: int(args.get("limit", 20))]]}


@tool("recall_memories", "Recall persistent memories (facts, past investigations, procedures, temporal changes). "
      "Optionally as of an ISO date.", {"query": {"type": "string"}, "k": {"type": "integer"}, "as_of": {"type": "string"}}, ["query"])
def recall_memories(args: dict, ctx: ToolContext):
    from modules.memory.retrieval import recall

    as_of = parse_datetime(args["as_of"]) if args.get("as_of") else None
    return {"memories": [{"type": m.type, "content": m.content, "score": m.score, "valid_from": m.valid_from,
                          "valid_to": m.valid_to} for m in recall(args["query"], tenant=ctx.tenant, k=int(args.get("k", 5)),
                                                                  as_of=as_of, model=ctx.models.get("embedding"))]}


@tool("graph_neighbors", "Explore the knowledge graph around an entity: 'svc:<service>', 'cmp:<service>/<component>', "
      "'inc:<INC-key>', 'rel:<service>@<version>'.", {"entity": {"type": "string"}, "depth": {"type": "integer"}}, ["entity"])
def graph_neighbors(args: dict, ctx: ToolContext):
    from modules.knowledge.graph.store import get_graph_store

    key = args["entity"]
    if ":" not in key:
        key = f"svc:{key}"
    g = get_graph_store().neighbors(ctx.tenant, key, min(2, int(args.get("depth", 1))), 60)
    return {"nodes": [n["key"] for n in g["nodes"]][:60], "edges": [f"{e['src']} -{e['rel']}-> {e['dst']}" for e in g["edges"]][:80]}


@tool("get_service_info", "Service metadata: tier, production flag, security criticality, owner team, dependencies, SLA.",
      {"service": {"type": "string"}}, ["service"])
def get_service_info(args: dict, ctx: ToolContext):
    s = _svc(ctx.tenant, args["service"])
    if not s:
        return {"error": "unknown service"}
    sla = s.slas.first()
    return {"key": s.key, "name": s.name, "tier": s.tier, "is_production": s.is_production,
            "is_security_critical": s.is_security_critical, "owner_team": s.owner_team.key if s.owner_team else None,
            "depends_on": list(s.depends_on.values_list("key", flat=True)),
            "components": {c.key: c.implementation for c in s.components.all()},
            "sla": {"availability": sla.availability_target, "response_minutes": sla.response_minutes,
                    "resolution_hours": sla.resolution_hours} if sla else None}
