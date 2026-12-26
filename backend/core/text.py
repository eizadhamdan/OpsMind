import hashlib
import json
import re
from typing import Any

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_.\-]*")


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def sha256(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def stable_hash(obj: Any) -> str:
    return sha256(json.dumps(obj, sort_keys=True, default=str))


def truncate(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"
