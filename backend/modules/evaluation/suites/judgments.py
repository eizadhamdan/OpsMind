"""Judgment benchmark: decision model vs generative LLM vs open-weight vs classifier (vs ensemble).
Accuracy, Brier, ECE, reliability diagrams, coverage-vs-error, thresholds tuned on validation only."""
from __future__ import annotations

from collections import defaultdict

from modules.evaluation import metrics as M
from modules.evaluation.suites.common import chart, table
from modules.judgments import datasets
from modules.judgments.questions import incident_questions, ticket_questions
from modules.judgments.service import evaluate

DEFAULTS = {"question_set": "incident", "backends": ["decision", "llm", "classifier"], "limit_val": 20, "limit_test": 20,
            "target_error": 0.1}


def run(params: dict, progress, tenant: str, models: dict) -> dict:
    p = {**DEFAULTS, **params}
    qset = p["question_set"]
    questions = incident_questions(datasets.components(tenant)) if qset == "incident" else ticket_questions()
    data = datasets.examples(qset, tenant)
    val = [e for e in data if e["split"] == "val"][: int(p["limit_val"])]
    test = [e for e in data if e["split"] == "test"][: int(p["limit_test"])]
    if not test:
        return {"metrics": {}, "notes": ["No labelled data. Generate synthetic data first."]}
    if "classifier" in p["backends"]:
        datasets.train_classifiers(tenant)
    preds: dict = defaultdict(lambda: defaultdict(list))  # (backend, split) -> question -> [(judgment, label)]
    latency: dict = defaultdict(list)
    total = len(p["backends"]) * (len(val) + len(test))
    done = 0
    for backend in p["backends"]:
        for split, exs in (("val", val), ("test", test)):
            for e in exs:
                done += 1
                progress(done / total, f"{backend} {split} {e['id']}")
                try:
                    res = evaluate(qset, e["text"], questions, backend=backend, models=models, subject=f"bench:{e['id']}", persist=False)
                except Exception as exc:
                    preds[(backend, "errors")]["_"].append(str(exc)[:200])
                    continue
                latency[backend].append(res.latency_ms)
                for q in questions:
                    j = res.judgments.get(q.name)
                    if j:
                        preds[(backend, split)][q.name].append((j, e["labels"][q.name]))
    rows, rel_data, cov_data = [], [], []
    for backend in p["backends"]:
        for q in questions:
            val_pairs, test_pairs = preds[(backend, "val")][q.name], preds[(backend, "test")][q.name]
            if not test_pairs:
                continue
            correct = [int(j.label == lab) for j, lab in test_pairs]
            y_true = [lab for _, lab in test_pairs]
            y_pred = [j.label for j, _ in test_pairs]
            try:
                from sklearn.metrics import balanced_accuracy_score, f1_score, precision_recall_fscore_support
                macro_f1 = f1_score(y_true, y_pred, average="macro", zero_division=0)
                weighted_f1 = f1_score(y_true, y_pred, average="weighted", zero_division=0)
                balanced_accuracy = balanced_accuracy_score(y_true, y_pred)
                precision, recall, _, _ = precision_recall_fscore_support(y_true, y_pred, zero_division=0)
            except Exception:
                macro_f1 = weighted_f1 = balanced_accuracy = 0.0
                precision = recall = []
            if q.type == "noul":
                conf_t = [max(j.p_yes, 1 - j.p_yes) for j, _ in test_pairs]
                brier = M.brier_binary([j.p_yes for j, _ in test_pairs], [int(lab == "yes") for _, lab in test_pairs])
            else:
                conf_t = [max(j.probabilities.values()) if j.probabilities else j.confidence for j, _ in test_pairs]
                brier = M.brier_multiclass([j.probabilities for j, _ in test_pairs], [lab for _, lab in test_pairs])
            conf_v = [(max(j.p_yes, 1 - j.p_yes) if q.type == "noul" else (max(j.probabilities.values()) if j.probabilities else j.confidence))
                      for j, _ in val_pairs]
            corr_v = [int(j.label == lab) for j, lab in val_pairs]
            thr = M.tune_threshold(conf_v, corr_v, p["target_error"]) if val_pairs else 0.5
            sel = M.selective_at(conf_t, correct, thr)
            rows.append({"backend": backend, "question": q.name, "n_test": len(test_pairs), "accuracy": round(sum(correct) / len(correct), 4),
                         "macro_f1": round(macro_f1, 4), "weighted_f1": round(weighted_f1, 4),
                         "balanced_accuracy": round(balanced_accuracy, 4),
                         "brier": round(brier, 4), "ece": round(M.ece(conf_t, correct), 4), "val_threshold": sel["threshold"],
                         "test_coverage": sel["coverage"], "test_error_at_thr": sel["error"]})
            for b in M.reliability_bins(conf_t, correct):
                rel_data.append({"series": f"{backend}:{q.name}", **b})
            for c in M.coverage_risk(conf_t, correct):
                cov_data.append({"series": f"{backend}:{q.name}", **c})
    lat_rows = [{"backend": b, "p50_ms": round(M.percentile(v, 50), 1), "p95_ms": round(M.percentile(v, 95), 1),
                 "throughput_per_s": round(1000 / max(1e-6, M.percentile(v, 50)), 2)} for b, v in latency.items()]
    errors = {b: preds[(b, "errors")]["_"][:3] for b in p["backends"] if preds[(b, "errors")]["_"]}
    return {
        "metrics": {"question_set": qset, "val_examples": len(val), "test_examples": len(test), "errors": errors},
        "tables": [table("Per-question test metrics (thresholds tuned on validation)", rows), table("Latency", lat_rows)],
        "charts": [chart("bar", "Accuracy by backend & question", rows, "question", ["accuracy"], group="backend"),
                   chart("bar", "Brier score (lower is better)", rows, "question", ["brier"], group="backend"),
                   chart("bar", "ECE (lower is better)", rows, "question", ["ece"], group="backend"),
                   chart("reliability", "Reliability diagrams", rel_data, "avg_confidence", ["accuracy"], group="series"),
                   chart("line", "Coverage vs error", cov_data, "coverage", ["error"], group="series"),
                   chart("bar", "Latency p50 / p95 (ms)", lat_rows, "backend", ["p50_ms", "p95_ms"])],
        "notes": ["Same input text, same atomic questions and the same splits for every backend; thresholds are tuned on the "
                  "validation split only and reported on the independent test split."],
    }
