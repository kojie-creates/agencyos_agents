"""WQ-UNI-3373 — detector tests."""

from __future__ import annotations

import pytest

from src.protocols.runtime.governance.context_fidelity.detector import detect_context_drift
from src.protocols.runtime.governance.context_fidelity.manifest import build_manifest
from src.protocols.runtime.governance.context_fidelity.schema import (
    LastVerifiedGroundTruth,
    Severity,
)


GT = LastVerifiedGroundTruth(
    ref="team/handoffs/x.md", as_of="2026-05-17T00:00:00+00:00"
)


def _m(**overrides):
    defaults = dict(
        session_id="sess-1",
        ticket_ids=["WQ-UNI-3373"],
        current_stage="engineering",
        open_commitments=["finish protocol"],
        unresolved_blockers=[],
        last_verified_ground_truth=GT,
    )
    defaults.update(overrides)
    return build_manifest(**defaults)


def test_no_drift_returns_none() -> None:
    pre = _m(manifest_id="m1")
    post = _m(manifest_id="m2")
    assert detect_context_drift(pre, post, now="2026-05-17T02:00:00+00:00") is None


def test_drops_open_commitments_triggers_critical() -> None:
    pre = _m(manifest_id="m1", open_commitments=["finish protocol", "wire banner"])
    post = _m(manifest_id="m2", open_commitments=[])
    ev = detect_context_drift(pre, post, now="2026-05-17T02:00:00+00:00")
    assert ev is not None
    assert ev.severity is Severity.CRITICAL
    assert "open_commitments" in ev.dropped_required_fields
    assert ev.pre_manifest_id == "m1"
    assert ev.post_manifest_id == "m2"
    assert ev.detected_at == "2026-05-17T02:00:00+00:00"


def test_mutates_current_stage_triggers_warn() -> None:
    pre = _m(manifest_id="m1", current_stage="engineering")
    post = _m(manifest_id="m2", current_stage="qa")
    ev = detect_context_drift(pre, post)
    assert ev is not None
    assert ev.severity is Severity.WARN
    assert ev.dropped_required_fields == ()
    fields = [m.field for m in ev.mutated_required_fields]
    assert "current_stage" in fields


def test_drops_ground_truth_when_ref_emptied() -> None:
    pre = _m(manifest_id="m1")
    post = _m(
        manifest_id="m2",
        last_verified_ground_truth=LastVerifiedGroundTruth(
            ref="", as_of="2026-05-17T00:00:00+00:00"
        ),
    )
    ev = detect_context_drift(pre, post)
    assert ev is not None
    assert "last_verified_ground_truth" in ev.dropped_required_fields
    assert ev.severity is Severity.CRITICAL


def test_drops_ticket_ids_emits_critical() -> None:
    pre = _m(manifest_id="m1")
    # build_manifest rejects no inputs at type-level only — pass via empty tuple.
    post = _m(manifest_id="m2", ticket_ids=[])
    ev = detect_context_drift(pre, post)
    assert ev is not None
    assert "ticket_ids" in ev.dropped_required_fields


def test_session_mismatch_raises() -> None:
    pre = _m(manifest_id="m1")
    post = _m(manifest_id="m2", session_id="other")
    with pytest.raises(ValueError):
        detect_context_drift(pre, post)


def test_combined_drop_and_mutation_lists_both() -> None:
    pre = _m(
        manifest_id="m1",
        open_commitments=["one"],
        current_stage="engineering",
    )
    post = _m(
        manifest_id="m2",
        open_commitments=[],
        current_stage="qa",
    )
    ev = detect_context_drift(pre, post)
    assert ev is not None
    # drop dominates severity
    assert ev.severity is Severity.CRITICAL
    assert "open_commitments" in ev.dropped_required_fields
    # current_stage mutation is recorded
    fields = [m.field for m in ev.mutated_required_fields]
    assert "current_stage" in fields
