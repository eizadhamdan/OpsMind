"""Typed, environment-driven configuration. Single place where env vars are read."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
CONFIG_DIR = REPO_ROOT / "config"
DATA_DIR = REPO_ROOT / "data"
EVAL_DIR = REPO_ROOT / "evaluation"

load_dotenv(REPO_ROOT / ".env")


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default))
    return p if p.is_absolute() else (REPO_ROOT / p).resolve()


@dataclass(frozen=True)
class Settings:
    username: str = field(default_factory=lambda: os.getenv("OPSMIND_USERNAME", "admin"))
    password: str = field(default_factory=lambda: os.getenv("OPSMIND_PASSWORD", "admin"))
    secret_key: str = field(default_factory=lambda: os.getenv("DJANGO_SECRET_KEY", "dev-insecure-key-change-me"))
    debug: bool = field(default_factory=lambda: _bool("DJANGO_DEBUG", True))
    allowed_hosts: list[str] = field(default_factory=lambda: _list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1"))
    cors_origins: list[str] = field(
        default_factory=lambda: _list("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    )
    default_tenant: str = field(default_factory=lambda: os.getenv("DEFAULT_TENANT", "default"))

    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    mock_llm: bool = field(default_factory=lambda: _bool("OPSMIND_MOCK_LLM", False))
    gemini_default_rpm: int = field(default_factory=lambda: _int("GEMINI_DEFAULT_RPM", 10))
    gemini_max_concurrency: int = field(default_factory=lambda: _int("GEMINI_MAX_CONCURRENCY", 4))
    gemini_timeout_seconds: int = field(default_factory=lambda: _int("GEMINI_TIMEOUT_SECONDS", 90))

    database_url: str = field(
        default_factory=lambda: os.getenv("DATABASE_URL", "postgres://opsmind:opsmind@localhost:5432/opsmind")
    )

    qdrant_url: str = field(default_factory=lambda: os.getenv("QDRANT_URL", ""))
    qdrant_path: Path = field(default_factory=lambda: _path("QDRANT_PATH", "./data/qdrant"))
    embedding_dim: int = field(default_factory=lambda: _int("EMBEDDING_DIM", 768))

    neo4j_enabled: bool = field(default_factory=lambda: _bool("NEO4J_ENABLED", True))
    neo4j_uri: str = field(default_factory=lambda: os.getenv("NEO4J_URI", "bolt://localhost:7687"))
    neo4j_user: str = field(default_factory=lambda: os.getenv("NEO4J_USER", "neo4j"))
    neo4j_password: str = field(default_factory=lambda: os.getenv("NEO4J_PASSWORD", "opsmind-neo4j"))

    use_celery: bool = field(default_factory=lambda: _bool("USE_CELERY", True))
    redis_url: str = field(default_factory=lambda: os.getenv("REDIS_URL", ""))

    storage_backend: str = field(default_factory=lambda: os.getenv("STORAGE_BACKEND", "filesystem"))
    fs_storage_root: Path = field(default_factory=lambda: _path("FILESYSTEM_STORAGE_ROOT", "./data/objects"))
    minio_endpoint: str = field(default_factory=lambda: os.getenv("MINIO_ENDPOINT", "localhost:9000"))
    minio_access_key: str = field(default_factory=lambda: os.getenv("MINIO_ACCESS_KEY", "minioadmin"))
    minio_secret_key: str = field(default_factory=lambda: os.getenv("MINIO_SECRET_KEY", "minioadmin"))
    minio_bucket: str = field(default_factory=lambda: os.getenv("MINIO_BUCKET", "opsmind"))
    minio_secure: bool = field(default_factory=lambda: _bool("MINIO_SECURE", False))

    vision_captions_enabled: bool = field(default_factory=lambda: _bool("VISION_CAPTIONS_ENABLED", True))
    visual_embeddings_enabled: bool = field(default_factory=lambda: _bool("VISUAL_EMBEDDINGS_ENABLED", True))
    colbert_enabled: bool = field(default_factory=lambda: _bool("COLBERT_ENABLED", False))
    colpali_mode: str = field(default_factory=lambda: os.getenv("COLPALI_MODE", "off").lower())
    colpali_remote_url: str = field(default_factory=lambda: os.getenv("COLPALI_REMOTE_URL", "").rstrip("/"))
    colpali_remote_token: str = field(default_factory=lambda: os.getenv("COLPALI_REMOTE_TOKEN", ""))

    phoenix_enabled: bool = field(default_factory=lambda: _bool("PHOENIX_ENABLED", False))
    phoenix_endpoint: str = field(
        default_factory=lambda: os.getenv("PHOENIX_COLLECTOR_ENDPOINT", "http://localhost:6006/v1/traces")
    )
    phoenix_project: str = field(default_factory=lambda: os.getenv("PHOENIX_PROJECT", "opsmind"))

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgres://", "postgresql://"))

    @property
    def llm_offline(self) -> bool:
        return self.mock_llm or not self.gemini_api_key


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
