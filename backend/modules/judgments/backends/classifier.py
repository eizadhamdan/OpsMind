"""Approach D: conventional classifier (TF-IDF + logistic regression, probability-calibrated) per question."""
from __future__ import annotations

import time
from functools import lru_cache
from pathlib import Path

from core.config import DATA_DIR
from modules.judgments.backends.base import BackendResult, Judgment, expected_score
from modules.judgments.questions import QuestionSpec

MODEL_DIR = DATA_DIR / "models" / "classifiers"


class NotTrained(RuntimeError):
    pass


def model_file(question_set: str, question: str) -> Path:
    return MODEL_DIR / question_set / f"{question}.joblib"


@lru_cache(maxsize=64)
def _load(path: str, mtime: float):
    import joblib

    return joblib.load(path)


def train_one(texts: list[str], labels: list[str]):
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    from collections import Counter

    min_class = min(Counter(labels).values())
    clf = LogisticRegression(max_iter=3000, C=4.0, class_weight="balanced")
    if min_class >= 3:
        clf = CalibratedClassifierCV(clf, cv=min(3, min_class), method="sigmoid")
    pipe = Pipeline([("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1)), ("clf", clf)])
    pipe.fit(texts, labels)
    return pipe


class ClassifierBackend:
    name = "classifier"

    def __init__(self, question_set: str):
        self.question_set = question_set

    def judge(self, input_text: str, questions: list[QuestionSpec], model: str | None = None) -> BackendResult:
        t = time.perf_counter()
        out = {}
        for q in questions:
            path = model_file(self.question_set, q.name)
            if not path.exists():
                raise NotTrained(f"No classifier for {self.question_set}/{q.name}; run `manage.py train_classifiers`")
            pipe = _load(str(path), path.stat().st_mtime)
            proba = pipe.predict_proba([input_text])[0]
            classes = [str(c) for c in pipe.classes_]
            probs = {c: float(p) for c, p in zip(classes, proba, strict=True)}
            for o in q.options():
                probs.setdefault(o, 0.0)
            conf = max(probs.values())
            if q.type == "noul":
                out[q.name] = Judgment(q.name, "noul", probs.get("yes", 0.0), probs, conf)
            elif q.type == "choice":
                out[q.name] = Judgment(q.name, "choice", max(probs, key=probs.get), probs, conf)
            else:
                out[q.name] = Judgment(q.name, "score", expected_score(probs), probs, conf)
        return BackendResult(self.name, "tfidf-logreg", out, (time.perf_counter() - t) * 1000, 0, 0, 0)
