from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlencode

import httpx

from mercure_publisher.config import MercureConfig
from mercure_publisher.exceptions import MercurePublishError
from mercure_publisher.jwt_provider import JwtProvider

_FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"


def _serialize_data(data: dict[str, Any] | str) -> str:
    # Update payloads are JSON almost universally, so a dict is serialized here
    # for you; pass a str directly when you need a non-JSON payload.
    return data if isinstance(data, str) else json.dumps(data)


def _validate_id(id: str) -> None:
    # Mercure 1.1.7+ answers 400 to such ids: they would not come back unchanged in Last-Event-ID.
    printable_ascii = all(" " <= char <= "~" for char in id)
    if not id or not printable_ascii or id != id.strip(" "):
        raise MercurePublishError(
            "Update id must be printable ASCII without leading or trailing spaces "
            "(percent-encode non-ASCII characters)"
        )


def _build_form_body(
    topic: str | list[str],
    data: dict[str, Any] | str,
    private: bool,
    id: str | None,
    type: str | None,
    retry: int | None,
) -> bytes:
    # httpx's `data=` kwarg only form-encodes a Mapping, which can't represent the
    # repeated `topic` field the Mercure protocol needs for multi-topic updates —
    # so the body is urlencoded by hand and sent as raw `content=`.
    topics = topic if isinstance(topic, list) else [topic]
    form: list[tuple[str, str]] = [("topic", t) for t in topics]
    form.append(("data", _serialize_data(data)))
    if private:
        form.append(("private", "on"))
    if id is not None:
        _validate_id(id)
        form.append(("id", id))
    if type is not None:
        form.append(("type", type))
    if retry is not None:
        form.append(("retry", str(retry)))
    return urlencode(form).encode("utf-8")


def _raise_for_status(response: httpx.Response) -> None:
    if response.status_code >= 400:
        raise MercurePublishError(
            f"Failed to publish update to Mercure hub (status={response.status_code})",
            status_code=response.status_code,
            response_body=response.text,
        )


class MercurePublisher:
    """Synchronous client to publish updates to a Mercure hub."""

    def __init__(self, config: MercureConfig, client: httpx.Client | None = None) -> None:
        self._config = config
        self._jwt_provider = JwtProvider(config)
        self._client = client or httpx.Client(timeout=config.request_timeout)

    def publish(
        self,
        topic: str | list[str],
        data: dict[str, Any] | str,
        *,
        private: bool = False,
        id: str | None = None,
        type: str | None = None,
        retry: int | None = None,
    ) -> str:
        token = self._jwt_provider.get_token()
        body = _build_form_body(topic, data, private, id, type, retry)
        response = self._client.post(
            self._config.hub_url,
            content=body,
            headers={"Authorization": f"Bearer {token}", "Content-Type": _FORM_CONTENT_TYPE},
        )
        _raise_for_status(response)
        return response.text

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> MercurePublisher:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()


class AsyncMercurePublisher:
    """Asynchronous client to publish updates to a Mercure hub."""

    def __init__(self, config: MercureConfig, client: httpx.AsyncClient | None = None) -> None:
        self._config = config
        self._jwt_provider = JwtProvider(config)
        self._client = client or httpx.AsyncClient(timeout=config.request_timeout)

    async def publish(
        self,
        topic: str | list[str],
        data: dict[str, Any] | str,
        *,
        private: bool = False,
        id: str | None = None,
        type: str | None = None,
        retry: int | None = None,
    ) -> str:
        token = await self._jwt_provider.aget_token()
        body = _build_form_body(topic, data, private, id, type, retry)
        response = await self._client.post(
            self._config.hub_url,
            content=body,
            headers={"Authorization": f"Bearer {token}", "Content-Type": _FORM_CONTENT_TYPE},
        )
        _raise_for_status(response)
        return response.text

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> AsyncMercurePublisher:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()
