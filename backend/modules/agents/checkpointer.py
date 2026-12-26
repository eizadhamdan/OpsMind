"""Durable agent state: LangGraph checkpoints in PostgreSQL (survives crashes / restarts / approvals)."""
from __future__ import annotations

import logging
from functools import lru_cache

from core.config import settings

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_checkpointer():
    if settings.is_postgres:
        try:
            from langgraph.checkpoint.postgres import PostgresSaver
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool

            url = settings.database_url.replace("postgres://", "postgresql://", 1)
            pool = ConnectionPool(conninfo=url, max_size=8, open=True,
                                  kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
            saver = PostgresSaver(pool)
            saver.setup()
            return saver
        except Exception as exc:  # pragma: no cover
            log.warning("Postgres checkpointer unavailable (%s); falling back to in-memory (NOT durable)", exc)
    from langgraph.checkpoint.memory import MemorySaver

    return MemorySaver()
