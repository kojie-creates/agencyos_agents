"""
runtime/sdk/python/transport.py -- WQ-UNI-221

HTTP transport layer for the OBEXGATE Python SDK.

Responsibilities:
- Build and send HTTP requests to the OBEXGATE API
- Handle retry logic with exponential backoff on transport failures
- Map HTTP error responses to typed SDK errors via errors.map_error_response
- Provide an injectable _HttpAdapter seam for testing (no real network in tests)
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Tuple

from src.protocols.runtime.sdk.python.errors import (
    OBEXGATEError,
    RetryExhaustedError,
    TransportError,
    map_error_response,
)


# ---------------------------------------------------------------------------
# HTTP adapter seam
# ---------------------------------------------------------------------------

class _HttpResponse:
    """
    Minimal HTTP response abstraction.

    Attributes:
        status_code -- integer HTTP status code
        body        -- parsed response body dict (or None if no body)
        headers     -- response headers dict
    """

    def __init__(
        self,
        status_code: int,
        body: Optional[Dict[str, Any]],
        headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.status_code = status_code
        self.body = body or {}
        self.headers = headers or {}


class _HttpAdapter:
    """
    Default HTTP adapter using urllib (stdlib only; no external deps).

    Tests inject a fake adapter to avoid real network calls.
    The default implementation is excluded from coverage because it requires
    a live network connection.
    """

    def request(  # pragma: no cover
        self,
        method: str,
        url: str,
        headers: Dict[str, str],
        body: Optional[bytes],
        timeout_seconds: float,
    ) -> _HttpResponse:
        """
        Execute an HTTP request and return an _HttpResponse.

        Raises:
            TransportError -- on connection or timeout failure
        """
        req = urllib.request.Request(
            url=url,
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                raw_body = resp.read().decode("utf-8")
                parsed = json.loads(raw_body) if raw_body else {}
                resp_headers = dict(resp.headers)
                return _HttpResponse(
                    status_code=resp.status,
                    body=parsed,
                    headers=resp_headers,
                )
        except urllib.error.HTTPError as exc:
            raw_body = exc.read().decode("utf-8") if exc.fp else ""
            try:
                parsed = json.loads(raw_body) if raw_body else {}
            except Exception:
                parsed = {"code": "ERR_INTERNAL_UNEXPECTED", "message": raw_body}
            return _HttpResponse(
                status_code=exc.code,
                body=parsed,
            )
        except urllib.error.URLError as exc:
            raise TransportError(
                message=f"Connection failed: {exc.reason}",
                cause=exc,
            ) from exc
        except TimeoutError as exc:
            raise TransportError(
                message="Request timed out.",
                cause=exc,
            ) from exc


# ---------------------------------------------------------------------------
# Retry logic
# ---------------------------------------------------------------------------

@dataclass
class RetryConfig:
    """
    Configuration for retry behaviour.

    Fields:
        max_attempts    -- total number of attempts (1 = no retry)
        base_delay_s    -- initial backoff delay in seconds
        max_delay_s     -- maximum backoff delay cap
        backoff_factor  -- multiplier applied to delay on each attempt
        sleep_fn        -- injectable sleep function (for testing)
    """
    max_attempts: int = 3
    base_delay_s: float = 0.5
    max_delay_s: float = 30.0
    backoff_factor: float = 2.0
    sleep_fn: Callable[[float], None] = field(default_factory=lambda: time.sleep)

    def delay_for_attempt(self, attempt: int) -> float:
        """
        Return the sleep duration before the given attempt number (1-indexed).

        attempt=1 is the first retry (after the initial failure).
        """
        delay = self.base_delay_s * (self.backoff_factor ** (attempt - 1))
        return min(delay, self.max_delay_s)


def _is_retryable_status(status_code: int) -> bool:
    """Return True for HTTP status codes that warrant a retry."""
    return status_code in (429, 500, 502, 503, 504)


# ---------------------------------------------------------------------------
# Transport
# ---------------------------------------------------------------------------

class Transport:
    """
    Manages HTTP communication with the OBEXGATE API.

    Handles:
    - Header construction (auth headers, Content-Type)
    - Retry loop with exponential backoff
    - Response deserialization and error mapping
    """

    def __init__(
        self,
        base_url: str,
        api_key: Optional[str] = None,
        bearer_token: Optional[str] = None,
        retry_config: Optional[RetryConfig] = None,
        timeout_seconds: float = 30.0,
        http_adapter: Optional[_HttpAdapter] = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._bearer_token = bearer_token
        self._retry_config = retry_config or RetryConfig()
        self._timeout_seconds = timeout_seconds
        self._http = http_adapter or _HttpAdapter()

    def _build_headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """Build request headers with auth credentials."""
        headers: Dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self._bearer_token:
            headers["Authorization"] = f"Bearer {self._bearer_token}"
        elif self._api_key:
            headers["X-API-Key"] = self._api_key
        if extra:
            headers.update(extra)
        return headers

    def _build_url(self, path: str, query: Optional[Dict[str, str]] = None) -> str:
        """Construct full URL from path and optional query params."""
        url = f"{self._base_url}{path}"
        if query:
            qs = urllib.parse.urlencode({k: v for k, v in query.items() if v is not None})
            if qs:
                url = f"{url}?{qs}"
        return url

    def request(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
        query: Optional[Dict[str, str]] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Execute an HTTP request with retry logic.

        Args:
            method          -- HTTP method ("GET", "POST", etc.)
            path            -- URL path (e.g. "/v1/submissions")
            body            -- request body dict (serialized to JSON)
            query           -- query string parameters
            extra_headers   -- additional headers to merge

        Returns:
            Parsed response body dict on success (2xx).

        Raises:
            OBEXGATEError subclass on failure (after retries are exhausted).
        """
        url = self._build_url(path, query)
        headers = self._build_headers(extra_headers)
        raw_body: Optional[bytes] = None
        if body is not None:
            raw_body = json.dumps(body).encode("utf-8")

        last_error: Optional[Exception] = None
        rc = self._retry_config

        for attempt in range(1, rc.max_attempts + 1):
            try:
                resp = self._http.request(
                    method=method,
                    url=url,
                    headers=headers,
                    body=raw_body,
                    timeout_seconds=self._timeout_seconds,
                )
            except TransportError as exc:
                last_error = exc
                if attempt < rc.max_attempts:
                    rc.sleep_fn(rc.delay_for_attempt(attempt))
                    continue
                raise RetryExhaustedError(
                    attempts=rc.max_attempts,
                    last_error=exc,
                ) from exc

            if resp.status_code < 300:
                return resp.body

            # Map to typed error
            sdk_error = map_error_response(resp.status_code, resp.body)
            last_error = sdk_error

            # Retry on retryable status codes
            if sdk_error.retryable and attempt < rc.max_attempts:
                rc.sleep_fn(rc.delay_for_attempt(attempt))
                continue

            raise sdk_error

        # Should not reach here, but guard anyway  # pragma: no cover
        raise RetryExhaustedError(  # pragma: no cover
            attempts=rc.max_attempts,
            last_error=last_error,
        )
