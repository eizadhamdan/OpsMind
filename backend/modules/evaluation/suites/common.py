from __future__ import annotations

import json
import random
from collections.abc import Callable

from core.config import EVAL_DIR

Progress = Callable[[float, str], None]


def chart(type_: str, title: str, data: list[dict], x: str, series: list[str], **extra) -> dict:
    return {"type": type_, "title": title, "data": data, "x": x, "series": series, **extra}


def table(title: str, rows: list[dict]) -> dict:
    cols = list(rows[0].keys()) if rows else []
    return {"title": title, "columns": cols, "rows": rows}


def load_jsonl(name: str) -> list[dict]:
    path = EVAL_DIR / "datasets" / name
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def stratified_sample(items: list[dict], key: str, limit: int, seed: int = 13) -> list[dict]:
    rng = random.Random(seed)
    groups: dict[str, list[dict]] = {}
    for it in items:
        groups.setdefault(str(it.get(key)), []).append(it)
    for g in groups.values():
        rng.shuffle(g)
    out, i = [], 0
    while len(out) < limit and any(i < len(g) for g in groups.values()):
        for g in groups.values():
            if i < len(g) and len(out) < limit:
                out.append(g[i])
        i += 1
    return out
