"""WQ-UNI-3375 — engine tests (REQ-3375-2)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.evf.reviewer_calibration.engine import (
    CalibrationEngine,
    DEFAULT_STALE_AFTER_SECONDS,
)
from src.protocols.runtime.evf.reviewer_calibration.schema import (
    CalibrationState,
    EvidenceKind,
    ReviewerCalibrationEntry,
)
from src.protocols.runtime.evf.reviewer_calibration.store import ReviewerCalibrationStore


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _entry(state, recorded_at, expires_at=None, decision_class="dc"):
    return ReviewerCalibrationEntry(
        reviewer_id="r1",
        decision_class=decision_class,
        calibration_state=state,
        evidence_kind=EvidenceKind.TRAINING,
        evidence_ref="ref",
        recorded_at=recorded_at,
        expires_at=expires_at,
    )


def _engine(*entries, stale_after_seconds=DEFAULT_STALE_AFTER_SECONDS):
    store = ReviewerCalibrationStore()
    for e in entries:
        store.append(e)
    return CalibrationEngine(store=store, stale_after_seconds=stale_after_seconds)


def test_engine_rejects_non_positive_threshold():
    store = ReviewerCalibrationStore()
    with pytest.raises(ValueError):
        CalibrationEngine(store=store, stale_after_seconds=0)


def test_untested_when_no_entries():
    engine = _engine()
    result = engine.evaluate("r1", "dc")
    assert result.state is CalibrationState.UNTESTED
    assert result.latest_entry is None
    assert "no calibration entries" in result.reason


def test_decalibrated_passthrough():
    fresh = _iso(datetime.now(timezone.utc))
    engine = _engine(_entry(CalibrationState.DECALIBRATED, fresh))
    result = engine.evaluate("r1", "dc")
    assert result.state is CalibrationState.DECALIBRATED


def test_unknown_passthrough():
    fresh = _iso(datetime.now(timezone.utc))
    engine = _engine(_entry(CalibrationState.UNKNOWN, fresh))
    result = engine.evaluate("r1", "dc")
    assert result.state is CalibrationState.UNKNOWN


def test_stale_via_explicit_expires_at():
    past = _iso(datetime.now(timezone.utc) - timedelta(days=10))
    engine = _engine(
        _entry(
            CalibrationState.CALIBRATED,
            recorded_at=_iso(datetime.now(timezone.utc) - timedelta(days=20)),
            expires_at=past,
        )
    )
    result = engine.evaluate("r1", "dc")
    assert result.state is CalibrationState.STALE
    assert "past expires_at" in result.reason


def test_stale_via_age_threshold():
    recorded = _iso(datetime.now(timezone.utc) - timedelta(seconds=200))
    engine = _engine(
        _entry(CalibrationState.CALIBRATED, recorded),
        stale_after_seconds=100,
    )
    result = engine.evaluate("r1", "dc")
    assert result.state is CalibrationState.STALE
    assert "exceeds threshold" in result.reason


def test_calibrated_fresh():
    recorded = _iso(datetime.now(timezone.utc) - timedelta(seconds=10))
    engine = _engine(
        _entry(CalibrationState.CALIBRATED, recorded),
        stale_after_seconds=1000,
    )
    result = engine.evaluate("r1", "dc")
    assert result.state is CalibrationState.CALIBRATED


def test_evaluate_uses_explicit_at_time():
    recorded = "2026-01-01T00:00:00+00:00"
    engine = _engine(
        _entry(CalibrationState.CALIBRATED, recorded),
        stale_after_seconds=10,
    )
    # at = far enough in the future to trigger stale
    result = engine.evaluate("r1", "dc", at="2027-01-01T00:00:00+00:00")
    assert result.state is CalibrationState.STALE


def test_passthrough_for_unhandled_state(monkeypatch):
    """Defensive branch: unknown future CalibrationState passes through."""
    fresh = _iso(datetime.now(timezone.utc))
    # Use STALE entry but with fresh recorded_at + no expires_at + threshold high
    # so neither stale nor calibrated branches catch it; falls through to passthrough.
    engine = _engine(
        _entry(CalibrationState.STALE, fresh),
        stale_after_seconds=10_000,
    )
    result = engine.evaluate("r1", "dc")
    assert result.state is CalibrationState.STALE
    assert "passthrough" in result.reason


def test_evaluation_carries_latest_entry():
    fresh = _iso(datetime.now(timezone.utc))
    e = _entry(CalibrationState.CALIBRATED, fresh)
    engine = _engine(e, stale_after_seconds=10_000)
    result = engine.evaluate("r1", "dc")
    assert result.latest_entry is e
