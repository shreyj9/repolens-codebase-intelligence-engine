import json
from typing import Any

from app.core.config import get_settings

try:
    from redis import Redis
    from redis.exceptions import RedisError
except ImportError:  # Allows SQLite-only development before optional services are installed.
    Redis = None  # type: ignore[assignment]

    class RedisError(Exception):
        pass


class Cache:
    def __init__(self) -> None:
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if Redis is None:
            raise RedisError("Redis client is not installed")
        if self._client is None:
            self._client = Redis.from_url(get_settings().redis_url, decode_responses=True)
        return self._client

    def get_json(self, key: str) -> Any | None:
        try:
            value = self._get_client().get(key)
            return json.loads(value) if value else None
        except (RedisError, ValueError, OSError):
            return None

    def set_json(self, key: str, value: Any, ttl: int | None = None) -> None:
        try:
            self._get_client().setex(
                key,
                ttl or get_settings().cache_ttl_seconds,
                json.dumps(value, default=str),
            )
        except (RedisError, OSError):
            return

    def delete_pattern(self, pattern: str) -> None:
        try:
            client = self._get_client()
            keys = list(client.scan_iter(match=pattern))
            if keys:
                client.delete(*keys)
        except (RedisError, OSError):
            return

    def ping(self) -> bool:
        try:
            return bool(self._get_client().ping())
        except (RedisError, OSError):
            return False


cache = Cache()
