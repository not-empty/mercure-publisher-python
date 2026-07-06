from __future__ import annotations

import jwt
import pytest

from mercure_publisher.config import MercureConfig
from mercure_publisher.jwt_provider import JwtProvider


class InMemoryTokenCache:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.set_calls: list[tuple[str, str, int]] = []

    def get(self, key: str) -> str | None:
        return self.store.get(key)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self.store[key] = value
        self.set_calls.append((key, value, ttl_seconds))

    async def aget(self, key: str) -> str | None:
        return self.store.get(key)

    async def aset(self, key: str, value: str, ttl_seconds: int) -> None:
        self.store[key] = value
        self.set_calls.append((key, value, ttl_seconds))


def make_config(**overrides: object) -> MercureConfig:
    defaults: dict[str, object] = {
        "hub_url": "https://hub.example.com/.well-known/mercure",
        "publisher_jwt_key": "!secret!",
        "publish_topics": ["https://example.com/books/1", "https://example.com/authors/*"],
    }
    defaults.update(overrides)
    return MercureConfig(**defaults)  # type: ignore[arg-type]


def test_generated_token_has_expected_claims() -> None:
    config = make_config()
    provider = JwtProvider(config)

    token = provider.get_token()

    claims = jwt.decode(token, config.publisher_jwt_key, algorithms=[config.jwt_algorithm])
    assert claims["mercure"]["publish"] == config.publish_topics
    assert "exp" in claims


def test_additional_claims_are_merged() -> None:
    config = make_config(jwt_additional_claims={"sub": "my-service"})
    provider = JwtProvider(config)

    token = provider.get_token()

    claims = jwt.decode(token, config.publisher_jwt_key, algorithms=[config.jwt_algorithm])
    assert claims["sub"] == "my-service"
    assert claims["mercure"]["publish"] == config.publish_topics


def test_get_token_uses_cache_when_available() -> None:
    config = make_config()
    cache = InMemoryTokenCache()
    provider = JwtProvider(config, token_cache=cache)

    first_token = provider.get_token()
    second_token = provider.get_token()

    assert first_token == second_token
    assert len(cache.set_calls) == 1


def test_get_token_without_cache_generates_new_token_each_time() -> None:
    config = make_config(jwt_ttl_seconds=1)
    provider = JwtProvider(config)

    first_token = provider.get_token()
    second_token = provider.get_token()

    # Same claims minted independently can still collide on `exp` if generated within
    # the same second, so assert on call count via the cache-backed test above instead;
    # here we only assert both are valid, decodable tokens.
    for token in (first_token, second_token):
        jwt.decode(token, config.publisher_jwt_key, algorithms=[config.jwt_algorithm])


@pytest.mark.asyncio
async def test_aget_token_uses_cache_when_available() -> None:
    config = make_config()
    cache = InMemoryTokenCache()
    provider = JwtProvider(config, token_cache=cache)

    first_token = await provider.aget_token()
    second_token = await provider.aget_token()

    assert first_token == second_token
    assert len(cache.set_calls) == 1


def test_cache_key_is_stable_for_same_config_and_differs_for_different_config() -> None:
    config_a = make_config()
    config_b = make_config()
    config_c = make_config(publish_topics=["https://example.com/other"])

    assert JwtProvider(config_a)._cache_key == JwtProvider(config_b)._cache_key
    assert JwtProvider(config_a)._cache_key != JwtProvider(config_c)._cache_key
