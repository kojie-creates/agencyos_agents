"""WQ-UNI-3375 — store tests (REQ-3375-1)."""

from __future__ import annotations

from src.protocols.runtime.evf.reviewer_calibration.schema import (
    CalibrationState,
    EvidenceKind,
    ReviewerCalibrationEntry,
)
from src.protocols.runtime.evf.reviewer_calibration.store import ReviewerCalibrationStore


def _entry(
    reviewer_id="r1",
    decision_class="dc",
    state=CalibrationState.CALIBRATED,
    recorded_at="2026-01-01T00:00:00+00:00",
):
    return ReviewerCalibrationEntry(
        reviewer_id=reviewer_id,
        decision_class=decision_class,
        calibration_state=state,
        evidence_kind=EvidenceKind.TRAINING,
        evidence_ref="ref",
        recorded_at=recorded_at,
    )


def test_append_and_all_entries_snapshot():
    store = ReviewerCalibrationStore()
    e = _entry()
    store.append(e)
    snap = store.all_entries()
    assert snap == (e,)
    # snapshot is immutable
    assert isinstance(snap, tuple)


def test_extend_preserves_order():
    store = ReviewerCalibrationStore()
    a = _entry(recorded_at="2026-01-01T00:00:00+00:00")
    b = _entry(recorded_at="2026-02-01T00:00:00+00:00")
    store.extend([a, b])
    assert store.all_entries() == (a, b)


def test_entries_for_filters_by_key():
    store = ReviewerCalibrationStore()
    a = _entry(reviewer_id="r1", decision_class="dc1")
    b = _entry(reviewer_id="r2", decision_class="dc1")
    c = _entry(reviewer_id="r1", decision_class="dc2")
    store.extend([a, b, c])
    assert store.entries_for("r1", "dc1") == (a,)
    assert store.entries_for("r2", "dc1") == (b,)
    assert store.entries_for("r1", "dc2") == (c,)
    assert store.entries_for("nope", "dc1") == ()


def test_latest_returns_most_recent_by_recorded_at():
    store = ReviewerCalibrationStore()
    a = _entry(recorded_at="2026-01-01T00:00:00+00:00")
    b = _entry(recorded_at="2026-03-01T00:00:00+00:00")
    c = _entry(recorded_at="2026-02-01T00:00:00+00:00")
    store.extend([a, b, c])
    assert store.latest("r1", "dc") is b


def test_latest_none_when_no_entries():
    store = ReviewerCalibrationStore()
    assert store.latest("r", "dc") is None


def test_latest_breaks_ties_by_insertion_order():
    store = ReviewerCalibrationStore()
    ts = "2026-01-01T00:00:00+00:00"
    first = _entry(recorded_at=ts)
    second = _entry(recorded_at=ts)
    store.extend([first, second])
    assert store.latest("r1", "dc") is second
