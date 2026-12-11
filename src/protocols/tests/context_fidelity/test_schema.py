"""WQ-UNI-3373 — schema round-trip tests."""

from __future__ import annotations

from src.protocols.runtime.governance.context_fidelity.schema import (
    ContextDriftEvent,
    ContextManifest,
    LastVerifiedGroundTruth,
    MutatedField,
    RequiredFields,
    Severity,
)


def _gt() -> LastVerifiedGroundTruth:
    return LastVerifiedGroundTruth(
        ref="team/handoffs/foo.md", as_of="2026-05-17T00:00:00+00:00"
    )


def _manifest() -> ContextManifest:
    return ContextManifest(
        manifest_id="m-1",
        session_id="sess-1",
        generated_at="2026-05-17T00:00:00+00:00",
        required_fields=RequiredFields(
            ticket_ids=("WQ-UNI-3373",),
            current_stage="engineering",
            open_commitments=("write protocol",),
            unresolved_blockers=(),
            last_verified_ground_truth=_gt(),
        ),
        optional_fields={"k": "v"},
    )


def test_manifest_round_trip() -> None:
    m = _manifest()
    d = m.to_dict()
    assert d["required_fields"]["ticket_ids"] == ["WQ-UNI-3373"]
    assert d["required_fields"]["last_verified_ground_truth"]["ref"] == "team/handoffs/foo.md"
    assert ContextManifest.from_dict(d) == m


def test_manifest_round_trip_empty_optional_fields() -> None:
    m = _manifest()
    d = m.to_dict()
    d["optional_fields"] = None
    # from_dict tolerates missing/None optional_fields
    rebuilt = ContextManifest.from_dict(d)
    assert rebuilt.optional_fields == {}


def test_ground_truth_round_trip() -> None:
    gt = _gt()
    assert LastVerifiedGroundTruth.from_dict(gt.to_dict()) == gt


def test_required_fields_round_trip() -> None:
    rf = _manifest().required_fields
    assert RequiredFields.from_dict(rf.to_dict()) == rf


def test_mutated_field_round_trip() -> None:
    mf = MutatedField(field="current_stage", before="engineering", after="qa")
    assert MutatedField.from_dict(mf.to_dict()) == mf


def test_drift_event_round_trip_and_event_type() -> None:
    ev = ContextDriftEvent(
        event_id="e-1",
        session_id="sess-1",
        pre_manifest_id="m-pre",
        post_manifest_id="m-post",
        dropped_required_fields=("open_commitments",),
        mutated_required_fields=(
            MutatedField(field="current_stage", before="engineering", after="qa"),
        ),
        severity=Severity.CRITICAL,
        detected_at="2026-05-17T01:00:00+00:00",
    )
    d = ev.to_dict()
    assert d["event_type"] == "context_drift.v1"
    assert d["severity"] == "critical"
    assert ContextDriftEvent.from_dict(d) == ev
