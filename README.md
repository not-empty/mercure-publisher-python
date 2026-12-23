# mercure-publisher

[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg?style=flat-square)](http://makeapullrequest.com)

**mercure-publisher** is a typed Python client to publish updates to a
[Mercure Hub](https://mercure.rocks/), with Redis-backed caching of the
generated publisher JWT so it isn't re-created on every publish call.

Features:

- 🔐 Builds the publisher access token Mercure 1.x expects (OAuth 2.0 JWT, `typ: at+jwt`, `authorization_details`) from a typed config
- ⚡ Optional Redis cache for the JWT (checked before minting a new token)
- 🔁 Sync and async clients, both backed by `httpx`
- 🧩 `data` accepts a `dict` and serializes it to JSON for you (or pass a `str` for a raw payload)
- 📦 Fully typed with dataclasses and type hints

---

## Installation

```bash
pip install mercure-publisher
```

Version 0.2 targets **Mercure hub 1.0 or later**. A 0.x hub rejects its tokens; stay on
0.1.x for those (or run the 1.x hub with `protocol_version_compatibility 8` while
you migrate).

Requires a reachable Redis instance (used to cache the publisher JWT); pass
`redis_config=None` to disable caching without removing the dependency.

---

## Usage

### Configure

```python
from mercure_publisher import MercureConfig, RedisConfig

config = MercureConfig(
    hub_url="https://hub.example.com/.well-known/mercure",
    publisher_jwt_key="!ChangeThisMercureHubJWTSecretKey!",
    # Exact topics, "*" for any topic, or a URL Pattern grant:
    # {"match": "https://example.com/books/:id", "match_type": "urlpattern"}
    publish_topics=["*"],
    issuer="https://example.com",  # must match the hub's MERCURE_TRUSTED_ISSUERS
    audience=None,  # the hub's resource identifier; defaults to hub_url
    client_id="mercure-publisher",  # sent as `sub` and `client_id`
    jwt_ttl_seconds=3600,
    redis_config=RedisConfig(
        host="localhost",
        port=6379,
        key_prefix="mercure_publisher:",
    ),
)
```

`redis_config=None` (the default) disables token caching — a new JWT is
generated on every publish.

The token carries `iss`, `aud`, `sub`, `client_id`, `iat`, `exp`, `jti` and one
`authorization_details` entry with `actions: ["publish"]` and your topics.
`jwt_additional_claims` is merged in but never overrides those claims. If the hub
derives its audience from each request (no `resource_identifier`), `audience` must
be the URL your publisher uses to reach it — `hub_url` by default.

An update `id` must be printable ASCII without leading or trailing spaces
(the hub answers 400 otherwise); `publish` raises `MercurePublishError` first.

### Publish (sync)

```python
from mercure_publisher import MercurePublisher

with MercurePublisher(config) as publisher:
    event_id = publisher.publish(
        topic="https://example.com/books/1",
        data={"status": "published"},
    )
```

### Publish (async)

```python
from mercure_publisher import AsyncMercurePublisher

async with AsyncMercurePublisher(config) as publisher:
    event_id = await publisher.publish(
        topic="https://example.com/books/1",
        data={"status": "published"},
    )
```

### Publishing to multiple topics / private updates

```python
publisher.publish(
    topic=["https://example.com/books/1", "https://example.com/authors/1"],
    data='{"status": "published"}',
    private=True,
    id="event-123",
    type="book.updated",
    retry=1000,
)
```

---

## License

MIT © [Not Empty](https://github.com/not-empty)

**Not Empty Foundation - Free codes, full minds**
