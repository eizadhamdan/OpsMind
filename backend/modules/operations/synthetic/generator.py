"""Incremental synthetic data generator.

Every run creates a new DataBatch and APPENDS data: incident/ticket keys and release versions continue
from what exists, and the time window starts after the latest existing incident. Nothing is deleted.
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from django.db import transaction
from django.db.models import Max

from core.config import EVAL_DIR
from modules.operations.models import (SLA, Component, Customer, DataBatch, Incident, LogLine, Release,
                                       ReleaseChange, Service, Team, TelemetryPoint, Ticket)
from modules.operations.synthetic import documents as docs
from modules.operations.synthetic.catalog import CUSTOMERS, FAILURE_MODES, NON_INCIDENT_TICKETS, SERVICES, TEAMS

log = logging.getLogger(__name__)
START = datetime(2026, 1, 5, tzinfo=UTC)


@dataclass
class GenerateParams:
    batch: str
    incidents: int = 40
    tickets: int = 60
    days: int = 45
    seed: int = 7
    with_documents: bool = True
    enrich: int = 0  # number of incident descriptions to rewrite with Gemini
    tenant: str = "default"


def ensure_catalog(tenant: str) -> None:
    for key, (name, oncall) in TEAMS.items():
        Team.objects.get_or_create(tenant=tenant, key=key, defaults={"name": name, "oncall": oncall})
    for key, (name, tier, prod, sec, team, _deps, comps, desc) in SERVICES.items():
        svc, _ = Service.objects.get_or_create(tenant=tenant, key=key, defaults=dict(
            name=name, tier=tier, is_production=prod, is_security_critical=sec, description=desc,
            owner_team=Team.objects.get(tenant=tenant, key=team)))
        for cname, impl in comps.items():
            Component.objects.get_or_create(tenant=tenant, key=f"{key}/{cname}",
                                            defaults={"name": cname, "service": svc, "implementation": impl})
    for key, (*_, deps, _c, _d) in SERVICES.items():
        svc = Service.objects.get(tenant=tenant, key=key)
        svc.depends_on.set(Service.objects.filter(tenant=tenant, key__in=deps))
    for key, name, plan, strategic in CUSTOMERS:
        Customer.objects.get_or_create(tenant=tenant, key=key, defaults={"name": name, "plan": plan, "is_strategic": strategic})
    for svc in Service.objects.filter(tenant=tenant):
        if not SLA.objects.filter(tenant=tenant, service=svc).exists():
            SLA.objects.create(tenant=tenant, service=svc, availability_target={1: 99.95, 2: 99.9, 3: 99.5}[svc.tier],
                               response_minutes={1: 15, 2: 60, 3: 240}[svc.tier], resolution_hours={1: 4, 2: 24, 3: 72}[svc.tier])


def _next_number(model, prefix: str, tenant: str, start: int) -> int:
    keys = model.objects.filter(tenant=tenant, key__startswith=prefix).values_list("key", flat=True)
    nums = [int(k.split("-")[1]) for k in keys if k.split("-")[1].isdigit()]
    return max(nums, default=start - 1) + 1


def _bump(version: str) -> str:
    major, minor, _patch = (int(x) for x in version.split("."))
    return f"{major}.{minor + 1}.0"


def _window_start(tenant: str) -> datetime:
    latest = Incident.objects.filter(tenant=tenant).aggregate(m=Max("opened_at"))["m"]
    return (latest + timedelta(days=1)) if latest else START


@transaction.atomic
def generate_batch(p: GenerateParams, progress=lambda f, m: None) -> dict:
    if DataBatch.objects.filter(tenant=p.tenant, name=p.batch).exists():
        raise ValueError(f"Batch '{p.batch}' already exists — choose a new name (data is append-only).")
    rng = random.Random(f"{p.seed}:{p.batch}")
    ensure_catalog(p.tenant)
    batch = DataBatch.objects.create(tenant=p.tenant, name=p.batch, seed=p.seed, params=p.__dict__)
    t0 = _window_start(p.tenant)
    services = {s.key: s for s in Service.objects.filter(tenant=p.tenant)}
    customers = list(Customer.objects.filter(tenant=p.tenant))
    progress(0.05, "catalog ready")

    # ---------------- releases: one per release-heavy service per batch
    releases: dict[str, Release] = {}
    release_docs = []
    for skey in ["billing-api", "payments-gateway", "auth-service", "search-service", "web-app", "api-gateway",
                 "notification-service", "data-pipeline"]:
        svc = services[skey]
        last = Release.objects.filter(tenant=p.tenant, service=svc).order_by("-released_at").first()
        version = _bump(last.version) if last else "2.4.0"
        rel = Release.objects.create(tenant=p.tenant, service=svc, version=version, batch=batch,
                                     released_at=t0 + timedelta(days=rng.randint(0, max(1, p.days // 3))))
        comps = list(svc.components.all())
        changes = []
        for comp in rng.sample(comps, k=min(len(comps), rng.randint(2, 3))):
            ctype = rng.choice(["feature", "fix", "config", "dependency", "replacement"])
            prev = comp.implementation
            new_impl = ""
            if ctype == "replacement":
                new_impl = f"{prev.split('-v')[0].split('-')[0]}-v{rng.randint(5, 9)}"
                desc = f"Replaced {comp.name} implementation {prev} with {new_impl}."
                comp.implementation = new_impl
                comp.save(update_fields=["implementation"])
            else:
                desc = {"feature": f"Added batching support to {comp.name}.",
                        "fix": f"Fixed retry handling in {comp.name}.",
                        "config": f"Changed default timeouts and pool settings for {comp.name}.",
                        "dependency": f"Upgraded third-party libraries used by {comp.name}."}[ctype]
            risk = rng.choice(["low", "medium", "high"])
            ReleaseChange.objects.create(tenant=p.tenant, release=rel, component=comp, change_type=ctype,
                                         description=desc, risk=risk, previous_implementation=prev,
                                         new_implementation=new_impl)
            changes.append({"component": comp.name, "change_type": ctype, "description": desc, "risk": risk})
        rel.notes = " ".join(c["description"] for c in changes)
        rel.save(update_fields=["notes"])
        releases[skey] = rel
        release_docs.append((skey, version, rel.released_at.date().isoformat(), changes))
    progress(0.15, "releases created")

    # ---------------- incidents
    inc_no = _next_number(Incident, "INC-", p.tenant, 1001)
    fm_keys = list(FAILURE_MODES)
    incidents: list[Incident] = []
    telemetry: list[TelemetryPoint] = []
    logs: list[LogLine] = []
    for i in range(p.incidents):
        fm_key = rng.choice(fm_keys)
        fm = FAILURE_MODES[fm_key]
        skey, cname = rng.choice(fm["pairs"])
        svc = services[skey]
        comp = Component.objects.get(tenant=p.tenant, key=f"{skey}/{cname}")
        opened = t0 + timedelta(days=rng.uniform(1, p.days), hours=rng.uniform(0, 23))
        rel = releases.get(skey) if fm["release_related"] else None
        if rel and rel.released_at > opened:
            rel.released_at = opened - timedelta(hours=rng.randint(2, 30))
            rel.save(update_fields=["released_at"])
        is_outage = rng.random() < fm["outage_prob"]
        urgency = max(1, min(5, fm["urgency"] + (0 if is_outage else -1) + rng.choice([-1, 0, 0, 1])))
        severity = max(1, min(4, 5 - urgency + (0 if is_outage else 1)))
        customer = rng.choice(customers) if rng.random() < 0.7 else None
        symptoms = rng.sample(fm["symptoms"], k=min(2, len(fm["symptoms"])))
        impact = ("Customers cannot use the product" if is_outage else "Degraded experience for some customers")
        rel_txt = f" The issue started after deploying {skey} {rel.version}." if rel else ""
        cust_txt = f" Reported by {customer.name} ({customer.plan})." if customer else ""
        desc = (f"{impact}: {symptoms[0]}; {symptoms[-1]}.{rel_txt}{cust_txt} "
                f"Affected service: {skey}. Signal: {fm['metric']} abnormal.")
        symptom_templates = [
            f"Intermittent request failures in {skey}",
            f"Increased latency and degraded responses in {skey}",
            f"Unexpected customer impact for {skey}",
            f"Service health degradation in {skey}",
        ]
        safe_title = rng.choice(symptom_templates)
        status = "resolved" if rng.random() < 0.8 else rng.choice(["open", "investigating", "mitigated"])
        sla = svc.slas.first()
        duration_h = rng.uniform(0.3, 10)
        incident = Incident.objects.create(
            tenant=p.tenant, key=f"INC-{inc_no}", title=safe_title[:256], description=desc,
            status=status, severity=severity, opened_at=opened,
            resolved_at=opened + timedelta(hours=duration_h) if status == "resolved" else None,
            service=svc, component=comp, release=rel, customer=customer,
            root_cause=fm["root_cause"] if status == "resolved" else "",
            resolution=fm["resolution"] if status == "resolved" else "",
            sla_breached=bool(sla and duration_h > sla.resolution_hours),
            labels={"is_outage": is_outage, "component": comp.key, "service": skey, "urgency": urgency,
                    "security": fm["security"], "failure_mode": fm_key, "release_related": bool(rel),
                    "same_failure_group": f"{fm_key}:{comp.key}",
                    "template_id": f"{fm_key}:{cname}:{fm['metric']}",
                    "generation_batch": batch.name},
            batch=batch)
        inc_no += 1
        incidents.append(incident)
        for h in range(-24, 24):
            base = {"db_connections": 40, "error_rate": 0.4, "memory_mb": 900, "http_429_rate": 0.2, "queue_lag": 500,
                    "disk_used_pct": 55, "latency_p95_ms": 180, "replica_lag_s": 2}[fm["metric"]]
            factor = rng.uniform(3, 8) if 0 <= h < max(1, int(duration_h)) else rng.uniform(0.9, 1.1)
            telemetry.append(TelemetryPoint(tenant=p.tenant, service=svc, metric=fm["metric"],
                                            ts=opened + timedelta(hours=h), value=round(base * factor, 3)))
        for k, msg in enumerate(fm["logs"]):
            logs.append(LogLine(tenant=p.tenant, service=svc, ts=opened + timedelta(minutes=2 + 3 * k),
                                level="ERROR", message=f"[{cname}] {msg}", incident=incident))
        logs.append(LogLine(tenant=p.tenant, service=svc, ts=opened - timedelta(minutes=5), level="INFO",
                            message=f"[{cname}] health check ok"))
    TelemetryPoint.objects.bulk_create(telemetry, batch_size=2000)
    LogLine.objects.bulk_create(logs, batch_size=2000)
    progress(0.45, f"{len(incidents)} incidents")

    # ---------------- tickets
    tkt_no = _next_number(Ticket, "TKT-", p.tenant, 5001)
    for _ in range(p.tickets):
        customer = rng.choice(customers)
        opened = t0 + timedelta(days=rng.uniform(0, p.days))
        if rng.random() < 0.5 and incidents:
            inc = rng.choice(incidents)
            fm = FAILURE_MODES[inc.labels["failure_mode"]]
            queue = "security" if fm["security"] else "technical"
            subject = f"{inc.service.name} problem: {fm['symptoms'][0]}"[:256]
            body = (f"Since this morning {fm['symptoms'][0]}. "
                    f"{'Nothing works for our team.' if inc.labels['is_outage'] else 'It is slow but usable.'} "
                    f"We are a {customer.plan} customer.")
            labels = {"queue": queue, "is_outage": inc.labels["is_outage"], "urgency": inc.labels["urgency"],
                      "security": fm["security"], "related_incident": inc.key}
        else:
            queue, subject, body = rng.choice(NON_INCIDENT_TICKETS)
            labels = {"queue": queue, "is_outage": False, "urgency": 3 if queue == "security" else rng.choice([1, 2]),
                      "security": queue == "security"}
        Ticket.objects.create(tenant=p.tenant, key=f"TKT-{tkt_no}", subject=subject, body=body, customer=customer,
                              opened_at=opened, labels=labels, batch=batch)
        tkt_no += 1
    progress(0.55, "tickets created")

    counts = {"incidents": len(incidents), "tickets": p.tickets, "releases": len(releases), "documents": 0, "qrels": 0}

    # ---------------- documents (registered for ingestion; versioned by title)
    doc_ids = []
    if p.with_documents:
        from modules.knowledge.ingestion.registry import register_document

        generated: list[docs.GeneratedDoc] = []
        for skey, svc in services.items():
            deps = list(svc.depends_on.values_list("key", flat=True))
            dependents = list(svc.dependents.values_list("key", flat=True))
            info = {"key": skey, "name": svc.name, "description": svc.description, "tier": svc.tier,
                    "team": svc.owner_team.key if svc.owner_team else "", "is_production": svc.is_production,
                    "depends_on": deps, "dependents": dependents,
                    "components": [{"name": c.name, "implementation": c.implementation} for c in svc.components.all()]}
            generated.append(docs.architecture_doc(info))
            modes = [{"key": k, **fm} for k, fm in FAILURE_MODES.items() if any(s == skey for s, _ in fm["pairs"])]
            if modes:
                generated.append(docs.runbook_doc(info, modes))
        for skey, version, date, changes in release_docs:
            generated.append(docs.release_notes_doc(skey, version, date, changes))
        oncall = rng.choice(list(TEAMS))
        window_day = rng.choice(["Tuesday", "Wednesday", "Thursday"])
        generated.append(docs.scanned_memo_doc(p.batch, [
            (f"Which team covers weekend escalations for batch {p.batch}?",
             f"Weekend escalation owner for this period: {TEAMS[oncall][0]} ({TEAMS[oncall][1]}).", TEAMS[oncall][0]),
            (f"When is the maintenance window for batch {p.batch}?",
             f"Database maintenance window: every {window_day} 02:00-04:00 UTC.", window_day),
        ]))
        for inc in [i for i in incidents if i.status == "resolved" and i.severity <= 2][:5]:
            fm = FAILURE_MODES[inc.labels["failure_mode"]]
            generated.append(docs.postmortem_doc({
                "key": inc.key, "title": inc.title, "service": inc.service.key, "component": inc.component.name,
                "severity": inc.severity, "opened_at": inc.opened_at.isoformat(timespec="minutes"),
                "description": inc.description, "root_cause": inc.root_cause, "resolution": inc.resolution,
                "metric": fm["metric"]}))
        qrels = []
        for g in generated:
            doc_ids.append(register_document(title=g.title, data=g.pdf, filename=f"{g.title}.pdf", doc_type=g.doc_type,
                                             source_type="synthetic", metadata={**g.metadata, "batch": p.batch},
                                             tenant=p.tenant, ingest=False))
            for q in g.qrels:
                qrels.append({**q, "batch": p.batch})
        _append_qrels(qrels)
        counts.update(documents=len(generated), qrels=len(qrels))
    progress(0.75, f"{counts['documents']} documents registered")

    batch.counts = counts
    batch.save(update_fields=["counts"])
    return {"batch": p.batch, "counts": counts, "document_version_ids": [d for d in doc_ids if d]}


def _append_qrels(qrels: list[dict]) -> None:
    import json

    path = EVAL_DIR / "datasets" / "retrieval_qrels.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_text(encoding="utf-8").count("\n") if path.exists() else 0
    with open(path, "a", encoding="utf-8") as fh:
        for i, q in enumerate(qrels):
            fh.write(json.dumps({"qid": f"q{existing + i + 1}", **q}) + "\n")


def enrich_incidents(incident_ids: list[int], model: str | None = None) -> int:
    """Optionally rewrite descriptions with Gemini so text looks less templated."""
    from modules.gateway.gateway import get_gateway
    from modules.gateway.prompts import get_prompt

    gw = get_gateway()
    prompt = get_prompt("enrich_incident")
    n = 0
    for inc in Incident.objects.filter(id__in=incident_ids):
        res = gw.generate(role="fast", model=model, prompt=prompt.render(text=inc.description), prompt_ref=prompt,
                          purpose="data.enrich", temperature=0.7, use_cache=False)
        if res.text.strip():
            inc.description = res.text.strip()
            inc.save(update_fields=["description"])
            n += 1
    return n
