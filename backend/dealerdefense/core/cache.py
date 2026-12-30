"""Redis-backed cache and rate limiter with an in-process fallback for development."""

from __future__ import annotations

import json
import logging
import threading
import time
from functools import lru_cache
from typing import Any, Protocol

import redis

from .config import get_settings

log = logging.getLogger(__name__)


class Store(Protocol):
    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str, ttl: int) -> None: ...
    def incr(self, key: str, ttl: int) -> int: ...
    def ping(self) -> bool: ...


class MemoryStore:
    """Single-process store. Production configuration refuses to start without Redis."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> str | None:
        with self._lock:
            item = self._data.get(key)
            if item is None or item[0] < time.monotonic():
                self._data.pop(key, None)
                return None
            return item[1]

    def set(self, key: str, value: str, ttl: int) -> None:
        with self._lock:
            if len(self._data) > 10_000:
                now = time.monotonic()
                self._data = {k: v for k, v in self._data.items() if v[0] >= now}
            self._data[key] = (time.monotonic() + ttl, value)

    def incr(self, key: str, ttl: int) -> int:
        with self._lock:
            now = time.monotonic()
            expires, value = self._data.get(key, (0.0, "0"))
            if expires < now:
                expires, value = now + ttl, "0"
            count = int(value) + 1
            self._data[key] = (expires, str(count))
            return count

    def ping(self) -> bool:
        return True

    def clear(self) -> None:
        self._data.clear()


class RedisStore:
    def __init__(self, url: str) -> None:
        self._r = redis.Redis.from_url(url, decode_responses=True, socket_timeout=2)

    def get(self, key: str) -> str | None:
        return self._r.get(f"dd:{key}")  # type: ignore[return-value]

    def set(self, key: str, value: str, ttl: int) -> None:
        self._r.set(f"dd:{key}", value, ex=ttl)

    def incr(self, key: str, ttl: int) -> int:
        k = f"dd:{key}"
        with self._r.pipeline() as pipe:
            pipe.set(k, 0, ex=ttl, nx=True)
            pipe.incr(k)
            return int(pipe.execute()[1])

    def ping(self) -> bool:
        return bool(self._r.ping())


@lru_cache
def get_store() -> Store:
    url = get_settings().redis_url
    return RedisStore(url) if url else MemoryStore()


def cache_get(key: str) -> Any | None:
    try:
        raw = get_store().get(f"cache:{key}")
    except redis.RedisError:
        log.warning("cache read failed")
        return None
    return json.loads(raw) if raw is not None else None


def cache_set(key: str, value: Any, ttl: int) -> None:
    try:
        get_store().set(f"cache:{key}", json.dumps(value, default=str), ttl)
    except redis.RedisError:
        log.warning("cache write failed")
