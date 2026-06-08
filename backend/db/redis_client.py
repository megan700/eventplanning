"""
db/redis_client.py

Shared Redis client.  Falls back gracefully to an in-memory dict when
REDIS_URL is not set (local development without Redis).

Usage:
    from db.redis_client import get_redis
    r = get_redis()
    r.set("key", "value", ex=3600)
    r.get("key")

The fallback store is NOT thread-safe for atomic operations, but is fine
for a single-process dev server.
"""

import json
import os
import time
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ── Real Redis client (production) ───────────────────────────────────────────

_redis_client = None


def get_redis():
    """Return a Redis client, or a lightweight in-memory shim if no REDIS_URL."""
    global _redis_client
    if _redis_client is not None:
        return _redis_client

    redis_url = os.environ.get("REDIS_URL")
    if redis_url:
        try:
            import redis
            _redis_client = redis.from_url(redis_url, decode_responses=True)
            _redis_client.ping()
            logger.info("Connected to Redis at %s", redis_url.split("@")[-1])
        except Exception as exc:
            logger.warning("Redis connection failed (%s) — using in-memory fallback", exc)
            _redis_client = _InMemoryStore()
    else:
        logger.info("REDIS_URL not set — using in-memory store (dev mode)")
        _redis_client = _InMemoryStore()

    return _redis_client


# ── In-memory fallback (development) ─────────────────────────────────────────

class _InMemoryStore:
    """Minimal Redis-compatible shim for local development."""

    def __init__(self):
        self._data: dict[str, tuple[str, Optional[float]]] = {}

    def _expired(self, key: str) -> bool:
        if key not in self._data:
            return True
        _, exp = self._data[key]
        return exp is not None and time.time() > exp

    def get(self, key: str) -> Optional[str]:
        if self._expired(key):
            self._data.pop(key, None)
            return None
        return self._data[key][0]

    def set(self, key: str, value: str, ex: Optional[int] = None) -> bool:
        exp = time.time() + ex if ex else None
        self._data[key] = (value, exp)
        return True

    def delete(self, *keys: str) -> int:
        count = 0
        for key in keys:
            if key in self._data:
                del self._data[key]
                count += 1
        return count

    def incr(self, key: str) -> int:
        val = int(self.get(key) or 0) + 1
        _, exp = self._data.get(key, (None, None))
        self._data[key] = (str(val), exp)
        return val

    def incrby(self, key: str, amount: int) -> int:
        val = int(self.get(key) or 0) + amount
        _, exp = self._data.get(key, (None, None))
        self._data[key] = (str(val), exp)
        return val

    def decrby(self, key: str, amount: int) -> int:
        return self.incrby(key, -amount)

    def exists(self, *keys: str) -> int:
        return sum(1 for k in keys if not self._expired(k))

    def ping(self) -> bool:
        return True
