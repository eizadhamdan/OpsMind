from functools import lru_cache
from typing import Any

import yaml

from core.config import CONFIG_DIR


@lru_cache(maxsize=16)
def load_yaml(name: str) -> dict[str, Any]:
    with open(CONFIG_DIR / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}
