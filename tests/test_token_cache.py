from __future__ import annotations

import fakeredis
import pytest

from mercure_publisher import token_cache as token_cache_module
from mercure_publisher.config import RedisConfig
from mercure_publisher.token_cache import RedisTokenCache


@pytest.fixture(autouse=True)
def patch_redis_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(token_cache_module.redis, "Redis", fakeredis.FakeRedis)
    monkeypatch.setattr(token_cache_module.redis_asyncio, "Redis", fakeredis.FakeAsyncRedis)


def test_get_returns_none_when_key_missing() -> None:
    cache = RedisTokenCache(RedisConfig())
    assert cache.get("missing") is None


def test_set_then_get_roundtrips_value() -> None:
    cache = RedisTokenCache(RedisConfig())
    cache.set("token-key", "abc.def.ghi", ttl_seconds=60)
    assert cache.get("token-key") == "abc.def.ghi"


def test_key_prefix_is_applied() -> None:
    cache = RedisTokenCache(RedisConfig(key_prefix="myprefix:"))
    cache.set("token-key", "abc.def.ghi", ttl_seconds=60)
    assert cache._sync_client().get("myprefix:token-key") == b"abc.def.ghi"


@pytest.mark.asyncio
async def test_aset_then_aget_roundtrips_value() -> None:
    cache = RedisTokenCache(RedisConfig())
    await cache.aset("token-key", "abc.def.ghi", ttl_seconds=60)
    assert await cache.aget("token-key") == "abc.def.ghi"


@pytest.mark.asyncio
async def test_aget_returns_none_when_key_missing() -> None:
    cache = RedisTokenCache(RedisConfig())
    assert await cache.aget("missing") is None
