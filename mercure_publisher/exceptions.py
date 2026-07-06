from __future__ import annotations


class MercurePublisherError(Exception):
    """Base exception for all errors raised by this library."""


class MercureConfigError(MercurePublisherError):
    """Raised when a `MercureConfig` (or `RedisConfig`) is invalid."""


class MercurePublishError(MercurePublisherError):
    """Raised when publishing an update to the Mercure hub fails."""

    def __init__(self, message: str, status_code: int | None = None, response_body: str | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body
