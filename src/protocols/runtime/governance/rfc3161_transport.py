"""
WQ-UNI-2955 -- eIDAS 2.0 Art 42 RFC 3161 HTTP Transport seam.

Defines the narrow HttpTransport Protocol that RFC3161Provider uses for all
outbound HTTP.  Production code uses RequestsTransport; tests inject a
FakeTransport that returns canned DER bytes without touching the network.

Design constraints:
  - No network I/O in this module itself.
  - RequestsTransport is the only class that imports ``requests``.
  - All other callers depend only on the Protocol and dataclasses.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol, Tuple, runtime_checkable


# ---------------------------------------------------------------------------
# Value objects
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class HttpResponse:
    """Minimal HTTP response wrapper returned by HttpTransport.post."""

    status: int
    body: bytes
    content_type: str


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class HttpTransport(Protocol):
    """Narrow HTTP transport seam for RFC 3161 TSA requests."""

    def post(
        self,
        url: str,
        data: bytes,
        content_type: str,
        timeout: float,
        auth: Optional[Tuple[str, str]] = None,
    ) -> HttpResponse:
        """POST *data* to *url* and return the raw response.

        Raises:
            ConnectionError: if the remote host is unreachable.
            OSError: for low-level network errors (also acceptable).
        """
        ...  # pragma: no cover -- protocol body


# ---------------------------------------------------------------------------
# Default production transport
# ---------------------------------------------------------------------------


class RequestsTransport:
    """Production HttpTransport backed by the ``requests`` library.

    CI tests must NOT instantiate this class -- use FakeTransport instead.
    """

    def post(  # pragma: no cover -- requires live network; CI uses FakeTransport
        self,
        url: str,
        data: bytes,
        content_type: str,
        timeout: float,
        auth: Optional[Tuple[str, str]] = None,
    ) -> HttpResponse:
        import requests  # deferred import: not needed in test environment

        response = requests.post(
            url,
            data=data,
            headers={"Content-Type": content_type},
            timeout=timeout,
            auth=auth,
            verify=True,
        )
        return HttpResponse(
            status=response.status_code,
            body=response.content,
            content_type=response.headers.get("Content-Type", ""),
        )


__all__ = [
    "HttpResponse",
    "HttpTransport",
    "RequestsTransport",
]
