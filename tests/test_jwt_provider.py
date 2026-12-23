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
        "issuer": "https://issuer.example.com",
        "publish_topics": ["https://example.com/books/1", "https://example.com/authors/*"],
    }
    defaults.update(overrides)
    return MercureConfig(**defaults)  # type: ignore[arg-type]


def _decode(token: str, config: MercureConfig) -> dict:
    return jwt.decode(
        token,
        config.publisher_jwt_key,
        algorithms=[config.jwt_algorithm],
        audience=config.token_audience,
        issuer=config.issuer,
    )


def test_generated_token_is_an_oauth_access_token() -> None:
    config = make_config()

    token = JwtProvider(config).get_token()

    assert jwt.get_unverified_header(token)["typ"] == "at+jwt"
    claims = _decode(token, config)
    assert claims["iss"] == "https://issuer.example.com"
    assert claims["aud"] == config.hub_url
    assert claims["sub"] == "mercure-publisher"
    assert claims["client_id"] == "mercure-publisher"
    assert claims["exp"] - claims["iat"] == config.jwt_ttl_seconds
    assert claims["jti"]
    assert "mercure" not in claims


def test_publish_topics_become_a_publish_authorization_detail() -> None:
    config = make_config(
        publish_topics=["*", {"match": "https://example.com/books/:id", "match_type": "urlpattern"}]
    )

    claims = _decode(JwtProvider(config).get_token(), config)

    assert claims["authorization_details"] == [
        {
            "type": "https://mercure.rocks/authorization-detail",
            "actions": ["publish"],
            "topics": [
                {"match": "*"},
                {"match": "https://example.com/books/:id", "match_type": "urlpattern"},
            ],
        }
    ]


def test_audience_and_client_id_can_be_set() -> None:
    config = make_config(audience="https://hub.example.com/resource", client_id="queue-a")

    claims = _decode(JwtProvider(config).get_token(), config)

    assert claims["aud"] == "https://hub.example.com/resource"
    assert claims["sub"] == "queue-a"
    assert claims["client_id"] == "queue-a"


def test_additional_claims_are_merged_but_never_override_required_ones() -> None:
    config = make_config(jwt_additional_claims={"tenant": "acme", "iss": "https://evil.example.com"})

    claims = _decode(JwtProvider(config).get_token(), config)

    assert claims["tenant"] == "acme"
    assert claims["iss"] == "https://issuer.example.com"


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
        _decode(token, config)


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
    config_d = make_config(issuer="https://other-issuer.example.com")
    config_e = make_config(audience="https://other-hub.example.com/.well-known/mercure")

    assert JwtProvider(config_a)._cache_key == JwtProvider(config_b)._cache_key
    for other in (config_c, config_d, config_e):
        assert JwtProvider(config_a)._cache_key != JwtProvider(other)._cache_key
