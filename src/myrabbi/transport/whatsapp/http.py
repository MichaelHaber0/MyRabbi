"""Pluggable HTTP seam. The adapter never opens a socket itself.

``NullHttpClient`` is the default and raises on use, so a mis-wired deployment cannot reach the
internet by accident. A real client is a separate, reviewed, founder-approved change
(see docs/WHATSAPP_ADAPTER.md, "Founder decisions").
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from myrabbi.transport.whatsapp.errors import HttpClientNotConfiguredError


@dataclass(frozen=True, slots=True)
class HttpRequest:
    method: str
    url: str
    # Headers carry the bearer token: never shown in repr/logs.
    headers: Mapping[str, str] = field(repr=False)
    body: bytes = field(repr=False)
    timeout_s: float = 10.0


@dataclass(frozen=True, slots=True)
class HttpResponse:
    status: int
    body: bytes = field(default=b"", repr=False)


class HttpClient(Protocol):
    """Perform one HTTP request. Must raise ``HttpTimeoutError`` on timeout and
    ``HttpTransportError`` on connection-level failure; must NOT follow redirects off-host."""

    def request(self, req: HttpRequest) -> HttpResponse: ...


class NullHttpClient:
    def request(self, req: HttpRequest) -> HttpResponse:
        raise HttpClientNotConfiguredError("no HttpClient configured: refusing to send")
