from __future__ import annotations

from typing import Any, TypedDict


class MercureUpdate(TypedDict, total=False):
    """Shape of the fields accepted by the Mercure hub publish endpoint."""

    topic: str | list[str]
    data: dict[str, Any] | str
    private: bool
    id: str
    type: str
    retry: int
