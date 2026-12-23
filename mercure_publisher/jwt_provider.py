from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

from mercure_publisher.config import MercureConfig
from mercure_publisher.token_cache import RedisTokenCache, TokenCache

AUTHORIZATION_DETAIL_TYPE = "https://mercure.rocks/authorization-detail"

# Small safety margin so a cached token is never handed out a few seconds
# before it actually expires (avoids a "valid when cached, expired on arrival" race).
_CACHE_TTL_SAFETY_MARGIN_SECONDS = 5


class JwtProvider:
    """Generates the Mercure publisher JWT, reusing a cached one from Redis when available."""

    def __init__(self, config: MercureConfig, token_cache: TokenCache | None = None) -> None:
        self._config = config
        self._cache: TokenCache | None = token_cache
        if self._cache is None and config.redis_config is not None:
            self._cache = RedisTokenCache(config.redis_config)
        self._cache_key = self._build_cache_key()

    def _build_cache_key(self) -> str:
        fingerprint = {
            "hub_url": self._config.hub_url,
            "publisher_jwt_key": self._config.publisher_jwt_key,
            "publish_topics": self._config.publish_topics,
            "issuer": self._config.issuer,
            "audience": self._config.token_audience,
            "client_id": self._config.client_id,
            "jwt_algorithm": self._config.jwt_algorithm,
            "jwt_additional_claims": self._config.jwt_additional_claims,
        }
        digest = hashlib.sha256(
            json.dumps(fingerprint, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        return f"jwt:{digest}"

    def _topic_grants(self) -> list[dict[str, str]]:
        return [
            dict(topic) if isinstance(topic, dict) else {"match": topic}
            for topic in self._config.publish_topics
        ]

    def _build_claims(self) -> dict[str, Any]:
        # An OAuth 2.0 JWT access token (RFC 9068), as Mercure 1.x requires. Additional claims go
        # first so they can never override the ones the hub validates.
        now = datetime.now(timezone.utc)
        claims: dict[str, Any] = dict(self._config.jwt_additional_claims or {})
        claims.update(
            {
                "iss": self._config.issuer,
                "aud": self._config.token_audience,
                "sub": self._config.client_id,
                "client_id": self._config.client_id,
                "iat": now,
                "exp": now + timedelta(seconds=self._config.jwt_ttl_seconds),
                "jti": str(uuid.uuid4()),
                "authorization_details": [
                    {
                        "type": AUTHORIZATION_DETAIL_TYPE,
                        "actions": ["publish"],
                        "topics": self._topic_grants(),
                    }
                ],
            }
        )
        return claims

    def _encode(self) -> str:
        return jwt.encode(
            self._build_claims(),
            self._config.publisher_jwt_key,
            algorithm=self._config.jwt_algorithm,
            headers={"typ": "at+jwt"},
        )

    def _cache_ttl_seconds(self) -> int:
        return max(self._config.jwt_ttl_seconds - _CACHE_TTL_SAFETY_MARGIN_SECONDS, 1)

    def get_token(self) -> str:
        if self._cache is not None:
            cached = self._cache.get(self._cache_key)
            if cached is not None:
                return cached
        token = self._encode()
        if self._cache is not None:
            self._cache.set(self._cache_key, token, self._cache_ttl_seconds())
        return token

    async def aget_token(self) -> str:
        if self._cache is not None:
            cached = await self._cache.aget(self._cache_key)
            if cached is not None:
                return cached
        token = self._encode()
        if self._cache is not None:
            await self._cache.aset(self._cache_key, token, self._cache_ttl_seconds())
        return token
