"""Versioned prompt registry. Prompts live in prompts/<name>.v<N>.md; the highest version wins.

Every model call records prompt name + version so experiments are reproducible.
"""
from __future__ import annotations

import re
import string
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from core.text import sha256

PROMPT_DIR = Path(__file__).parent / "prompts"
_NAME_RE = re.compile(r"^(?P<name>[a-z0-9_]+)\.v(?P<ver>\d+)\.md$")


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    template: str
    sha: str

    def render(self, **kwargs) -> str:
        return string.Template(self.template).safe_substitute(**{k: str(v) for k, v in kwargs.items()})


@lru_cache(maxsize=1)
def _index() -> dict[str, Prompt]:
    found: dict[str, Prompt] = {}
    for path in PROMPT_DIR.glob("*.md"):
        m = _NAME_RE.match(path.name)
        if not m:
            continue
        text = path.read_text(encoding="utf-8")
        p = Prompt(m["name"], f"v{m['ver']}", text, sha256(text))
        cur = found.get(p.name)
        if cur is None or int(p.version[1:]) > int(cur.version[1:]):
            found[p.name] = p
    return found


_registered: set[str] = set()


def get_prompt(name: str) -> Prompt:
    p = _index()[name]
    key = f"{p.name}:{p.version}"
    if key not in _registered:
        try:
            from modules.gateway.models import PromptVersion

            PromptVersion.objects.get_or_create(name=p.name, version=p.version,
                                                defaults={"sha256": p.sha, "content": p.template})
            _registered.add(key)
        except Exception:
            pass
    return p


def all_prompts() -> list[Prompt]:
    return sorted(_index().values(), key=lambda p: p.name)
