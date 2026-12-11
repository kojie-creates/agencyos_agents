"""
DisputeStore behaviour — WQ-UNI-3356 REQ-3356-1 / REQ-3356-2.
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
from src.protocols.runtime.evf.disputed_evidence.store import DisputeNotFoundError, DisputeStore
from src.protocols.runtime.evf.disputed_evidence.workflow import IllegalDisputeTransitionError


def _make(**kwargs) -> DisputeRecord:
    return DisputeRecord.create(
        evidence_ref=kwargs.get("evidence_ref", "ev-001"),
        disputed_by="engineering",
        reason_text="bad",
        reason_category=DisputeReasonCategory.OTHER,
        resolution_required=ResolutionRequired.HUMAN_REVIEW,
    )


def test_add_and_get() -> None:
    store = DisputeStore()
    rec = _make()
    store.add(rec)
    assert store.get(rec.dispute_id) is rec


def test_get_missing_raises_dispute_not_found() -> None:
    store = DisputeStore()
    with pytest.raises(DisputeNotFoundError):
        store.get("nope")


def test_add_duplicate_raises_value_error() -> None:
    store = DisputeStore()
    rec = _make()
    store.add(rec)
    with pytest.raises(ValueError, match="already exists"):
        store.add(rec)


def test_list_and_list_for_evidence() -> None:
    store = DisputeStore()
    a = _make(evidence_ref="ev-A")
    b = _make(evidence_ref="ev-B")
    store.add(a)
    store.add(b)
    assert {r.dispute_id for r in store.list()} == {a.dispute_id, b.dispute_id}
    assert [r.dispute_id for r in store.list_for_evidence("ev-A")] == [a.dispute_id]


def test_active_evidence_refs_excludes_terminal() -> None:
    store = DisputeStore()
    open_rec = _make(evidence_ref="ev-open")
    closed_rec = _make(evidence_ref="ev-closed")
    store.add(open_rec)
    store.add(closed_rec)
    store.transition(closed_rec.dispute_id, DisputeState.WITHDRAWN)
    active = store.active_evidence_refs()
    assert "ev-open" in active
    assert "ev-closed" not in active


def test_transition_legal_path_to_terminal_sets_resolution_fields() -> None:
    store = DisputeStore()
    rec = _make()
    store.add(rec)
    store.transition(rec.dispute_id, DisputeState.UNDER_REVIEW)
    updated = store.transition(
        rec.dispute_id,
        DisputeState.RESOLVED_ACCEPTED,
        resolution_outcome=ResolutionOutcome.EVIDENCE_REPLACED,
    )
    assert updated.state is DisputeState.RESOLVED_ACCEPTED
    assert updated.resolved_at is not None
    assert updated.resolution_outcome is ResolutionOutcome.EVIDENCE_REPLACED


def test_transition_illegal_raises() -> None:
    store = DisputeStore()
    rec = _make()
    store.add(rec)
    with pytest.raises(IllegalDisputeTransitionError):
        store.transition(rec.dispute_id, DisputeState.RESOLVED_ACCEPTED)


def test_bulk_load() -> None:
    store = DisputeStore()
    a = _make(evidence_ref="ev-A")
    b = _make(evidence_ref="ev-B")
    store.bulk_load([a, b])
    assert len(store.list()) == 2
