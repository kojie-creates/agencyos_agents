"""
WQ-PROOF-03 — Route-Completeness Report (READ-ONLY)
====================================================
Internal read-side roll-up. Controlled disclosure — internal API only,
no publication surface (REQ-PROOF-03-010).

This module answers the public proof-surface demand #9:
    "Show route completeness — or label the route incomplete."

It does so HONESTLY by keeping TWO structurally distinct layers SEPARATE and
NEVER merging them into one fabricated "N/N" headline (REQ-PROOF-03-002):

  Layer A — the GATE SEQUENCE: a fixed, ordered, statically-coded decision
    tree (EnforcementGate._evaluate_impl). The canonical gate set is a STATIC
    closed set (the numbered gates 1..6 declared authoritatively in the
    enforcement_gate.py module docstring and the EnforcementGate docstring).
    "complete" here does NOT mean "all gates ran" — the tree SHORT-CIRCUITS at
    the first tripped gate. It means the route ran in defined order to its
    terminal with no predecessor skipped; gates downstream of the terminal are
    `not_reached` and that is correct-by-design (REQ-PROOF-03-004).

  Layer B — the UNBLOCKING CONDITIONS: DATA-DRIVEN per decision. Only Gate 6
    reaches ConditionEvaluator.evaluate_all, which iterates a CALLER-SUPPLIED
    tuple. There is NO static universal N. Per decision we prove only
    "M of M supplied conditions evaluated", with the denominator labeled the
    fixed literal "data_driven_per_decision" (REQ-PROOF-03-005).

This module reads ONLY existing artifacts — an EnforcementDecision plus the
ImmutableEventLog it logged to. It introduces no new gate, enum value, or
enforcement branch, and it never re-evaluates (REQ-PROOF-03-001).

It does not modify enforcement_gate.py, condition_evaluator.py,
compliance_violation_mapper.py, or ucl_criticality_registry.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementState,
    ResolutionType,
)

# ---------------------------------------------------------------------------
# Canonical gate set — the SINGLE NAMED CONSTANT pinned to the gate source.
#
# REQ-PROOF-03-003: the gate-route denominator MUST be derived from a single
# named constant traceable to the canonical gate set. NO hand-count at the
# call site. The drift-detecting test (test_route_completeness.py) parses the
# numbered gate declaration out of enforcement_gate.py's docstring and asserts
# this constant matches it, so any added/removed/reordered gate fails LOUD.
#
# Source of truth: the numbered decision tree declared authoritatively in
#   runtime/compliance/invariant/enforcement_gate.py
#     module docstring  (lines :11-18)   "1. .. 6. .."
#     EnforcementGate docstring (:466-472) "1. .. 6. .."
# These are the canonical gate slots a decision passes through, in order.
# ---------------------------------------------------------------------------

# Gate id -> the EnforcementState this gate produces when it is the terminal.
# Gate 2 (control_id-in-registry) produces NO decision when it trips — it
# raises UnknownControlError — so a returned EnforcementDecision implies Gate 2
# already passed. It is therefore a passable predecessor, never a terminal.
CANONICAL_GATE_SEQUENCE: tuple[tuple[str, str], ...] = (
    ("GATE_1_ACTIVE_EXCEPTION", "active_exception"),
    ("GATE_2_CONTROL_REGISTERED", "control_id_in_registry"),
    ("GATE_3_T1", "tier_t1"),
    ("GATE_4_STRUCTURAL", "resolution_structural"),
    ("GATE_5_AUTHORITY", "resolution_authority"),
    ("GATE_6_CONDITIONS", "t2_t3_existence_or_validity"),
)

# The static N for Layer A, derived from the named constant (NOT hand-counted).
CANONICAL_GATE_COUNT: int = len(CANONICAL_GATE_SEQUENCE)

# Fixed literal for Layer B — REQ-PROOF-03-005. NEVER a static N.
CONDITION_DENOMINATOR_KIND: str = "data_driven_per_decision"

# Terminal-before-Gate-1 marker for the Pillar-5 pre-gate path. A P5 pre-gate
# BLOCKED_HARD terminates BEFORE Gate 1 runs; in the canonical 6-gate sequence
# all six gates are therefore correctly `not_reached`. This is still a complete
# route (it ran in defined order to its defined terminal).
P5_PRE_GATE_TERMINAL: str = "P5_PRE_GATE"

_EVENT_ENFORCEMENT_DECISION = "enforcement_decision"
_EVENT_CONDITION_EVALUATION = "condition_evaluation"


# ---------------------------------------------------------------------------
# Read-only roll-up record shapes (no new enum; plain dataclasses)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GateStep:
    """One gate slot in the canonical ordered set, projected for this decision."""
    gate_id: str
    reached: bool
    outcome: str  # "passed" | "tripped" | "not_reached"


@dataclass(frozen=True)
class ConditionCoverage:
    """One supplied unblocking condition and whether it was evaluated + recorded."""
    condition_id: str
    condition_type: str
    evaluated: bool
    satisfied: bool
    reason: str


@dataclass(frozen=True)
class RouteCompletenessRecord:
    """Read-only projection — TWO separate verdicts, never merged into one N/N."""
    decision_id: str
    control_id: str
    terminal_state: str
    terminal_gate: str
    temporal_context: str

    # --- Layer A: gate sequence (static, short-circuit-aware) ---
    gate_route: tuple[GateStep, ...]
    gate_denominator: int            # == CANONICAL_GATE_COUNT (pinned constant)
    gate_completeness: str           # "complete" | "incomplete"
    gate_incompleteness_reason: Optional[str]

    # --- Layer B: unblocking conditions (data-driven; only populated if Gate 6 reached) ---
    condition_coverage: tuple[ConditionCoverage, ...]
    condition_denominator_kind: str  # FIXED literal "data_driven_per_decision"
    condition_coverage_verdict: str  # "all_supplied_evaluated" | "not_reached" | "incomplete"
    condition_incompleteness_reason: Optional[str]

    # --- Overall honesty verdict ---
    route_verdict: str               # "complete" | "incomplete"
    route_label: str


# ---------------------------------------------------------------------------
# Internal helpers — pure mapping over existing artifacts
# ---------------------------------------------------------------------------

def _is_p5_pre_gate(decision: EnforcementDecision) -> bool:
    """A Pillar-5 pre-gate decision uses a synthetic 'P5-' control_id."""
    return isinstance(decision.control_id, str) and decision.control_id.startswith("P5-")


def _terminal_gate_index(decision: EnforcementDecision) -> Optional[int]:
    """
    Map a returned EnforcementDecision to the index (0-based) of the canonical
    gate that produced it. Returns None if the terminal state is not a
    recognized EnforcementState mapping (→ gate layer incomplete).

    Disambiguation:
      EXCEPTION_ACTIVE   -> Gate 1
      BLOCKED_HARD       -> Gate 4 if resolution_type is STRUCTURAL else Gate 3 (T1)
      BLOCKED_EXCEPTION  -> Gate 5 (AUTHORITY)
      ALLOWED            -> Gate 6
      BLOCKED_WITH_PATH  -> Gate 6
    """
    state = decision.enforcement_state
    if state is EnforcementState.EXCEPTION_ACTIVE:
        return 0  # GATE_1
    if state is EnforcementState.BLOCKED_HARD:
        if decision.resolution_type is ResolutionType.STRUCTURAL:
            return 3  # GATE_4
        return 2  # GATE_3 (T1)
    if state is EnforcementState.BLOCKED_EXCEPTION:
        return 4  # GATE_5
    if state in (EnforcementState.ALLOWED, EnforcementState.BLOCKED_WITH_PATH):
        return 5  # GATE_6
    return None


def _build_gate_route(terminal_index: Optional[int]) -> tuple[tuple[GateStep, ...], str, Optional[str]]:
    """
    Build the ordered gate_route plus the gate-layer verdict.

    terminal_index is the 0-based index into CANONICAL_GATE_SEQUENCE of the gate
    that produced the terminal, or None when the terminal state is unrecognized.

    Short-circuit semantics (REQ-PROOF-03-004):
      gates BEFORE the terminal -> reached / "passed"
      the terminal gate         -> reached / "tripped"
      gates AFTER the terminal  -> NOT reached / "not_reached" (correct-by-design)
    """
    if terminal_index is None:
        # Terminal state is not a recognized EnforcementState mapping. We cannot
        # confirm which predecessor gates ran -> gate layer is INCOMPLETE.
        steps = tuple(
            GateStep(gate_id=gid, reached=False, outcome="not_reached")
            for gid, _ in CANONICAL_GATE_SEQUENCE
        )
        return (
            steps,
            "incomplete",
            "terminal state did not map to any canonical gate; "
            "predecessor gate reachability cannot be confirmed",
        )

    steps = []
    for idx, (gid, _) in enumerate(CANONICAL_GATE_SEQUENCE):
        if idx < terminal_index:
            steps.append(GateStep(gate_id=gid, reached=True, outcome="passed"))
        elif idx == terminal_index:
            steps.append(GateStep(gate_id=gid, reached=True, outcome="tripped"))
        else:
            steps.append(GateStep(gate_id=gid, reached=False, outcome="not_reached"))
    return tuple(steps), "complete", None


def _find_decision_event(decision: EnforcementDecision, event_log) -> tuple[Optional[object], str]:
    """
    Locate the enforcement_decision event for this decision in the event log.

    Returns (event_or_None, trace_id_used). The trace_id reconstruction mirrors
    EnforcementGate._log_enforcement_decision exactly: when no caller trace_id
    was bound the gate logs under "enforcement-<decision_id>".
    """
    # The decision does not itself carry the trace_id, so we try both the
    # default synthetic trace_id and a scan of all decision events by decision_id.
    synthetic = f"enforcement-{decision.decision_id}"
    for ev in event_log.get_events(trace_id=synthetic):
        if (
            ev.event_type == _EVENT_ENFORCEMENT_DECISION
            and ev.payload.get("decision_id") == decision.decision_id
        ):
            return ev, synthetic

    # Caller-bound trace: scan all enforcement_decision events for this decision_id.
    for ev in event_log.get_events():
        if (
            ev.event_type == _EVENT_ENFORCEMENT_DECISION
            and ev.payload.get("decision_id") == decision.decision_id
        ):
            return ev, ev.trace_id
    return None, synthetic


def _condition_events_for_trace(event_log, trace_id: str) -> list:
    """Read recorded condition_evaluation events for the decision's trace."""
    return [
        ev
        for ev in event_log.get_events(trace_id=trace_id)
        if ev.event_type == _EVENT_CONDITION_EVALUATION
    ]


# ---------------------------------------------------------------------------
# Public read API — consumed by WQ-PROOF-01
# ---------------------------------------------------------------------------

def build_route_completeness(
    decision: EnforcementDecision,
    event_log,
) -> RouteCompletenessRecord:
    """
    Build a READ-ONLY RouteCompletenessRecord for an already-produced decision.

    Reads only the EnforcementDecision and the ImmutableEventLog it logged to.
    Performs NO re-evaluation and invokes NO gate (REQ-PROOF-03-001).

    The record carries TWO separate verdicts (REQ-PROOF-03-002):
      - gate_completeness        (Layer A, static short-circuit-aware N)
      - condition_coverage_verdict (Layer B, data-driven M-of-M supplied)
    They are never merged into a single N/N number.
    """
    # ----- Layer A: gate sequence ----------------------------------------
    if _is_p5_pre_gate(decision):
        # P5 pre-gate terminated before Gate 1 ran. In the canonical 6-gate
        # set all gates are correctly not_reached; the route is complete (it
        # ran in defined order to its defined terminal).
        gate_route = tuple(
            GateStep(gate_id=gid, reached=False, outcome="not_reached")
            for gid, _ in CANONICAL_GATE_SEQUENCE
        )
        terminal_gate = P5_PRE_GATE_TERMINAL
        gate_completeness = "complete"
        gate_incompleteness_reason = None
    else:
        terminal_index = _terminal_gate_index(decision)
        gate_route, gate_completeness, gate_incompleteness_reason = _build_gate_route(
            terminal_index
        )
        if terminal_index is None:
            terminal_gate = "UNKNOWN"
        else:
            terminal_gate = CANONICAL_GATE_SEQUENCE[terminal_index][0]

    # Confirm the enforcement_decision event exists. A missing event means the
    # route's terminal cannot be corroborated from the log -> gate incomplete
    # (REQ-PROOF-03-008: never default to complete on a missing artifact).
    decision_event, trace_id = _find_decision_event(decision, event_log)
    if decision_event is None:
        gate_completeness = "incomplete"
        gate_incompleteness_reason = (
            f"enforcement_decision event missing for decision_id "
            f"{decision.decision_id!r}; terminal gate cannot be corroborated"
        )

    # ----- Layer B: unblocking conditions --------------------------------
    gate6_reached = decision.enforcement_state in (
        EnforcementState.ALLOWED,
        EnforcementState.BLOCKED_WITH_PATH,
    )

    condition_coverage: tuple[ConditionCoverage, ...] = ()
    condition_incompleteness_reason: Optional[str] = None

    if not gate6_reached:
        # Condition layer not reached -> trivially complete-by-not-reached.
        condition_coverage_verdict = "not_reached"
    else:
        supplied = tuple(decision.unblocking_conditions)
        cond_events = _condition_events_for_trace(event_log, trace_id)
        # Index recorded results by condition_id.
        recorded: dict[str, object] = {}
        for ev in cond_events:
            cid = ev.payload.get("condition_id")
            if cid is not None and cid not in recorded:
                recorded[cid] = ev

        coverage_list = []
        unmatched: list[str] = []
        for cond in supplied:
            ev = recorded.get(cond.condition_id)
            if ev is None:
                coverage_list.append(
                    ConditionCoverage(
                        condition_id=cond.condition_id,
                        condition_type=cond.condition_type.value,
                        evaluated=False,
                        satisfied=False,
                        reason="no recorded condition_evaluation result",
                    )
                )
                unmatched.append(cond.condition_id)
            else:
                coverage_list.append(
                    ConditionCoverage(
                        condition_id=cond.condition_id,
                        condition_type=ev.payload.get("condition_type", cond.condition_type.value),
                        evaluated=True,
                        satisfied=bool(ev.payload.get("satisfied", False)),
                        reason=str(ev.payload.get("reason", "")),
                    )
                )
        condition_coverage = tuple(coverage_list)

        if not supplied:
            # Gate 6 reached with zero supplied conditions (BLOCKED_WITH_PATH
            # because condition_context absent or no conditions). M of M with
            # M==0 is vacuously exhaustive over the supplied set, BUT when the
            # state is BLOCKED_WITH_PATH and no condition was evaluated because
            # context was absent, REQ-PROOF-03-007 requires "incomplete" with a
            # named gap. We distinguish: ALLOWED can never occur with zero
            # supplied conditions; BLOCKED_WITH_PATH with zero conditions and
            # zero recorded events == conditions were NOT evaluated.
            if decision.enforcement_state is EnforcementState.BLOCKED_WITH_PATH and not cond_events:
                condition_coverage_verdict = "incomplete"
                condition_incompleteness_reason = (
                    "Gate 6 reached but no unblocking conditions were evaluated "
                    "(condition_context absent); coverage cannot be asserted"
                )
            else:
                condition_coverage_verdict = "all_supplied_evaluated"
        elif unmatched:
            condition_coverage_verdict = "incomplete"
            condition_incompleteness_reason = (
                "supplied conditions without a recorded evaluation result: "
                + ", ".join(repr(c) for c in unmatched)
            )
        else:
            condition_coverage_verdict = "all_supplied_evaluated"

    # ----- Overall honesty verdict ---------------------------------------
    gate_ok = gate_completeness == "complete"
    cond_ok = condition_coverage_verdict in ("all_supplied_evaluated", "not_reached")

    if gate_ok and cond_ok:
        route_verdict = "complete"
        if condition_coverage_verdict == "not_reached":
            route_label = (
                f"complete: gate route ran in order to {terminal_gate}; "
                f"no condition layer reached"
            )
        else:
            route_label = (
                f"complete: gate route ran in order to {terminal_gate}; "
                f"{len(condition_coverage)} of {len(condition_coverage)} supplied "
                f"conditions evaluated (denominator {CONDITION_DENOMINATOR_KIND})"
            )
    else:
        route_verdict = "incomplete"
        gap = gate_incompleteness_reason if not gate_ok else condition_incompleteness_reason
        route_label = f"incomplete: {gap}"

    return RouteCompletenessRecord(
        decision_id=decision.decision_id,
        control_id=decision.control_id,
        terminal_state=decision.enforcement_state.value,
        terminal_gate=terminal_gate,
        temporal_context=decision.temporal_context,
        gate_route=gate_route,
        gate_denominator=CANONICAL_GATE_COUNT,
        gate_completeness=gate_completeness,
        gate_incompleteness_reason=gate_incompleteness_reason,
        condition_coverage=condition_coverage,
        condition_denominator_kind=CONDITION_DENOMINATOR_KIND,
        condition_coverage_verdict=condition_coverage_verdict,
        condition_incompleteness_reason=condition_incompleteness_reason,
        route_verdict=route_verdict,
        route_label=route_label,
    )
