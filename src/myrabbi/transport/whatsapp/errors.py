"""Errors for the WhatsApp adapter. All derive from ``FailClosedError``: any of them means
"do not send / do not process". Messages are fixed reason codes and never carry user text,
phone numbers or secrets."""

from __future__ import annotations

from myrabbi.errors import FailClosedError


class WebhookRejectedError(FailClosedError):
    """An inbound webhook request was rejected (bad signature, malformed, too large, ...)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class HttpClientNotConfiguredError(FailClosedError):
    """The default :class:`NullHttpClient` was asked to perform a request."""


class HttpTimeoutError(Exception):
    """Raised by an ``HttpClient`` when a request timed out (outcome unknown)."""


class HttpTransportError(Exception):
    """Raised by an ``HttpClient`` for connection-level failure (outcome unknown)."""


class UnsplittableMessageError(FailClosedError):
    """A sealed text cannot be split on safe boundaries within the limits; nothing is sent."""


class CostRefusedError(FailClosedError):
    """The CostGuard refused a send (billable category, free tier exhausted, kill switch)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class OutboundIdReuseError(FailClosedError):
    """An outbound id was reused with different content."""


class SendNotCompletedError(FailClosedError):
    """A send did not complete (refused, failed, unresolved or rate limited)."""

    def __init__(self, reason: str, report: object | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.report = report
