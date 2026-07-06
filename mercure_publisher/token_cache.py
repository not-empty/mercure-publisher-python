from __future__ import annotations

from typing import Protocol, cast

import redis
import redis.asyncio as redis_asyncio

from mercure_publisher.config import RedisConfig


class TokenCache(Protocol):
    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str, ttl_seconds: int) -> None: ...

    async def aget(self, key: str) -> str | None: ...

    async def aset(self, key: str, value: str, ttl_seconds: int) -> None: ...


def _decode(value: bytes | str | None) -> str | None:
    if value is None:
        return None
    return value.decode("utf-8") if isinstance(value, bytes) else value


class RedisTokenCache:
    """Stores generated JWTs in Redis, keyed by a hash of the config that produced them."""

    def __init__(self, redis_config: RedisConfig) -> None:
        self._config = redis_config
        self._client: redis.Redis | None = None
        self._async_client: redis_asyncio.Redis | None = None

    def _prefixed(self, key: str) -> str:
        return f"{self._config.key_prefix}{key}"

    def _sync_client(self) -> redis.Redis:
        if self._client is None:
            if self._config.redis_url:
                self._client = redis.Redis.from_url(self._config.redis_url)
            else:
                self._client = redis.Redis(
                    host=self._config.host,
                    port=self._config.port,
                    db=self._config.db,
                    password=self._config.password,
                    ssl=self._config.ssl,
                )
        return self._client

    def _get_async_client(self) -> redis_asyncio.Redis:
        if self._async_client is None:
            if self._config.redis_url:
                self._async_client = redis_asyncio.Redis.from_url(self._config.redis_url)
            else:
                self._async_client = redis_asyncio.Redis(
                    host=self._config.host,
                    port=self._config.port,
                    db=self._config.db,
                    password=self._config.password,
                    ssl=self._config.ssl,
                )
        return self._async_client

    def get(self, key: str) -> str | None:
        # redis-py's stubs type `.get()` as `ResponseT`, a union wide enough to
        # cover pipeline mode; outside a pipeline it's always `bytes | None`.
        value = cast("bytes | None", self._sync_client().get(self._prefixed(key)))
        return _decode(value)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self._sync_client().set(self._prefixed(key), value, ex=ttl_seconds)

    async def aget(self, key: str) -> str | None:
        value = cast("bytes | None", await self._get_async_client().get(self._prefixed(key)))
        return _decode(value)

    async def aset(self, key: str, value: str, ttl_seconds: int) -> None:
        await self._get_async_client().set(self._prefixed(key), value, ex=ttl_seconds)
