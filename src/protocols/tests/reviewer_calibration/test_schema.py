"""WQ-UNI-3375 — schema tests (REQ-3375-1)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.evf.reviewer_calibration.schema import (
    CalibrationState,
    EvidenceKind,
    ReviewerCalibrationEntry,
    _parse_iso,
    _utc_now_iso,
)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def test_entry_to_from_dict_round_trip():
    entry = ReviewerCalibrationEntry(
        reviewer_id="r1",
        decision_class="evf.admission",
        calibration_state=CalibrationState.CALIBRATED,
        evidence_kind=EvidenceKind.TRAINING,
        evidence_ref="ref://t",
        recorded_at="2026-01-01T00:00:00+00:00",
        expires_at="2027-01-01T00:00:00+00:00",
        recorded_by="architect",
        notes="ok",
    )
    data = entry.to_dict()
    assert data["calibration_state"] == "calibrated"
    assert data["evidence_kind"] == "training"
    restored = ReviewerCalibrationEntry.from_dict(data)
    assert restored == entry


def test_from_dict_defaults_recorded_at_when_missing():
    data = {
        "reviewer_id": "r1",
        "decision_class": "dc",
        "calibration_state": "calibrated",
        "evidence_kind": "training",
        "evidence_ref": "ref",
    }
    restored = ReviewerCalibrationEntry.from_dict(data)
    # recorded_at filled in with current time
    assert restored.recorded_at  # truthy ISO string
    assert restored.recorded_by == ""
    assert restored.notes is None
    assert restored.expires_at is None


def test_is_expired_false_when_no_expiry():
    entry = ReviewerCalibrationEntry(
        reviewer_id="r",
        decision_class="dc",
        calibration_state=CalibrationState.CALIBRATED,
        evidence_kind=EvidenceKind.TRAINING,
        evidence_ref="ref",
    )
    assert entry.is_expired() is False


def test_is_expired_true_past_expiry():
    past = _iso(datetime.now(timezone.utc) - timedelta(days=10))
    entry = ReviewerCalibrationEntry(
        reviewer_id="r",
        decision_class="dc",
        calibration_state=CalibrationState.CALIBRATED,
        evidence_kind=EvidenceKind.TRAINING,
        evidence_ref="ref",
        expires_at=past,
    )
    assert entry.is_expired() is True


def test_is_expired_false_before_expiry_with_at():
    future = _iso(datetime.now(timezone.utc) + timedelta(days=10))
    entry = ReviewerCalibrationEntry(
        reviewer_id="r",
        decision_class="dc",
        calibration_state=CalibrationState.CALIBRATED,
        evidence_kind=EvidenceKind.TRAINING,
        evidence_ref="ref",
        expires_at=future,
    )
    now_iso = _iso(datetime.now(timezone.utc))
    assert entry.is_expired(at=now_iso) is False


def test_utc_now_iso_returns_iso_string():
    iso = _utc_now_iso()
    parsed = _parse_iso(iso)
    assert parsed.tzinfo is not None


def test_parse_iso_handles_z_suffix_and_naive():
    z = _parse_iso("2026-01-01T00:00:00Z")
    assert z.tzinfo is not None
    naive = _parse_iso("2026-01-01T00:00:00")
    assert naive.tzinfo is timezone.utc


def test_calibration_state_enum_values():
    assert CalibrationState("calibrated") is CalibrationState.CALIBRATED
    with pytest.raises(ValueError):
        CalibrationState("nope")


def test_evidence_kind_enum_values():
    assert EvidenceKind("peer_review") is EvidenceKind.PEER_REVIEW
    with pytest.raises(ValueError):
        EvidenceKind("nope")
