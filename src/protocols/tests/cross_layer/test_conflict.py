"""Conflict envelope tests (WQ-UNI-3274 §6).

Both sides preserved; quarantine state reachable; never silently drop.
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.cross_layer.conflict import (
    ConflictClass,
    ConflictEnvelope,
    QuarantineState,
)


def test_both_sides_preserved_default():
    c = ConflictEnvelope(
        conflict_id="c1",
        correlation_id="corr-1",
        conflict_class=ConflictClass.SAME_LAYER_DIFFERENT_EMITTERS,
        side_a_envelope_id="env-a",
        side_b_envelope_id="env-b",
        quarantine_state=QuarantineState.PENDING_REVIEW,
        side_a_quarantined=True,
        side_b_quarantined=True,
    )
    assert c.both_sides_preserved is True
    assert c.side_a_envelope_id == "env-a"
    assert c.side_b_envelope_id == "env-b"


def test_quarantine_state_reachable():
    for state in QuarantineState:
        c = ConflictEnvelope(
            conflict_id="c",
            correlation_id="corr",
            conflict_class=ConflictClass.SIGNATURE_MISMATCH,
            side_a_envelope_id="a",
            side_b_envelope_id="b",
            quarantine_state=state,
            side_a_quarantined=True,
            side_b_quarantined=False,
            cause="signature_invalid",
        )
        assert c.quarantine_state == state


def test_distinct_sides_required():
    with pytest.raises(ValueError, match="distinct envelopes"):
        ConflictEnvelope(
            conflict_id="c",
            correlation_id="corr",
            conflict_class=ConflictClass.SAME_LAYER_DIFFERENT_EMITTERS,
            side_a_envelope_id="same",
            side_b_envelope_id="same",
            quarantine_state=QuarantineState.NONE,
            side_a_quarantined=False,
            side_b_quarantined=False,
        )


def test_missing_ids_raise():
    with pytest.raises(ValueError, match="conflict_id"):
        ConflictEnvelope(
            conflict_id="",
            correlation_id="corr",
            conflict_class=ConflictClass.SAME_LAYER_DIFFERENT_EMITTERS,
            side_a_envelope_id="a",
            side_b_envelope_id="b",
            quarantine_state=QuarantineState.NONE,
            side_a_quarantined=False,
            side_b_quarantined=False,
        )
    with pytest.raises(ValueError, match="both sides"):
        ConflictEnvelope(
            conflict_id="c",
            correlation_id="corr",
            conflict_class=ConflictClass.SAME_LAYER_DIFFERENT_EMITTERS,
            side_a_envelope_id="a",
            side_b_envelope_id="",
            quarantine_state=QuarantineState.NONE,
            side_a_quarantined=False,
            side_b_quarantined=False,
        )


def test_last_writer_wins_permits_loser():
    c = ConflictEnvelope(
        conflict_id="c",
        correlation_id="corr",
        conflict_class=ConflictClass.SAME_LAYER_SAME_EMITTER_SAME_TIMESTAMP,
        side_a_envelope_id="a",
        side_b_envelope_id="b",
        quarantine_state=QuarantineState.RETAINED_FOR_AUDIT,
        side_a_quarantined=False,
        side_b_quarantined=False,
        resolution_loser_id="a",
        resolution_winner_id="b",
    )
    assert c.resolution_loser_id == "a"
    assert c.both_sides_preserved is True


def test_non_lww_class_forbids_loser_declaration():
    with pytest.raises(ValueError, match="only last-writer-wins"):
        ConflictEnvelope(
            conflict_id="c",
            correlation_id="corr",
            conflict_class=ConflictClass.CROSS_LAYER_UPPER_DISAGREES,
            side_a_envelope_id="a",
            side_b_envelope_id="b",
            quarantine_state=QuarantineState.NONE,
            side_a_quarantined=False,
            side_b_quarantined=False,
            resolution_loser_id="a",
        )


def test_all_conflict_classes_constructable():
    for klass in ConflictClass:
        loser = "a" if klass == ConflictClass.SAME_LAYER_SAME_EMITTER_SAME_TIMESTAMP else None
        c = ConflictEnvelope(
            conflict_id="c",
            correlation_id="corr",
            conflict_class=klass,
            side_a_envelope_id="a",
            side_b_envelope_id="b",
            quarantine_state=QuarantineState.HELD,
            side_a_quarantined=True,
            side_b_quarantined=True,
            resolution_loser_id=loser,
        )
        assert c.conflict_class == klass
