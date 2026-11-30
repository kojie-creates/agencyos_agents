"""
WQ-368 — API Versioning & Backward Compatibility.

Provides:
    _API_VERSION          — current API version string ("v1")
    _DEPRECATED_PATHS     — mapping of legacy path -> canonical /v1/ path
    V1Router              — APIRouter(prefix="/v1") for all versioned endpoints
    V1VersionMiddleware   — ASGI middleware that wraps /v1/* JSON responses
                           in {"api_version": "v1", "data": <payload>} and
                           emits Deprecation / Link headers on legacy paths.

Design (WQ-368 architectural record):
    - All canonical API paths are served under /v1/.
    - Legacy unversioned paths receive a 307 redirect to the /v1/ equivalent
      so that existing clients continue to work without modification.
    - Redirect responses carry:
          Deprecation: true
          Link: </v1/<path>>; rel="successor-version"
    - /healthz is infrastructure — it is never versioned, wrapped, or redirected.
    - The V1VersionMiddleware wraps only /v1/* application/json responses.
      Non-JSON responses (CSV, streaming, HTML) pass through unwrapped.
"""

from __future__ import annotations

import json
from typing import Callable

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# ---------------------------------------------------------------------------
# Version constant
# ---------------------------------------------------------------------------

_API_VERSION: str = "v1"

# ---------------------------------------------------------------------------
# Deprecated path map — legacy path prefix -> canonical /v1/ path prefix.
# Only paths that real clients call are listed; infrastructure paths like
# /healthz and /debug are intentionally excluded.
# ---------------------------------------------------------------------------

_DEPRECATED_PATHS: dict[str, str] = {
    "/api/metrics":                    "/v1/api/metrics",
    "/api/metrics/events":             "/v1/api/metrics/events",
    "/api/trust/public-key":           "/v1/api/trust/public-key",
    "/api/overrides":                  "/v1/api/overrides",
    "/api/governance/activity":        "/v1/api/governance/activity",
    "/api/governance/predictive-alerts": "/v1/api/governance/predictive-alerts",
    "/api/governance/changes":         "/v1/api/governance/changes",
    "/api/compliance/eu-ai-act":       "/v1/api/compliance/eu-ai-act",
    "/api/compliance/sla-metrics":     "/v1/api/compliance/sla-metrics",
    "/api/coverage":                   "/v1/api/coverage",
    "/api/events/export":              "/v1/api/events/export",
    "/api/decision":                   "/v1/api/decision",
    "/api/roles":                      "/v1/api/roles",
    "/api/users":                      "/v1/api/users",
    "/api/snapshot":                   "/v1/api/snapshot",
    "/api/scope":                      "/v1/api/scope",
    "/api/evidence":                   "/v1/api/evidence",
    "/agents":                         "/v1/agents",
    "/sessions":                       "/v1/sessions",
    "/state":                          "/v1/state",
    "/monitor":                        "/v1/monitor",
    "/regulator/proof":                "/v1/regulator/proof",
    "/chat":                           "/v1/chat",
}


def _canonical_v1_path(request_path: str) -> str | None:
    """Return the canonical /v1/ path for a legacy path, or None if not deprecated."""
    for legacy_prefix, canonical in _DEPRECATED_PATHS.items():
        if request_path == legacy_prefix or request_path.startswith(legacy_prefix + "/"):
            suffix = request_path[len(legacy_prefix):]
            return canonical + suffix
    return None


# ---------------------------------------------------------------------------
# v1 APIRouter — versioned endpoints are registered on this router.
# main.py includes it via app.include_router(v1_router).
# ---------------------------------------------------------------------------

v1_router = APIRouter(prefix="/v1", tags=["v1"])


# ---------------------------------------------------------------------------
# V1VersionMiddleware — wraps /v1/* JSON responses.
# Runs after all other middleware.
# ---------------------------------------------------------------------------


class V1VersionMiddleware(BaseHTTPMiddleware):
    """Wrap /v1/* JSON responses in {api_version, data} and redirect legacy paths.

    Behaviour:
        - If the request path is a known legacy path (in _DEPRECATED_PATHS):
              returns 307 with Location: /v1/... , Deprecation: true,
              Link: </v1/...>; rel="successor-version".
        - If the request path starts with /v1/ and the response is JSON:
              re-serialises body as {"api_version": "v1", "data": <original>}.
        - All other responses pass through unchanged.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path

        # --- legacy path redirect ---
        canonical = _canonical_v1_path(path)
        if canonical is not None:
            # Preserve query string.
            qs = request.url.query
            location = canonical + (f"?{qs}" if qs else "")
            return JSONResponse(
                status_code=307,
                content={"detail": "This endpoint has moved. Use the versioned path."},
                headers={
                    "Location": location,
                    "Deprecation": "true",
                    "Link": f'<{canonical}>; rel="successor-version"',
                },
            )

        # --- pass through non-/v1/ paths unchanged ---
        if not path.startswith("/v1/") and path != "/v1":
            return await call_next(request)

        # --- wrap /v1/* JSON responses ---
        response: Response = await call_next(request)
        content_type = response.headers.get("content-type", "")
        if "application/json" not in content_type:
            return response

        # Buffer body — only for JSON responses that are reasonably sized.
        body_bytes: bytes = b""
        async for chunk in response.body_iterator:  # type: ignore[attr-defined]
            body_bytes += chunk if isinstance(chunk, bytes) else chunk.encode()

        try:
            original = json.loads(body_bytes)
        except (json.JSONDecodeError, ValueError):
            # If for any reason the body is not valid JSON, return as-is.
            from starlette.responses import Response as _R
            return _R(
                content=body_bytes,
                status_code=response.status_code,
                headers=dict(response.headers),
                media_type=content_type,
            )

        wrapped = json.dumps(
            {"api_version": _API_VERSION, "data": original},
            ensure_ascii=False,
        )

        # Rebuild headers, updating Content-Length.
        headers = dict(response.headers)
        headers["content-length"] = str(len(wrapped.encode()))

        from starlette.responses import Response as _R
        return _R(
            content=wrapped.encode(),
            status_code=response.status_code,
            headers=headers,
            media_type="application/json",
        )
