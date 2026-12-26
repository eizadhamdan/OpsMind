"""Gemini vision helpers: OCR for scanned pages, descriptions for diagram/table pages."""
from __future__ import annotations

from modules.gateway.gateway import get_gateway
from modules.gateway.prompts import get_prompt


def ocr_page(png: bytes, model: str | None = None) -> str:
    p = get_prompt("ocr_page")
    res = get_gateway().generate(role="vision", model=model, prompt=[p.render(), {"image": png, "mime": "image/png"}],
                                 prompt_ref=p, purpose="ingest.ocr", temperature=0.0)
    return res.text.strip()


def describe_page(png: bytes, model: str | None = None) -> str:
    p = get_prompt("describe_page")
    res = get_gateway().generate(role="vision", model=model, prompt=[p.render(), {"image": png, "mime": "image/png"}],
                                 prompt_ref=p, purpose="ingest.caption", temperature=0.1)
    return res.text.strip()
