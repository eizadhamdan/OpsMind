"""Labelled judgment datasets derived from operational data (deterministic train/val/test split)."""
from __future__ import annotations

import hashlib

from modules.operations.models import Component, Incident, Ticket


def split_for(key: str) -> str:
    h = int(hashlib.md5(key.encode()).hexdigest(), 16) % 100
    return "train" if h < 60 else ("val" if h < 80 else "test")


def split_template_group(template_id: str, seed: int = 42) -> str:
    h = int(hashlib.md5(f"{seed}:{template_id}".encode()).hexdigest(), 16) % 100
    return "train" if h < 60 else ("val" if h < 80 else "test")


def _yn(b: bool) -> str:
    return "yes" if b else "no"


def incident_examples(tenant: str) -> list[dict]:
    out = []
    for i in Incident.objects.filter(tenant=tenant, source="synthetic").exclude(labels={}):
        lb = i.labels
        split = split_template_group(str(lb.get("template_id") or lb.get("failure_mode") or i.key))
        out.append({"id": i.key, "text": i.description, "split": split,
                    "random_split": split_for(i.key),
                    "template_id": lb.get("template_id", ""),
                    "generation_batch": lb.get("generation_batch", ""),
                    "labels": {"is_outage": _yn(lb["is_outage"]), "component": lb["component"],
                               "urgency": str(lb["urgency"]), "security_issue": _yn(lb["security"])}})
    return out


def ticket_examples(tenant: str) -> list[dict]:
    return [{"id": t.key, "text": f"{t.subject}\n{t.body}", "split": split_for(t.key),
             "labels": {"queue": t.labels["queue"], "is_outage": _yn(t.labels["is_outage"]),
                        "urgency": str(t.labels["urgency"]), "security_issue": _yn(t.labels["security"])}}
            for t in Ticket.objects.filter(tenant=tenant).exclude(labels={})]


def components(tenant: str) -> list[str]:
    return list(Component.objects.filter(tenant=tenant).order_by("key").values_list("key", flat=True))


def examples(question_set: str, tenant: str) -> list[dict]:
    return incident_examples(tenant) if question_set == "incident" else ticket_examples(tenant)


def train_classifiers(tenant: str) -> dict:
    import joblib

    from modules.judgments.backends.classifier import model_file, train_one
    from modules.judgments.questions import incident_questions, ticket_questions

    report = {}
    for qset, questions in (("incident", incident_questions(components(tenant))), ("ticket", ticket_questions())):
        data = [e for e in examples(qset, tenant) if e["split"] == "train"]
        for q in questions:
            texts = [e["text"] for e in data]
            labels = [e["labels"][q.name] for e in data]
            if len(set(labels)) < 2:
                report[f"{qset}/{q.name}"] = "skipped (single class)"
                continue
            pipe = train_one(texts, labels)
            path = model_file(qset, q.name)
            path.parent.mkdir(parents=True, exist_ok=True)
            joblib.dump(pipe, path)
            report[f"{qset}/{q.name}"] = f"trained on {len(texts)} examples, {len(set(labels))} classes"
    return report
