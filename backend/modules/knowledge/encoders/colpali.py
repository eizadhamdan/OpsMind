"""ColPali page encoder.

Modes (COLPALI_MODE):
  remote - calls the FastAPI server started by research/colpali/colab_colpali_server.ipynb on a Colab GPU
  local  - loads colpali-engine on this machine (needs a CUDA GPU; uv sync --extra colpali)
  off    - disabled
"""
from __future__ import annotations

import base64
from functools import lru_cache

import httpx

from core.config import settings

DIM = 128


def enabled() -> bool:
    return settings.colpali_mode in {"remote", "local"} and (settings.colpali_mode != "remote" or bool(settings.colpali_remote_url))


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.colpali_remote_token}"} if settings.colpali_remote_token else {}


@lru_cache(maxsize=1)
def _local():
    import torch
    from colpali_engine.models import ColPali, ColPaliProcessor

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = ColPali.from_pretrained("vidore/colpali-v1.3", torch_dtype=torch.bfloat16, device_map=device).eval()
    return model, ColPaliProcessor.from_pretrained("vidore/colpali-v1.3"), device


def embed_pages(pngs: list[bytes]) -> list[list[list[float]]]:
    if settings.colpali_mode == "remote":
        payload = {"images": [base64.b64encode(p).decode() for p in pngs]}
        r = httpx.post(f"{settings.colpali_remote_url}/embed/images", json=payload, headers=_headers(), timeout=300)
        r.raise_for_status()
        return r.json()["embeddings"]
    import io

    import torch
    from PIL import Image

    model, proc, device = _local()
    images = [Image.open(io.BytesIO(p)).convert("RGB") for p in pngs]
    with torch.no_grad():
        batch = proc.process_images(images).to(device)
        out = model(**batch)
    return [e.float().cpu().tolist() for e in out]


def embed_query(text: str) -> list[list[float]]:
    if settings.colpali_mode == "remote":
        r = httpx.post(f"{settings.colpali_remote_url}/embed/queries", json={"queries": [text]}, headers=_headers(), timeout=60)
        r.raise_for_status()
        return r.json()["embeddings"][0]
    import torch

    model, proc, device = _local()
    with torch.no_grad():
        batch = proc.process_queries([text]).to(device)
        out = model(**batch)
    return out[0].float().cpu().tolist()
