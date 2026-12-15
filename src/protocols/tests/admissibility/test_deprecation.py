"""WQ-SEC-009 -- Unit tests for RFC 8594 deprecation header utility.

REQ-SEC-009-005: compute_sunset_date, get_deprecation_headers, get_deprecation_phase
REQ-SEC-009-006: Phase 1 Deprecation + Sunset headers
REQ-SEC-009-007: Phase 2 Warning: 299 header
REQ-SEC-009-008: Phase 3 308 Redirect
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Generator

import pytest

from src.protocols.runtime.compliance.admissibility.deprecation import (
    compute_sunset_date,
    get_deprecation_headers,
    get_deprecation_phase,
)


# ---------------------------------------------------------------------------
# compute_sunset_date
# ---------------------------------------------------------------------------

class TestComputeSunsetDate:
    def test_explicit_launch_date_used_directly(self):
        """Explicit launch_date_iso is used as-is (no 180-day offset)."""
        result = compute_sunset_date("2026-12-31T00:00:00Z")
        assert result == "2026-12-31T00:00:00Z"

    def test_env_var_overrides_default(self, monkeypatch):
        """ADMISSIBILITY_SUNSET_DATE env var is used when no explicit arg."""
        monkeypatch.setenv("ADMISSIBILITY_SUNSET_DATE", "2027-06-15T12:00:00+00:00")
        result = compute_sunset_date()
        assert result == "2027-06-15T12:00:00+00:00"

    def test_default_is_now_plus_180_days(self, monkeypatch):
        """When neither arg nor env var is set, default is now + 180 days."""
        monkeypatch.delenv("ADMISSIBILITY_SUNSET_DATE", raising=False)
        result = compute_sunset_date()
        dt = datetime.fromisoformat(result)
        expected = datetime.now(timezone.utc) + timedelta(days=180)
        assert abs((expected - dt).total_seconds()) < 2


# ---------------------------------------------------------------------------
# get_deprecation_phase
# ---------------------------------------------------------------------------

class TestGetDeprecationPhase:
    def test_phase_1_when_more_than_90_days_until_sunset(self):
        """Phase 1 when sunset is >90 days in the future."""
        sunset = datetime.now(timezone.utc) + timedelta(days=120)
        phase = get_deprecation_phase(sunset)
        assert phase == 1

    def test_phase_2_when_90_or_fewer_days_until_sunset(self):
        """Phase 2 when sunset is <=90 days away (but still future)."""
        sunset = datetime.now(timezone.utc) + timedelta(days=45)
        phase = get_deprecation_phase(sunset)
        assert phase == 2

    def test_phase_2_exact_90_days_boundary(self):
        """Phase 2 when exactly 90 days until sunset."""
        sunset = datetime.now(timezone.utc) + timedelta(days=90)
        phase = get_deprecation_phase(sunset)
        assert phase == 2

    def test_phase_3_when_sunset_has_passed(self):
        """Phase 3 when sunset date is in the past."""
        sunset = datetime.now(timezone.utc) - timedelta(days=10)
        phase = get_deprecation_phase(sunset)
        assert phase == 3


# ---------------------------------------------------------------------------
# get_deprecation_headers -- uses _freeze_time helper
# ---------------------------------------------------------------------------

class TestGetDeprecationHeaders:
    def test_phase_1_has_deprecation_and_sunset(self):
        """Phase 1 returns Deprecation: true and Sunset (no Warning, no Redirect)."""
        with _freeze_time(days_from_sunset=150):
            headers = get_deprecation_headers(
                "/api/workflow/upload", "/v1/admissibility/workflow"
            )
        assert headers["_phase"] == 1
        assert headers["Deprecation"] == "true"
        assert "Sunset" in headers
        assert "Warning" not in headers
        assert "Location" not in headers

    def test_phase_2_has_warning_header(self):
        """Phase 2 adds Warning: 299 header alongside Deprecation + Sunset."""
        with _freeze_time(days_from_sunset=45):
            headers = get_deprecation_headers(
                "/api/workflow/upload", "/v1/admissibility/workflow"
            )
        assert headers["_phase"] == 2
        assert headers["Deprecation"] == "true"
        assert "Sunset" in headers
        assert "Warning" in headers
        assert "/v1/admissibility/workflow" in headers["Warning"]

    def test_phase_2_warning_includes_canonical_path(self):
        """Warning: 299 header includes the correct canonical migration path."""
        with _freeze_time(days_from_sunset=50):
            headers = get_deprecation_headers(
                "/api/evf/upload/confirm", "/v1/admissibility/evf"
            )
        assert "/v1/admissibility/evf" in headers["Warning"]

    def test_phase_3_returns_location_for_redirect(self):
        """Phase 3 returns Location for 308 redirect (no Deprecation/Sunset)."""
        with _freeze_time(days_from_sunset=-10):
            headers = get_deprecation_headers(
                "/api/workflow/upload", "/v1/admissibility/workflow"
            )
        assert headers["_phase"] == 3
        assert headers["Location"] == "/v1/admissibility/workflow"
        assert "Deprecation" not in headers
        assert "Sunset" not in headers

    def test_sunset_header_is_http_date_format(self):
        """Sunset header is formatted as HTTP-date (RFC 7231 IMF-fixdate)."""
        with _freeze_time(days_from_sunset=150):
            headers = get_deprecation_headers(
                "/api/workflow/upload", "/v1/admissibility/workflow"
            )
        assert "Sunset" in headers
        assert "GMT" in headers["Sunset"]

    def test_naive_sunset_iso_handled(self, monkeypatch):
        """Naive (no timezone) ISO strings are promoted to UTC."""
        import runtime.compliance.admissibility.deprecation as _mod

        class _FrozenDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                naive = datetime(2098, 1, 1)
                return naive if tz is None else naive.replace(tzinfo=timezone.utc)

        monkeypatch.setattr(_mod, "datetime", _FrozenDatetime)
        monkeypatch.setenv("ADMISSIBILITY_SUNSET_DATE", "2099-01-01T00:00:00")  # naive

        headers = get_deprecation_headers(
            "/api/workflow/upload", "/v1/admissibility/workflow"
        )
        assert headers["_phase"] == 1  # > 90 days away
        assert headers["Deprecation"] == "true"


# ---------------------------------------------------------------------------
# time-freezing helper
# ---------------------------------------------------------------------------

@contextmanager
def _freeze_time(days_from_sunset: int) -> Generator[None, None, None]:
    """Freeze datetime.now() relative to a sunset date via env var.

    Sets ADMISSIBILITY_SUNSET_DATE to a fixed date such that "now" is
    `days_from_sunset` days before (or after, if negative) the sunset date.
    Patches the module-level `datetime` with a subclass whose `.now()` returns
    the computed frozen time.
    """
    import os as _os
    import runtime.compliance.admissibility.deprecation as _mod

    # Choose a stable sunset date far enough in the future for phase 1/2 tests.
    _sunset_iso = "2099-06-15T00:00:00Z"
    _sunset_dt = datetime(2099, 6, 15, tzinfo=timezone.utc)
    _frozen_now = _sunset_dt - timedelta(days=days_from_sunset)

    # Subclass datetime so .now() returns our frozen value.
    class _FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return _frozen_now.replace(tzinfo=None)
            return _frozen_now

    _orig_datetime = _mod.datetime
    _orig_environ_get = _os.environ.get

    try:
        _mod.datetime = _FrozenDatetime
        # Patch os.environ.get to return our sunset date for ADMISSIBILITY_SUNSET_DATE.
        # We use __dict__ on the builtins module to patch safely.
        def _patched_environ_get(key, default=None):
            if key == "ADMISSIBILITY_SUNSET_DATE":
                return _sunset_iso
            return _orig_environ_get(key, default)
        _os.environ.get = _patched_environ_get  # type: ignore[method-assign]
        yield
    finally:
        _mod.datetime = _orig_datetime
        _os.environ.get = _orig_environ_get  # type: ignore[method-assign]
