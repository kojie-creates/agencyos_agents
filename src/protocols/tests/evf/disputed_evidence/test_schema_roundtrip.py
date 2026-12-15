"""
DisputeRecord schema round-trip and validation — WQ-UNI-3356 REQ-3356-1.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.evf.disputed_evidence.schema import (
    DisputeRecord,
    DisputeReasonCategory,
    DisputeState,
    ResolutionOutcome,
    ResolutionRequired,
)


def _make(**overrides) -> DisputeRecord:
    base = dict(
        evidence_ref="ev-001",
        disputed_by="engineering",
        reason_text="Source URL 404s",
        reason_category=DisputeReasonCategory.SOURCE_UNRELIABLE,
        resolution_required=ResolutionRequired.EVIDENCE_REPLACEMENT,
        downstream_refs=("art-1", "art-2"),
    )
    base.update(overrides)
    return DisputeRecord.create(**base)


def test_create_assigns_dispute_id_and_opened_at() -> None:
    rec = _make()
    assert rec.dispute_id.startswith("dispute-")
    assert rec.opened_at  # ISO timestamp set
    assert rec.state is DisputeState.OPEN
    assert rec.resolved_at is None
    assert rec.resolution_outcome is None


def test_create_respects_explicit_ids() -> None:
    rec = _make(dispute_id="dispute-explicit", opened_at="2026-05-17T00:00:00+00:00")
    assert rec.dispute_id == "dispute-explicit"
    assert rec.opened_at == "2026-05-17T00:00:00+00:00"


@pytest.mark.parametrize(
    "kwargs,msg",
    [
        ({"evidence_ref": ""}, "evidence_ref"),
        ({"disputed_by": ""}, "disputed_by"),
        ({"reason_text": ""}, "reason_text"),
    ],
)
def test_create_rejects_blank_required_fields(kwargs, msg) -> None:
    with pytest.raises(ValueError, match=msg):
        _make(**kwargs)


def test_to_dict_and_from_dict_roundtrip() -> None:
    rec = _make()
    data = rec.to_dict()
    restored = DisputeRecord.from_dict(data)
    assert restored == rec


def test_to_json_and_from_json_roundtrip() -> None:
    rec = _make()
    raw = rec.to_json()
    restored = DisputeRecord.from_json(raw)
    assert restored == rec


def test_roundtrip_with_resolved_fields() -> None:
    rec = _make().with_state(
        DisputeState.RESOLVED_ACCEPTED,
        resolution_outcome=ResolutionOutcome.EVIDENCE_REPLACED,
    )
    restored = DisputeRecord.from_json(rec.to_json())
    assert restored == rec
    assert restored.resolved_at is not None
    assert restored.resolution_outcome is ResolutionOutcome.EVIDENCE_REPLACED


def test_with_state_non_terminal_clears_resolution_fields() -> None:
    rec = _make().with_state(DisputeState.UNDER_REVIEW)
    assert rec.state is DisputeState.UNDER_REVIEW
    assert rec.resolved_at is None
    assert rec.resolution_outcome is None


def test_from_dict_handles_missing_downstream_refs() -> None:
    rec = _make()
    data = rec.to_dict()
    data["downstream_refs"] = None
    restored = DisputeRecord.from_dict(data)
    assert restored.downstream_refs == ()


def test_from_dict_defaults_state_to_open() -> None:
    rec = _make()
    data = rec.to_dict()
    del data["state"]
    restored = DisputeRecord.from_dict(data)
    assert restored.state is DisputeState.OPEN


def test_downstream_refs_accepts_list() -> None:
    rec = _make(downstream_refs=["a", "b"])
    assert rec.downstream_refs == ("a", "b")
