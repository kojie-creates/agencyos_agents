"""
WQ-PROOF-03 — tests for the READ-ONLY route-completeness report.

These tests prove the HONESTY PARTITION the design demands:
  - Layer A (gate sequence): static N, short-circuit-aware; gates after the
    terminal are reported `not_reached` (NOT skipped).
  - Layer B (conditions): data-driven M-of-M over the CALLER-SUPPLIED set;
    the denominator is the fixed literal "data_driven_per_decision", NEVER a
    static universal N.
  - The two verdicts are NEVER merged into a single "N/N gates" headline.
  - route_verdict == "complete" only when BOTH layers complete; every
    "incomplete" names its gap.

The roll-up reads an EnforcementDecision plus an event log exposing
get_events(trace_id=...). It never re-evaluates and never invokes the gate, so
the tests construct the already-produced artifacts directly and feed a fake
event log whose records carry the exact payload keys the real gate writes
(verified against enforcement_gate.py / condition_evaluator.py).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pytest

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementState,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionType,
    UnblockingCondition,
)
import runtime.proof.route_completeness as rc
from src.protocols.runtime.proof.route_completeness import (
    CANONICAL_GATE_SEQUENCE,
    CANONICAL_GATE_COUNT,
    CONDITION_DENOMINATOR_KIND,
    P5_PRE_GATE_TERMINAL,
    build_route_completeness,
)


# ---------------------------------------------------------------------------
# Test doubles — read-only event log mirroring the real ImmutableEventLog read
# contract (get_events(trace_id=...)) and the real EventRecord-ish shape the
# gate writes. These are NOT new production types — they only stand in for the
# log on the read side.
# ---------------------------------------------------------------------------

@dataclass
class _FakeEvent:
    event_type: str
    payload: dict
    trace_id: str
    sequence: int = 0
    timestamp: str = "2026-06-16T00:00:00+00:00"


class _FakeEventLog:
    def __init__(self, events):
        self._events = list(events)

    def get_events(self, trace_id=None, **_kw):
        if trace_id is None:
            return list(self._events)
        out = [e for e in self._events if e.trace_id == trace_id]
        out.sort(key=lambda e: (e.sequence, e.timestamp))
        return out


def _decision(
    *,
    decision_id="D-1",
    state,
    control_id="UCL-200",
    tier=ViolationTier.T2,
    resolution_type=ResolutionType.EXISTENCE,
    unblocking_conditions=(),
):
    return EnforcementDecision(
        decision_id=decision_id,
        enforcement_state=state,
        violation_id="V-1",
        control_id=control_id,
        tier=tier,
        resolution_type=resolution_type,
        unblocking_conditions=tuple(unblocking_conditions),
        exception_eligible=True,
        authority_required=None,
        temporal_context="2026-06-16T00:00:00+00:00",
    )


def _decision_event(decision, trace_id):
    return _FakeEvent(
        event_type="enforcement_decision",
        trace_id=trace_id,
        payload={
            "decision_id": decision.decision_id,
            "enforcement_state": decision.enforcement_state.value,
            "control_id": decision.control_id,
        },
    )


def _condition(cid, ctype=ConditionType.ATTESTATION_EXISTS):
    return UnblockingCondition(
        condition_id=cid,
        condition_type=ctype,
        parameters={},
        description=f"{ctype.value} {cid}",
    )


def _condition_event(cid, trace_id, *, satisfied, ctype=ConditionType.ATTESTATION_EXISTS, seq=0):
    return _FakeEvent(
        event_type="condition_evaluation",
        trace_id=trace_id,
        sequence=seq,
        payload={
            "condition_id": cid,
            "condition_type": ctype.value,
            "satisfied": satisfied,
            "reason": "ok" if satisfied else "unmet",
        },
    )


# ---------------------------------------------------------------------------
# REQ-PROOF-03-003 — gate N pinned to a named constant traceable to source.
# Drift test: parse the numbered gate declaration out of enforcement_gate.py's
# docstring and assert the constant matches it. A new/removed gate fails LOUD.
# ---------------------------------------------------------------------------

def test_gate_count_pinned_to_named_constant():
    assert CANONICAL_GATE_COUNT == len(CANONICAL_GATE_SEQUENCE)
    # The roll-up reports N from the constant, never a hand-count.
    rec = build_route_completeness(
        _decision(state=EnforcementState.BLOCKED_EXCEPTION, resolution_type=ResolutionType.AUTHORITY),
        _FakeEventLog([_decision_event(_decision(state=EnforcementState.BLOCKED_EXCEPTION), "enforcement-D-1")]),
    )
    assert rec.gate_denominator == CANONICAL_GATE_COUNT


def test_canonical_gate_sequence_matches_source_docstring_no_drift():
    """REQ-PROOF-03-003 drift detector — the constant tracks the gate source."""
    src = (
        rc.__file__  # locate the package, then read the governed source
    )
    import runtime.compliance.invariant.enforcement_gate as eg

    doc = eg.EnforcementGate.evaluate.__doc__ or ""
    module_doc = eg.__doc__ or ""
    text = module_doc + "\n" + doc

    # Extract the authoritative numbered gate declaration (lines like "1. ...").
    numbered = re.findall(r"^\s*(\d+)\.\s+(.+?)\s*$", text, flags=re.MULTILINE)
    # Keep the canonical 1..6 sequence (the EnforcementGate decision tree).
    gate_numbers = sorted({int(n) for n, _ in numbered if 1 <= int(n) <= CANONICAL_GATE_COUNT})

    assert gate_numbers == list(range(1, CANONICAL_GATE_COUNT + 1)), (
        f"enforcement_gate.py docstring declares gate numbers {gate_numbers}; "
        f"CANONICAL_GATE_SEQUENCE has {CANONICAL_GATE_COUNT}. Gate set drifted — "
        f"update CANONICAL_GATE_SEQUENCE and this test together."
    )
    # The terminal states the gates produce are a closed enum of exactly 5.
    assert len(list(EnforcementState)) == 5


# ---------------------------------------------------------------------------
# REQ-PROOF-03-004 — short-circuit: gates after the terminal are not_reached
# (correct-by-design), NOT reported as skipped.
# ---------------------------------------------------------------------------

def test_gate_route_short_circuit_downstream_not_reached():
    # AUTHORITY -> Gate 5 terminal. Gate 6 is downstream and must be not_reached.
    dec = _decision(state=EnforcementState.BLOCKED_EXCEPTION, resolution_type=ResolutionType.AUTHORITY)
    log = _FakeEventLog([_decision_event(dec, "enforcement-D-1")])
    rec = build_route_completeness(dec, log)

    by_id = {g.gate_id: g for g in rec.gate_route}
    # Predecessors reached/passed.
    assert by_id["GATE_1_ACTIVE_EXCEPTION"].outcome == "passed"
    assert by_id["GATE_3_T1"].outcome == "passed"
    assert by_id["GATE_4_STRUCTURAL"].outcome == "passed"
    # Terminal tripped.
    assert by_id["GATE_5_AUTHORITY"].outcome == "tripped"
    # Downstream not_reached — NOT "skipped".
    assert by_id["GATE_6_CONDITIONS"].outcome == "not_reached"
    assert by_id["GATE_6_CONDITIONS"].reached is False
    outcomes = {g.outcome for g in rec.gate_route}
    assert "skipped" not in outcomes
    assert rec.gate_completeness == "complete"


def test_gate1_terminal_all_downstream_not_reached():
    dec = _decision(state=EnforcementState.EXCEPTION_ACTIVE)
    log = _FakeEventLog([_decision_event(dec, "enforcement-D-1")])
    rec = build_route_completeness(dec, log)
    by_id = {g.gate_id: g for g in rec.gate_route}
    assert by_id["GATE_1_ACTIVE_EXCEPTION"].outcome == "tripped"
    assert all(
        by_id[gid].outcome == "not_reached"
        for gid in (
            "GATE_2_CONTROL_REGISTERED",
            "GATE_3_T1",
            "GATE_4_STRUCTURAL",
            "GATE_5_AUTHORITY",
            "GATE_6_CONDITIONS",
        )
    )
    assert rec.gate_completeness == "complete"


def test_blocked_hard_t1_vs_structural_disambiguation():
    t1 = _decision(state=EnforcementState.BLOCKED_HARD, tier=ViolationTier.T1, resolution_type=ResolutionType.EXISTENCE)
    struct = _decision(state=EnforcementState.BLOCKED_HARD, resolution_type=ResolutionType.STRUCTURAL)
    log_t1 = _FakeEventLog([_decision_event(t1, "enforcement-D-1")])
    log_s = _FakeEventLog([_decision_event(struct, "enforcement-D-1")])
    assert build_route_completeness(t1, log_t1).terminal_gate == "GATE_3_T1"
    assert build_route_completeness(struct, log_s).terminal_gate == "GATE_4_STRUCTURAL"


# ---------------------------------------------------------------------------
# REQ-PROOF-03-002 + REQ-PROOF-03-005 — TWO verdicts, never merged; condition
# denominator is the fixed literal, never a static N.
# ---------------------------------------------------------------------------

def test_two_verdicts_never_merged_into_single_NN():
    conds = (_condition("c1"), _condition("c2"))
    dec = _decision(
        state=EnforcementState.BLOCKED_WITH_PATH,
        unblocking_conditions=conds,
    )
    log = _FakeEventLog([
        _decision_event(dec, "enforcement-D-1"),
        _condition_event("c1", "enforcement-D-1", satisfied=True, seq=0),
        _condition_event("c2", "enforcement-D-1", satisfied=False, seq=1),
    ])
    rec = build_route_completeness(dec, log)

    # Two distinct verdict fields exist and are independent.
    assert rec.gate_completeness in ("complete", "incomplete")
    assert rec.condition_coverage_verdict in (
        "all_supplied_evaluated", "not_reached", "incomplete",
    )
    # No single merged "N/N gates" headline anywhere in the human label.
    assert "gates" not in rec.route_label.lower() or "of" not in rec.route_label.lower() or (
        # if "of" appears it is the condition M-of-M, never tied to "gates"
        "data_driven_per_decision" in rec.route_label
    )
    assert not re.search(r"\d+\s*/\s*\d+\s*gates", rec.route_label.lower())


def test_condition_denominator_is_fixed_literal_never_static_N():
    conds = (_condition("c1"), _condition("c2"), _condition("c3"))
    dec = _decision(state=EnforcementState.ALLOWED, unblocking_conditions=conds)
    log = _FakeEventLog([
        _decision_event(dec, "enforcement-D-1"),
        _condition_event("c1", "enforcement-D-1", satisfied=True, seq=0),
        _condition_event("c2", "enforcement-D-1", satisfied=True, seq=1),
        _condition_event("c3", "enforcement-D-1", satisfied=True, seq=2),
    ])
    rec = build_route_completeness(dec, log)
    assert rec.condition_denominator_kind == "data_driven_per_decision"
    assert rec.condition_denominator_kind == CONDITION_DENOMINATOR_KIND
    # The record exposes NO static universal condition N field.
    assert not hasattr(rec, "condition_denominator")
    assert not hasattr(rec, "condition_n")


def test_condition_coverage_M_of_M_all_supplied_evaluated():
    conds = (_condition("c1"), _condition("c2"))
    dec = _decision(state=EnforcementState.BLOCKED_WITH_PATH, unblocking_conditions=conds)
    log = _FakeEventLog([
        _decision_event(dec, "enforcement-D-1"),
        _condition_event("c1", "enforcement-D-1", satisfied=False, seq=0),
        _condition_event("c2", "enforcement-D-1", satisfied=False, seq=1),
    ])
    rec = build_route_completeness(dec, log)
    assert rec.condition_coverage_verdict == "all_supplied_evaluated"
    assert len(rec.condition_coverage) == 2
    assert all(c.evaluated for c in rec.condition_coverage)


# ---------------------------------------------------------------------------
# REQ-PROOF-03-006/009 — a supplied condition without a recorded result is an
# incomplete condition verdict that names the gap.
# ---------------------------------------------------------------------------

def test_supplied_condition_without_result_is_incomplete_named_gap():
    conds = (_condition("c1"), _condition("c2"))
    dec = _decision(state=EnforcementState.BLOCKED_WITH_PATH, unblocking_conditions=conds)
    log = _FakeEventLog([
        _decision_event(dec, "enforcement-D-1"),
        _condition_event("c1", "enforcement-D-1", satisfied=True, seq=0),
        # c2 has NO recorded result.
    ])
    rec = build_route_completeness(dec, log)
    assert rec.condition_coverage_verdict == "incomplete"
    assert "c2" in rec.condition_incompleteness_reason
    assert rec.route_verdict == "incomplete"
    assert "c2" in rec.route_label


# ---------------------------------------------------------------------------
# REQ-PROOF-03-007 — Gate 6 reached but condition_context absent (no conditions
# evaluated) -> condition verdict incomplete with named gap.
# ---------------------------------------------------------------------------

def test_gate6_reached_no_condition_context_is_incomplete():
    # BLOCKED_WITH_PATH with no supplied conditions and no condition events
    # == conditions were not evaluated because context was absent.
    dec = _decision(state=EnforcementState.BLOCKED_WITH_PATH, unblocking_conditions=())
    log = _FakeEventLog([_decision_event(dec, "enforcement-D-1")])
    rec = build_route_completeness(dec, log)
    assert rec.condition_coverage_verdict == "incomplete"
    assert "condition_context absent" in rec.condition_incompleteness_reason
    assert rec.route_verdict == "incomplete"


# ---------------------------------------------------------------------------
# REQ-PROOF-03-008 — route_verdict complete only when BOTH layers complete.
# ---------------------------------------------------------------------------

def test_route_complete_only_when_both_layers_complete():
    # Gate route complete (Gate 5 terminal) + condition layer not reached.
    dec = _decision(state=EnforcementState.BLOCKED_EXCEPTION, resolution_type=ResolutionType.AUTHORITY)
    log = _FakeEventLog([_decision_event(dec, "enforcement-D-1")])
    rec = build_route_completeness(dec, log)
    assert rec.gate_completeness == "complete"
    assert rec.condition_coverage_verdict == "not_reached"
    assert rec.route_verdict == "complete"
    assert "no condition layer reached" in rec.route_label


def test_route_complete_when_gate6_all_conditions_evaluated():
    conds = (_condition("c1"),)
    dec = _decision(state=EnforcementState.ALLOWED, unblocking_conditions=conds)
    log = _FakeEventLog([
        _decision_event(dec, "enforcement-D-1"),
        _condition_event("c1", "enforcement-D-1", satisfied=True, seq=0),
    ])
    rec = build_route_completeness(dec, log)
    assert rec.gate_completeness == "complete"
    assert rec.condition_coverage_verdict == "all_supplied_evaluated"
    assert rec.route_verdict == "complete"


def test_missing_decision_event_is_incomplete_not_complete():
    # REQ-PROOF-03-008: a missing enforcement_decision event must NOT default
    # to complete.
    dec = _decision(state=EnforcementState.BLOCKED_EXCEPTION, resolution_type=ResolutionType.AUTHORITY)
    log = _FakeEventLog([])  # no decision event recorded
    rec = build_route_completeness(dec, log)
    assert rec.gate_completeness == "incomplete"
    assert "missing" in rec.gate_incompleteness_reason
    assert rec.route_verdict == "incomplete"
    assert "missing" in rec.route_label


class _UnknownStateDecision:
    """Decision-like with a state outside the closed EnforcementState enum.

    Exercises the defensive None branch of _terminal_gate_index + the UNKNOWN
    terminal_gate path. The real gate can never emit this (closed enum), so it
    is unreachable via normal flow — tested directly to prove the fail-closed
    guard does NOT default to complete.
    """
    decision_id = "D-UNK"
    enforcement_state = type("FakeState", (), {"value": "made_up", "name": "MADE_UP"})()
    violation_id = "V"
    control_id = "UCL-200"
    tier = ViolationTier.T2
    resolution_type = ResolutionType.EXISTENCE
    unblocking_conditions = ()
    temporal_context = "2026-06-16T00:00:00+00:00"


def test_terminal_gate_index_returns_none_for_unknown_state():
    assert rc._terminal_gate_index(_UnknownStateDecision()) is None


def test_unknown_state_decision_yields_unknown_terminal_and_incomplete():
    dec = _UnknownStateDecision()
    log = _FakeEventLog([
        _FakeEvent(
            event_type="enforcement_decision",
            trace_id="enforcement-D-UNK",
            payload={"decision_id": "D-UNK", "enforcement_state": "made_up", "control_id": "UCL-200"},
        )
    ])
    rec = build_route_completeness(dec, log)
    assert rec.terminal_gate == "UNKNOWN"
    assert rec.gate_completeness == "incomplete"
    assert rec.route_verdict == "incomplete"


def test_gate6_zero_supplied_conditions_with_stray_events_is_complete():
    # BLOCKED_WITH_PATH, zero supplied conditions, but a condition event exists
    # on the trace -> conditions WERE evaluated path; vacuously all-supplied
    # (M==0) evaluated. Covers the non-incomplete zero-supplied branch.
    dec = _decision(state=EnforcementState.BLOCKED_WITH_PATH, unblocking_conditions=())
    log = _FakeEventLog([
        _decision_event(dec, "enforcement-D-1"),
        _condition_event("stray", "enforcement-D-1", satisfied=True, seq=0),
    ])
    rec = build_route_completeness(dec, log)
    assert rec.condition_coverage_verdict == "all_supplied_evaluated"
    assert rec.route_verdict == "complete"


def test_unrecognized_terminal_state_is_incomplete():
    # Force a terminal state that maps to no canonical gate by constructing a
    # decision then monkeypatching its mapping via a P5-free unknown path.
    # We simulate by using a state not handled in _terminal_gate_index: there
    # is none outside the enum, so we cover the None branch via a decision whose
    # state mapping returns None is impossible with the closed enum. Instead we
    # cover the explicit None-handling path through _build_gate_route directly.
    steps, verdict, reason = rc._build_gate_route(None)
    assert verdict == "incomplete"
    assert "did not map" in reason
    assert all(s.outcome == "not_reached" for s in steps)


# ---------------------------------------------------------------------------
# Pillar-5 pre-gate — terminates before Gate 1; all canonical gates not_reached
# but the route is still complete (ran in order to its defined terminal).
# ---------------------------------------------------------------------------

def test_p5_pre_gate_terminal_is_complete_all_gates_not_reached():
    dec = _decision(
        state=EnforcementState.BLOCKED_HARD,
        control_id="P5-TOPOLOGY_NOT_RESOLVED",
        tier=ViolationTier.T1,
        resolution_type=ResolutionType.EXISTENCE,
    )
    log = _FakeEventLog([_decision_event(dec, "enforcement-D-1")])
    rec = build_route_completeness(dec, log)
    assert rec.terminal_gate == P5_PRE_GATE_TERMINAL
    assert all(g.outcome == "not_reached" for g in rec.gate_route)
    assert rec.gate_completeness == "complete"
    assert rec.condition_coverage_verdict == "not_reached"
    assert rec.route_verdict == "complete"


def test_caller_bound_trace_id_is_resolved_via_full_scan():
    # When the gate logged under a caller-supplied trace_id (not the synthetic
    # enforcement-<id>), the roll-up still finds the decision event and the
    # condition events bound to that trace.
    conds = (_condition("c1"),)
    dec = _decision(state=EnforcementState.ALLOWED, unblocking_conditions=conds, decision_id="D-9")
    trace = "caller-trace-xyz"
    log = _FakeEventLog([
        _decision_event(dec, trace),
        _condition_event("c1", trace, satisfied=True, seq=0),
    ])
    rec = build_route_completeness(dec, log)
    assert rec.gate_completeness == "complete"
    assert rec.condition_coverage_verdict == "all_supplied_evaluated"
    assert rec.route_verdict == "complete"
