"""Per-model rate limiting (sliding window) and circuit breakers.

Free-tier quotas are per project, so a single shared limiter is the right abstraction. When Redis is
configured the window is shared across processes (API server + Celery worker); otherwise in-process.
"""
from __future__ import annotations

import threading
import time
from collections import deque

from core.config import settings


class SlidingWindowLimiter:
    def __init__(self):
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = {}
        self._redis = None
        if settings.redis_url:
            try:
                import redis

                self._redis = redis.Redis.from_url(settings.redis_url)
                self._redis.ping()
            except Exception:
                self._redis = None

    def acquire(self, key: str, rpm: int, max_wait_s: float = 180.0) -> float:
        """Blocks until a slot is free. Returns seconds waited."""
        start = time.monotonic()
        while True:
            wait = self._try(key, rpm)
            if wait <= 0:
                return time.monotonic() - start
            if time.monotonic() - start + wait > max_wait_s:
                raise TimeoutError(f"Rate limit wait for {key} exceeded {max_wait_s}s")
            time.sleep(min(wait, 2.0))

    def _try(self, key: str, rpm: int) -> float:
        now = time.time()
        if self._redis is not None:
            try:
                zkey = f"opsmind:rl:{key}"
                pipe = self._redis.pipeline()
                pipe.zremrangebyscore(zkey, 0, now - 60)
                pipe.zcard(zkey)
                _, count = pipe.execute()
                if count < rpm:
                    self._redis.zadd(zkey, {f"{now}:{threading.get_ident()}": now})
                    self._redis.expire(zkey, 120)
                    return 0.0
                oldest = self._redis.zrange(zkey, 0, 0, withscores=True)
                return max(0.05, 60 - (now - oldest[0][1])) if oldest else 1.0
            except Exception:
                pass
        with self._lock:
            q = self._events.setdefault(key, deque())
            while q and q[0] <= now - 60:
                q.popleft()
            if len(q) < rpm:
                q.append(now)
                return 0.0
            return max(0.05, 60 - (now - q[0]))


class CircuitBreaker:
    """closed -> open after N consecutive failures -> half-open after cooldown -> closed on success."""

    def __init__(self, failure_threshold: int = 4, cooldown_s: float = 60.0):
        self.failure_threshold = failure_threshold
        self.cooldown_s = cooldown_s
        self._lock = threading.Lock()
        self._failures: dict[str, int] = {}
        self._opened_at: dict[str, float] = {}

    def allow(self, key: str) -> bool:
        with self._lock:
            opened = self._opened_at.get(key)
            if opened is None:
                return True
            if time.monotonic() - opened >= self.cooldown_s:
                return True  # half-open: let one through
            return False

    def success(self, key: str) -> None:
        with self._lock:
            self._failures[key] = 0
            self._opened_at.pop(key, None)

    def failure(self, key: str) -> None:
        with self._lock:
            self._failures[key] = self._failures.get(key, 0) + 1
            if self._failures[key] >= self.failure_threshold:
                self._opened_at[key] = time.monotonic()

    def state(self) -> dict[str, str]:
        with self._lock:
            out = {}
            for key in set(self._failures) | set(self._opened_at):
                opened = self._opened_at.get(key)
                if opened is None:
                    out[key] = "closed"
                elif time.monotonic() - opened >= self.cooldown_s:
                    out[key] = "half-open"
                else:
                    out[key] = "open"
            return out
