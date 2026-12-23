from __future__ import annotations

from urllib.parse import parse_qsl

import httpx
import pytest
import respx

from mercure_publisher.config import MercureConfig
from mercure_publisher.exceptions import MercurePublishError
from mercure_publisher.publisher import AsyncMercurePublisher, MercurePublisher

HUB_URL = "https://hub.example.com/.well-known/mercure"


def make_config(**overrides: object) -> MercureConfig:
    defaults: dict[str, object] = {
        "hub_url": HUB_URL,
        "publisher_jwt_key": "!secret!",
        "issuer": "https://issuer.example.com",
        "publish_topics": ["*"],
    }
    defaults.update(overrides)
    return MercureConfig(**defaults)  # type: ignore[arg-type]


def _form(request: httpx.Request) -> list[tuple[str, str]]:
    return parse_qsl(request.content.decode("utf-8"))


@respx.mock
def test_publish_serializes_dict_data_to_json() -> None:
    config = make_config()
    route = respx.post(HUB_URL).mock(return_value=httpx.Response(200, text="urn:uuid:abc123"))

    with MercurePublisher(config) as publisher:
        event_id = publisher.publish("https://example.com/books/1", data={"foo": "bar"})

    assert event_id == "urn:uuid:abc123"
    request = route.calls.last.request
    assert request.headers["authorization"].startswith("Bearer ")
    form = _form(request)
    assert ("topic", "https://example.com/books/1") in form
    assert ("data", '{"foo": "bar"}') in form
    assert "private" not in dict(form)


@respx.mock
def test_publish_accepts_pre_serialized_str_data_as_is() -> None:
    config = make_config()
    route = respx.post(HUB_URL).mock(return_value=httpx.Response(200, text="urn:uuid:abc123"))

    with MercurePublisher(config) as publisher:
        publisher.publish("https://example.com/books/1", data="plain text payload")

    form = _form(route.calls.last.request)
    assert ("data", "plain text payload") in form


@respx.mock
def test_publish_with_multiple_topics_and_private_flag() -> None:
    config = make_config()
    route = respx.post(HUB_URL).mock(return_value=httpx.Response(200, text="urn:uuid:abc123"))

    with MercurePublisher(config) as publisher:
        publisher.publish(
            ["https://example.com/books/1", "https://example.com/authors/1"],
            data="payload",
            private=True,
            id="event-1",
            type="update",
            retry=1000,
        )

    form = _form(route.calls.last.request)
    topics = [value for key, value in form if key == "topic"]
    assert topics == ["https://example.com/books/1", "https://example.com/authors/1"]
    assert ("private", "on") in form
    assert ("id", "event-1") in form
    assert ("type", "update") in form
    assert ("retry", "1000") in form


@respx.mock
def test_publish_raises_on_error_response() -> None:
    config = make_config()
    respx.post(HUB_URL).mock(return_value=httpx.Response(401, text="invalid token"))

    with MercurePublisher(config) as publisher:
        with pytest.raises(MercurePublishError) as exc_info:
            publisher.publish("https://example.com/books/1", data="payload")

    assert exc_info.value.status_code == 401
    assert exc_info.value.response_body == "invalid token"


@respx.mock
@pytest.mark.asyncio
async def test_async_publish_sends_expected_form_and_returns_event_id() -> None:
    config = make_config()
    route = respx.post(HUB_URL).mock(return_value=httpx.Response(200, text="urn:uuid:xyz789"))

    async with AsyncMercurePublisher(config) as publisher:
        event_id = await publisher.publish("https://example.com/books/1", data="payload")

    assert event_id == "urn:uuid:xyz789"
    request = route.calls.last.request
    assert request.headers["authorization"].startswith("Bearer ")


@respx.mock
@pytest.mark.asyncio
async def test_async_publish_raises_on_error_response() -> None:
    config = make_config()
    respx.post(HUB_URL).mock(return_value=httpx.Response(500, text="hub error"))

    async with AsyncMercurePublisher(config) as publisher:
        with pytest.raises(MercurePublishError) as exc_info:
            await publisher.publish("https://example.com/books/1", data="payload")

    assert exc_info.value.status_code == 500


@pytest.mark.parametrize("bad_id", ["", " leading", "trailing ", "caf\u00e9", "tab\tid"])
def test_publish_rejects_ids_the_hub_would_refuse(bad_id: str) -> None:
    with MercurePublisher(make_config()) as publisher:
        with pytest.raises(MercurePublishError):
            publisher.publish("https://example.com/books/1", data={}, id=bad_id)
