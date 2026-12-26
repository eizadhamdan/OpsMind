"""MeMo-inspired parametric memory ("Memory as a Model").

Instead of only storing memories in an index, we TRAIN a small model whose parameters encode which memory
answers which kind of question. Architecture (numpy only, CPU-friendly):

    q (query embedding, d) ─► W (d×d learned adapter, init = I) ─► z = qW
    logits = z · Cᵀ / τ   where C (n_mem × d) are learned memory "slots" (init = memory embeddings)
    p(memory | q) = softmax(logits)

Trained with cross-entropy on (paraphrased question -> memory id) pairs, L2-regularised towards the
initialisation, optimised with Adam. It is intentionally small: the research question is whether a
learned memory representation complements retrieval-based memory, not to reproduce a full paper.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


def _softmax(x: np.ndarray) -> np.ndarray:
    x = x - x.max(axis=1, keepdims=True)
    e = np.exp(x)
    return e / e.sum(axis=1, keepdims=True)


@dataclass
class ParametricMemory:
    dim: int
    memory_ids: list[str]
    temperature: float = 0.07
    W: np.ndarray = field(default=None, repr=False)
    C: np.ndarray = field(default=None, repr=False)
    history: list[float] = field(default_factory=list)

    @classmethod
    def init(cls, memory_vectors: np.ndarray, memory_ids: list[str], temperature: float = 0.07) -> ParametricMemory:
        m = cls(dim=memory_vectors.shape[1], memory_ids=list(memory_ids), temperature=temperature)
        m.W = np.eye(m.dim)
        m.C = memory_vectors.astype(np.float64).copy()
        return m

    def logits(self, Q: np.ndarray) -> np.ndarray:
        return (Q @ self.W) @ self.C.T / self.temperature

    def fit(self, Q: np.ndarray, y: np.ndarray, epochs: int = 300, lr: float = 0.05, l2: float = 5e-4,
            seed: int = 0) -> ParametricMemory:
        rng = np.random.default_rng(seed)
        W0, C0 = self.W.copy(), self.C.copy()
        params = {"W": self.W, "C": self.C}
        m = {k: np.zeros_like(v) for k, v in params.items()}
        v = {k: np.zeros_like(v_) for k, v_ in params.items()}
        b1, b2, eps = 0.9, 0.999, 1e-8
        n = len(y)
        Y = np.zeros((n, len(self.memory_ids)))
        Y[np.arange(n), y] = 1.0
        for t in range(1, epochs + 1):
            idx = rng.permutation(n)
            Qb, Yb = Q[idx], Y[idx]
            Z = Qb @ self.W
            P = _softmax(Z @ self.C.T / self.temperature)
            loss = -np.mean(np.sum(Yb * np.log(P + 1e-12), axis=1))
            G = (P - Yb) / (n * self.temperature)
            grads = {"C": G.T @ Z + l2 * (self.C - C0), "W": Qb.T @ (G @ self.C) + l2 * (self.W - W0)}
            for k in params:
                m[k] = b1 * m[k] + (1 - b1) * grads[k]
                v[k] = b2 * v[k] + (1 - b2) * grads[k] ** 2
                params[k] -= lr * (m[k] / (1 - b1 ** t)) / (np.sqrt(v[k] / (1 - b2 ** t)) + eps)
            self.history.append(float(loss))
        return self

    def predict_proba(self, Q: np.ndarray) -> np.ndarray:
        return _softmax(self.logits(np.atleast_2d(Q)))

    def top_k(self, q: np.ndarray, k: int = 5) -> list[tuple[str, float]]:
        p = self.predict_proba(q)[0]
        order = np.argsort(-p)[:k]
        return [(self.memory_ids[i], float(p[i])) for i in order]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, W=self.W, C=self.C, ids=np.array(self.memory_ids), temperature=self.temperature,
                            history=np.array(self.history))

    @classmethod
    def load(cls, path: Path) -> ParametricMemory:
        d = np.load(path, allow_pickle=False)
        m = cls(dim=d["W"].shape[0], memory_ids=[str(x) for x in d["ids"]], temperature=float(d["temperature"]))
        m.W, m.C, m.history = d["W"], d["C"], list(d["history"])
        return m
