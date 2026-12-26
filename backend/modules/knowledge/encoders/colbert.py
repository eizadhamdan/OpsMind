"""ColBERT late-interaction encoder (runs locally on CPU via fastembed/ONNX). Optional: uv sync --extra colbert."""
from __future__ import annotations

from functools import lru_cache

MODEL_NAME = "colbert-ir/colbertv2.0"
DIM = 128


@lru_cache(maxsize=1)
def _model():
    from fastembed import LateInteractionTextEmbedding

    return LateInteractionTextEmbedding(MODEL_NAME)


def embed_documents(texts: list[str]) -> list[list[list[float]]]:
    return [m.tolist() for m in _model().embed(texts)]


def embed_query(text: str) -> list[list[float]]:
    return next(iter(_model().query_embed(text))).tolist()
