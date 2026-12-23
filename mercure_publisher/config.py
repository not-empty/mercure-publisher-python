from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from mercure_publisher.exceptions import MercureConfigError


@dataclass(frozen=True)
class RedisConfig:
    """Connection settings for the Redis instance used to cache publisher JWTs."""

    host: str = "localhost"
    port: int = 6379
    db: int = 0
    password: str | None = None
    ssl: bool = False
    key_prefix: str = "mercure_publisher:"
    redis_url: str | None = None

    def __post_init__(self) -> None:
        if not self.redis_url:
            if not self.host:
                raise MercureConfigError("RedisConfig.host must not be empty")
            if self.port <= 0:
                raise MercureConfigError("RedisConfig.port must be a positive integer")


@dataclass(frozen=True)
class MercureConfig:
    """Typed configuration for the Mercure publisher and its JWT generation/caching."""

    hub_url: str
    publisher_jwt_key: str
    # Exact topics ("*" grants every topic) or `{"match": ..., "match_type": "urlpattern"}`.
    publish_topics: list[str | dict[str, str]]
    # The `iss` claim: must match one of the hub's trusted issuers (MERCURE_TRUSTED_ISSUERS).
    issuer: str
    # The `aud` claim: the hub's resource identifier. Defaults to `hub_url`.
    audience: str | None = None
    client_id: str = "mercure-publisher"
    jwt_algorithm: str = "HS256"
    jwt_ttl_seconds: int = 3600
    jwt_additional_claims: dict[str, Any] | None = None
    redis_config: RedisConfig | None = None
    request_timeout: float = 10.0

    def __post_init__(self) -> None:
        if not self.hub_url:
            raise MercureConfigError("MercureConfig.hub_url must not be empty")
        if not self.publisher_jwt_key:
            raise MercureConfigError("MercureConfig.publisher_jwt_key must not be empty")
        if not self.publish_topics:
            raise MercureConfigError("MercureConfig.publish_topics must not be empty")
        for topic in self.publish_topics:
            if isinstance(topic, dict) and not topic.get("match"):
                raise MercureConfigError("MercureConfig.publish_topics entries need a non-empty 'match'")
            if isinstance(topic, str) and not topic:
                raise MercureConfigError("MercureConfig.publish_topics entries must not be empty")
        if not self.issuer:
            raise MercureConfigError("MercureConfig.issuer must not be empty")
        if not self.client_id:
            raise MercureConfigError("MercureConfig.client_id must not be empty")
        if self.jwt_ttl_seconds <= 0:
            raise MercureConfigError("MercureConfig.jwt_ttl_seconds must be a positive integer")
        if self.request_timeout <= 0:
            raise MercureConfigError("MercureConfig.request_timeout must be a positive number")

    @property
    def token_audience(self) -> str:
        return self.audience or self.hub_url
