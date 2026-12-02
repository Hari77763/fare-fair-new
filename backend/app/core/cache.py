"""Search cache. Uses Redis when REDIS_URL is set, otherwise a small in-process TTL cache.
Each supplier adapter supplies its own TTL, because contracts differ."""
import json
import time
from typing import Any

from app.core.config import get_settings

settings = get_settings()
_mem: dict[str, tuple[float, str]] = {}
_redis = None

if settings.redis_url:
    try:
        import redis

        _redis = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=1)
        _redis.ping()
    except Exception:  # fall back silently; the cache is an optimisation only
        _redis = None


def cache_get(key: str) -> Any | None:
    if _redis:
        try:
            raw = _redis.get(key)
            return json.loads(raw) if raw else None
        except Exception:
            return None
    item = _mem.get(key)
    if not item or item[0] < time.time():
        _mem.pop(key, None)
        return None
    return json.loads(item[1])


def cache_set(key: str, value: Any, ttl: int) -> None:
    if ttl <= 0:
        return
    raw = json.dumps(value, default=str)
    if _redis:
        try:
            _redis.setex(key, ttl, raw)
        except Exception:
            pass
        return
    _mem[key] = (time.time() + ttl, raw)
    if len(_mem) > 2000:  # crude bound
        for k in sorted(_mem, key=lambda k: _mem[k][0])[:500]:
            _mem.pop(k, None)


def cache_delete_prefix(prefix: str) -> None:
    for k in [k for k in _mem if k.startswith(prefix)]:
        _mem.pop(k, None)
