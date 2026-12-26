"""Model catalog (config/models.yaml) + effective model resolution (defaults < user prefs < overrides)."""
from __future__ import annotations

from typing import Any

from core.yaml_config import load_yaml


def catalog() -> dict[str, Any]:
    return load_yaml("models.yaml")


def models_of_kind(kind: str) -> list[dict[str, Any]]:
    return list(catalog().get(kind, []))


def model_info(model_id: str) -> dict[str, Any]:
    for kind in ("generative", "decision", "embedding"):
        for m in catalog().get(kind, []):
            if m["id"] == model_id:
                return {**m, "kind": kind}
    return {"id": model_id, "kind": "unknown", "input_per_m": 0.0, "output_per_m": 0.0, "supports": []}


def roles() -> dict[str, dict[str, Any]]:
    return dict(catalog().get("roles", {}))


def default_for_role(role: str) -> str:
    return roles()[role]["default"]


def fallback_chain(model_id: str) -> list[str]:
    chain = [model_id]
    for m in catalog().get("fallbacks", {}).get(model_id, []):
        if m not in chain:
            chain.append(m)
    return chain


def rpm_for(model_id: str, default_rpm: int) -> int:
    return int(catalog().get("rpm", {}).get(model_id, default_rpm))


def is_open_weight(model_id: str) -> bool:
    return bool(model_info(model_id).get("open_weight")) or model_id.startswith("gemma")


def cost_usd(model_id: str, input_tokens: int, output_tokens: int) -> float:
    info = model_info(model_id)
    return (input_tokens * float(info.get("input_per_m", 0)) + output_tokens * float(info.get("output_per_m", 0))) / 1e6


def effective_models(user=None, overrides: dict[str, str] | None = None) -> dict[str, str]:
    result = {role: spec["default"] for role, spec in roles().items()}
    if user is not None and getattr(user, "is_authenticated", False):
        from modules.gateway.models import ModelPreference

        for pref in ModelPreference.objects.filter(user=user):
            if pref.role in result:
                result[pref.role] = pref.model_id
    for role, model in (overrides or {}).items():
        if role in result and model:
            result[role] = model
    return result


def effective_models_for_default_user(overrides: dict[str, str] | None = None) -> dict[str, str]:
    from django.contrib.auth import get_user_model

    from core.config import settings

    user = get_user_model().objects.filter(username=settings.username).first()
    return effective_models(user, overrides)
