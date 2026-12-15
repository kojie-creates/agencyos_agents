"""WQ-SEC-009 -- RFC 8594 deprecation header computation utility.

Provides Sunset, Deprecation, Warning: 299 header computation for legacy static
admissibility paths undergoing 180-day deprecation to the /v1/admissibility/
canonical namespace.

Three phases measured from the sunset date:
  Phase 1 (day -180 to -91): Deprecation: true + Sunset: <date>
  Phase 2 (day -90 to -1):    additionally Warning: 299
  Phase 3 (day 0+):           308 Permanent Redirect

REQ-SEC-009-005: compute_sunset_date, get_deprecation_headers, get_deprecation_phase
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone


def compute_sunset_date(launch_date_iso: str | None = None) -> str:
    """Compute the sunset date (launch + 180 days).

    Precedence:
      1. Explicit launch_date_iso argument (ISO 8601).
      2. ADMISSIBILITY_SUNSET_DATE environment variable.
      3. now(UTC) + 180 days (dev convenience default).

    Returns ISO 8601 string.
    """
    if launch_date_iso is None:
        launch_date_iso = os.environ.get("ADMISSIBILITY_SUNSET_DATE")
    if launch_date_iso:
        return launch_date_iso
    return (datetime.now(timezone.utc) + timedelta(days=180)).isoformat()


def _parse_sunset(sunset_iso: str) -> datetime:
    """Parse an ISO 8601 sunset date string to a naive UTC datetime."""
    dt = datetime.fromisoformat(sunset_iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def get_deprecation_phase(sunset_date: datetime) -> int:
    """Return the deprecation phase (1, 2, or 3) relative to the sunset date.

    Phase 1: -180 to -91 days (normal deprecation notice)
    Phase 2: -90 to -1 days (final warning)
    Phase 3: 0+ days (redirect)
    """
    now = datetime.now(timezone.utc)
    days_until_sunset = (sunset_date - now).days
    if days_until_sunset < 0:
        return 3
    if days_until_sunset <= 90:
        return 2
    return 1


def _format_http_date(dt: datetime) -> str:
    """Format a datetime as an HTTP-date (RFC 7231 IMF-fixdate)."""
    return dt.strftime("%a, %d %b %Y %H:%M:%S GMT")


def get_deprecation_headers(legacy_path: str, canonical_path: str) -> dict:
    """Return RFC 8594 headers dict for the given legacy -> canonical mapping.

    The returned dict includes an internal key '_phase' for route-layer logic.
    Phase 3 returns a 308 Redirect with a Location header instead of
    Deprecation/Sunset headers.

    Parameters
    ----------
    legacy_path:
        The legacy URL path (e.g. "/api/workflow/upload").
    canonical_path:
        The canonical replacement path (e.g. "/v1/admissibility/workflow").

    Returns
    -------
    dict with keys:
      Phase 1: Deprecation, Sunset, _phase
      Phase 2: Deprecation, Sunset, Warning, _phase
      Phase 3: Location, _phase
    """
    sunset_iso = compute_sunset_date()
    sunset_dt = _parse_sunset(sunset_iso)
    phase = get_deprecation_phase(sunset_dt)
    sunset_http = _format_http_date(sunset_dt)

    if phase == 3:
        return {
            "_phase": 3,
            "Location": canonical_path,
        }

    headers: dict = {
        "_phase": phase,
        "Deprecation": "true",
        "Sunset": sunset_http,
    }
    if phase == 2:
        headers["Warning"] = (
            f'299 - "Endpoint deprecated; migrate to {canonical_path}"'
        )
    return headers
