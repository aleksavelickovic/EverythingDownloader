from __future__ import annotations


class ExtractionError(Exception):
    """Base class for all failures raised by the extraction engine.

    The ``kind`` is a stable machine-readable tag used by the service layer
    to map errors onto HTTP responses without introspecting the class.
    """

    kind: str = "UNKNOWN"
    http_status: int = 500

    def __init__(self, message: str, *, cause: Exception | None = None):
        super().__init__(message)
        self.message = message
        self.__cause__ = cause


class NotSupportedError(ExtractionError):
    kind = "NOT_SUPPORTED"
    http_status = 400


class NetworkError(ExtractionError):
    kind = "NETWORK"
    http_status = 502


class BlockedError(ExtractionError):
    """Upstream refused the request (403/429, captcha, bot wall)."""

    kind = "BLOCKED"
    http_status = 503


class AuthRequiredError(ExtractionError):
    """Content is gated behind a login the engine does not have."""

    kind = "AUTH_REQUIRED"
    http_status = 401


class NotFoundError(ExtractionError):
    kind = "NOT_FOUND"
    http_status = 404


class ParseError(ExtractionError):
    """Response was fetched but did not contain the expected shape.

    This is the signal that a platform changed something and the strategy
    needs updating. The orchestrator uses this to decide to try the next
    strategy rather than giving up.
    """

    kind = "PARSE_CHANGED"
    http_status = 502
