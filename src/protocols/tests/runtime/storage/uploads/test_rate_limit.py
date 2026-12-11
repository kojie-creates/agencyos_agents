"""Tests for check_and_record."""

from __future__ import annotations

import pytest

from src.protocols.runtime.storage.uploads.rate_limit import RateLimitExceeded, check_and_record


def test_under_limit_passes():
    for i in range(3):
        check_and_record(
            subsystem="evf", org_id="org-A", limit=5, window_seconds=60, now=100.0 + i
        )


def test_at_limit_raises():
    for i in range(5):
        check_and_record(
            subsystem="evf", org_id="org-A", limit=5, window_seconds=60, now=100.0 + i
        )
    with pytest.raises(RateLimitExceeded):
        check_and_record(
            subsystem="evf", org_id="org-A", limit=5, window_seconds=60, now=105.0
        )


def test_window_rollover_resets():
    for i in range(5):
        check_and_record(
            subsystem="evf", org_id="org-A", limit=5, window_seconds=10, now=100.0 + i
        )
    # Outside the window — old entries drop.
    check_and_record(
        subsystem="evf", org_id="org-A", limit=5, window_seconds=10, now=200.0
    )


def test_per_subsystem_org_isolation():
    for i in range(5):
        check_and_record(
            subsystem="evf", org_id="org-A", limit=5, window_seconds=60, now=100.0 + i
        )
    # Different org — independent bucket.
    check_and_record(
        subsystem="evf", org_id="org-B", limit=5, window_seconds=60, now=100.0
    )
    # Different subsystem — independent bucket.
    check_and_record(
        subsystem="workflow", org_id="org-A", limit=5, window_seconds=60, now=100.0
    )


def test_invalid_limit():
    with pytest.raises(ValueError):
        check_and_record(subsystem="evf", org_id="o", limit=0, window_seconds=60)


def test_invalid_window():
    with pytest.raises(ValueError):
        check_and_record(subsystem="evf", org_id="o", limit=1, window_seconds=0)


def test_blank_subsystem_or_org():
    with pytest.raises(ValueError):
        check_and_record(subsystem="", org_id="o", limit=1, window_seconds=60)
    with pytest.raises(ValueError):
        check_and_record(subsystem="evf", org_id="", limit=1, window_seconds=60)


def test_default_now_uses_clock():
    # No `now` arg — uses time.time(); just verify it doesn't crash.
    check_and_record(
        subsystem="evf", org_id="org-CLOCK", limit=1, window_seconds=60
    )
