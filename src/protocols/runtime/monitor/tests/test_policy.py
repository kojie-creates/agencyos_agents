"""Assurance policy tests (WQ-UNI-3376).

Validates the canonical AC: "No dashboard or receipt can imply full
assurance from a stale, failed, saturated, or unknown monitor."
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.monitor import (
    AssuranceClaimRejected,
    AssuranceStatus,
    assured_verdict_allowed,
)
from src.protocols.runtime.monitor.policy import require_assured


@pytest.mark.parametrize(
    "status,expected",
    [
        (AssuranceStatus.current, True),
        (AssuranceStatus.stale, False),
        (AssuranceStatus.failed, False),
        (AssuranceStatus.saturated, False),
        (AssuranceStatus.unknown, False),
    ],
)
def test_assured_only_when_current(status, expected):
    assert assured_verdict_allowed(status) is expected


def test_require_assured_passes_on_current():
    require_assured(AssuranceStatus.current, monitor_id="m1")  # must not raise


@pytest.mark.parametrize(
    "status",
    [
        AssuranceStatus.stale,
        AssuranceStatus.failed,
        AssuranceStatus.saturated,
        AssuranceStatus.unknown,
    ],
)
def test_require_assured_raises_on_non_current(status):
    with pytest.raises(AssuranceClaimRejected) as exc:
        require_assured(status, monitor_id="m1")
    assert exc.value.status is status
    assert exc.value.monitor_id == "m1"
