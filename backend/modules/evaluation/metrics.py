"""Evaluation metrics (pure numpy / python; unit-tested)."""
from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np


def recall_at_k(ranked: Sequence, relevant: set, k: int) -> float:
    if not relevant:
        return 0.0
    return len(set(list(ranked)[:k]) & relevant) / len(relevant)


def ndcg_at_k(ranked: Sequence, relevant: set, k: int) -> float:
    dcg = sum(1.0 / math.log2(i + 2) for i, d in enumerate(list(ranked)[:k]) if d in relevant)
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return dcg / ideal if ideal else 0.0


def reciprocal_rank(ranked: Sequence, relevant: set) -> float:
    for i, d in enumerate(ranked):
        if d in relevant:
            return 1.0 / (i + 1)
    return 0.0


def brier_binary(p_yes: Sequence[float], y: Sequence[int]) -> float:
    p, t = np.asarray(p_yes, float), np.asarray(y, float)
    return float(np.mean((p - t) ** 2)) if len(p) else float("nan")


def brier_multiclass(probs: Sequence[dict], labels: Sequence[str]) -> float:
    out = []
    for pr, lab in zip(probs, labels, strict=True):
        keys = set(pr) | {lab}
        out.append(sum((pr.get(k, 0.0) - (1.0 if k == lab else 0.0)) ** 2 for k in keys))
    return float(np.mean(out)) if out else float("nan")


def reliability_bins(conf: Sequence[float], correct: Sequence[int], n_bins: int = 10) -> list[dict]:
    conf, correct = np.asarray(conf, float), np.asarray(correct, float)
    bins = []
    for b in range(n_bins):
        lo, hi = b / n_bins, (b + 1) / n_bins
        mask = (conf >= lo) & ((conf < hi) if b < n_bins - 1 else (conf <= hi))
        if mask.any():
            bins.append({"bin": f"{lo:.1f}-{hi:.1f}", "mid": round((lo + hi) / 2, 2), "avg_confidence": round(float(conf[mask].mean()), 4),
                         "accuracy": round(float(correct[mask].mean()), 4), "count": int(mask.sum())})
    return bins


def ece(conf: Sequence[float], correct: Sequence[int], n_bins: int = 10) -> float:
    n = len(conf)
    if not n:
        return float("nan")
    return float(sum(b["count"] / n * abs(b["accuracy"] - b["avg_confidence"]) for b in reliability_bins(conf, correct, n_bins)))


def coverage_risk(conf: Sequence[float], correct: Sequence[int], steps: int = 11) -> list[dict]:
    conf, correct = np.asarray(conf, float), np.asarray(correct, float)
    out = []
    for t in np.linspace(0, 1, steps):
        mask = conf >= t
        cov = float(mask.mean()) if len(conf) else 0.0
        err = float(1 - correct[mask].mean()) if mask.any() else 0.0
        out.append({"threshold": round(float(t), 2), "coverage": round(cov, 4), "error": round(err, 4)})
    return out


def tune_threshold(conf: Sequence[float], correct: Sequence[int], target_error: float = 0.1) -> float:
    """Smallest confidence threshold whose accepted-set error <= target (max coverage). Tune on VALIDATION only."""
    conf, correct = np.asarray(conf, float), np.asarray(correct, float)
    for t in sorted(set(np.round(conf, 4).tolist())):
        mask = conf >= t
        if mask.any() and 1 - correct[mask].mean() <= target_error:
            return float(t)
    return 1.01


def selective_at(conf: Sequence[float], correct: Sequence[int], threshold: float) -> dict:
    conf, correct = np.asarray(conf, float), np.asarray(correct, float)
    mask = conf >= threshold
    return {"threshold": round(threshold, 4), "coverage": round(float(mask.mean()), 4) if len(conf) else 0,
            "error": round(float(1 - correct[mask].mean()), 4) if mask.any() else 0.0}


def percentile(values: Sequence[float], q: float) -> float:
    return float(np.percentile(np.asarray(values, float), q)) if len(values) else 0.0
