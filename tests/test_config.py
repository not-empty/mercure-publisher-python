from __future__ import annotations

import pytest

from mercure_publisher.config import MercureConfig, RedisConfig
from mercure_publisher.exceptions import MercureConfigError


def make_config(**overrides: object) -> MercureConfig:
    defaults: dict[str, object] = {
        "hub_url": "https://hub.example.com/.well-known/mercure",
        "publisher_jwt_key": "!secret!",
        "publish_topics": ["*"],
    }
    defaults.update(overrides)
    return MercureConfig(**defaults)  # type: ignore[arg-type]


def test_valid_config_has_expected_defaults() -> None:
    config = make_config()
    assert config.jwt_algorithm == "HS256"
    assert config.jwt_ttl_seconds == 3600
    assert config.redis_config is None
    assert config.request_timeout == 10.0


@pytest.mark.parametrize(
    "overrides",
    [
        {"hub_url": ""},
        {"publisher_jwt_key": ""},
        {"publish_topics": []},
        {"jwt_ttl_seconds": 0},
        {"jwt_ttl_seconds": -1},
        {"request_timeout": 0},
    ],
)
def test_invalid_config_raises(overrides: dict[str, object]) -> None:
    with pytest.raises(MercureConfigError):
        make_config(**overrides)


def test_redis_config_defaults() -> None:
    redis_config = RedisConfig()
    assert redis_config.host == "localhost"
    assert redis_config.port == 6379
    assert redis_config.key_prefix == "mercure_publisher:"


def test_redis_config_with_url_skips_host_validation() -> None:
    redis_config = RedisConfig(redis_url="redis://user:pass@example.com:6380/1")
    assert redis_config.redis_url is not None


@pytest.mark.parametrize("overrides", [{"host": ""}, {"port": 0}, {"port": -1}])
def test_redis_config_invalid_raises(overrides: dict[str, object]) -> None:
    with pytest.raises(MercureConfigError):
        RedisConfig(**overrides)  # type: ignore[arg-type]
