"""WQ-ARCH-07 — advisory witness verifier on the evaluate() return path.

Verifies (non-demo path, real evaluate() + real ImmutableEventLog):
  REQ-ARCH07-002: a real evaluate() with an event_log + a registered witness
    verifier fires the verifier with the store/log (single chokepoint inside
    _log_enforcement_decision covers all decision branches).
  REQ-ARCH07-003: a verifier that RAISES does NOT break evaluate() — the
    EnforcementDecision is returned intact (fire-and-forget / fail-soft).
  REQ-ARCH07-004: ADVISORY — evaluate()'s return value is identical with vs
    without the witness registered (contract unchanged).
  REQ-ARCH07-001: set_witness_verifier registers/clears the hook (default None
    = no-op, no error).
  REQ-ARCH07-002 (None-guard): no verifier registered / no event_log => no-op.
  Independence (REQ-ARCH01-006): runtime.witness.verifier does NOT import
    enforcement_gate.
  End-to-end: the real ARCH-01 verify_chain_independently + emit_witness_verdict
    path runs over the just-logged chain and emits a witness.verdict JSONL line.

These drive the real gate decision tree (no mock of evaluate()).
"""
from __future__ import annotations

import json

import pytest

from src.protocols.runtime.compliance.invariant import enforcement_gate as eg
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    ResolutionType,
    set_witness_verifier,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionContext
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


def _trace_ctx():
    """A ConditionContext carrying the trace + region/jurisdiction binding that
    WQ-UNI-204's fail-closed append_event requires — without it the decision log
    write is rejected and the witness chokepoint is never reached."""
    return ConditionContext(
        trace_id="trace-arch07",
        turn_number=0,
        sequence=0,
        region="EU",
        jurisdiction="EU",
        # Skip the Pillar 5 topology pre-gate (WQ-UNI-288) so flow reaches the
        # normal decision tree -> _log_enforcement_decision -> witness chokepoint.
        topology_resolved=True,
    )


@pytest.fixture
def event_log(tmp_path):
    """A real ImmutableEventLog backed by a temp file (crypto disabled for speed)."""
    return ImmutableEventLog(tmp_path / "events.jsonl", enable_crypto=False)


@pytest.fixture(autouse=True)
def _clear_verifier():
    """Ensure no verifier leaks across tests."""
    set_witness_verifier(None)
    try:
        yield
    finally:
        set_witness_verifier(None)


def _eval_blocked_hard(gate, event_log=None):
    return gate.evaluate(
        violation_id="viol-bh",
        control_id="UCL-001",  # T1 -> BLOCKED_HARD
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        active_exception=False,
        event_log=event_log,
        condition_context=_trace_ctx() if event_log is not None else None,
    )


# --- REQ-ARCH07-001: registration seam -------------------------------------

def test_set_and_clear_verifier_round_trip():
    """REQ-ARCH07-001: register then clear the hook (mirrors the publisher seam)."""
    sentinel = lambda store: None
    set_witness_verifier(sentinel)
    assert eg._witness_verifier is sentinel
    set_witness_verifier(None)
    assert eg._witness_verifier is None


# --- REQ-ARCH07-002: verifier fires with the store -------------------------

def test_verifier_fires_with_the_event_log_store(event_log):
    """REQ-ARCH07-002: evaluate() with an event_log + registered verifier calls
    the verifier with the SAME store the decision was logged to."""
    seen: list = []
    set_witness_verifier(lambda store: seen.append(store))

    gate = EnforcementGate()
    decision = _eval_blocked_hard(gate, event_log)

    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    # PROBE-FAIL-LOUD: the verifier must have been invoked with the real store.
    assert len(seen) == 1, f"verifier fired {len(seen)} times, expected 1"
    assert seen[0] is event_log


# --- REQ-ARCH07-003: fail-soft (a raising verifier must not break evaluate) -

def test_raising_verifier_does_not_break_evaluate(event_log):
    """REQ-ARCH07-003: a verifier that RAISES must not break or alter the
    enforcement decision."""
    def _boom(store):
        raise RuntimeError("witness down")

    set_witness_verifier(_boom)

    gate = EnforcementGate()
    # Must NOT raise:
    decision = _eval_blocked_hard(gate, event_log)

    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "viol-bh"
    assert decision.control_id == "UCL-001"


# --- REQ-ARCH07-004: advisory — return identical with/without witness -------

def test_return_contract_identical_with_and_without_verifier(event_log, tmp_path):
    """REQ-ARCH07-004: evaluate()'s return value is identical whether or not a
    witness is registered (advisory — no contract change). decision_id and the
    clock are pinned so the two decisions are fully field-comparable (otherwise
    only the wall-clock temporal_context/arbiter timestamp differs)."""
    from datetime import datetime, timezone

    gate = EnforcementGate()
    fixed_now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def _eval(log):
        return gate.evaluate(
            violation_id="viol-bh",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=False,
            event_log=log,
            condition_context=_trace_ctx(),
            now_fn=lambda: fixed_now,
            decision_id_fn=lambda: "fixed-decision-id",
        )

    # without witness
    set_witness_verifier(None)
    log_a = ImmutableEventLog(tmp_path / "a.jsonl", enable_crypto=False)
    without = _eval(log_a)

    # with witness (a no-op verifier)
    set_witness_verifier(lambda store: None)
    log_b = ImmutableEventLog(tmp_path / "b.jsonl", enable_crypto=False)
    with_witness = _eval(log_b)

    # Normalize the two independently-timestamped fields (temporal_context and the
    # arbiter's own checked_at wall-clock) which vary by microseconds run-to-run
    # and have nothing to do with the witness; compare everything else field-wise.
    from dataclasses import replace

    def _norm(d):
        return replace(d, temporal_context="<t>", arbiter_verdict=None)

    assert _norm(without) == _norm(with_witness), (
        "advisory verifier must not alter the decision"
    )


# --- REQ-ARCH07-002: None-guard (no-op) ------------------------------------

def test_no_verifier_registered_is_noop(event_log):
    """REQ-ARCH07-001/002: with verifier cleared, evaluate() runs, no error."""
    set_witness_verifier(None)
    gate = EnforcementGate()
    decision = _eval_blocked_hard(gate, event_log)
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert eg._witness_verifier is None


def test_no_event_log_is_noop():
    """REQ-ARCH07-002: a registered verifier with NO event_log never fires
    (None-guard inside _witness_decision)."""
    fired: list = []
    set_witness_verifier(lambda store: fired.append(store))
    gate = EnforcementGate()
    decision = _eval_blocked_hard(gate, event_log=None)  # no log -> no chain
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert fired == [], "verifier must not fire when event_log is None"


def test_witness_decision_helper_none_guard_direct():
    """REQ-ARCH07-002: direct unit test of the helper's two None-guard arms."""
    fired: list = []
    # verifier None -> no-op even with a truthy store
    set_witness_verifier(None)
    eg._witness_decision(object())
    # store None -> no-op even with a verifier
    set_witness_verifier(lambda store: fired.append(store))
    eg._witness_decision(None)
    assert fired == []


# --- Independence (REQ-ARCH01-006) -----------------------------------------

def test_verifier_module_does_not_import_enforcement_gate():
    """REQ-ARCH01-006: the witness verifier must NOT import enforcement_gate.
    Static import-graph check on the verifier module source."""
    import ast
    import inspect
    import runtime.witness.verifier as verifier_mod

    src = inspect.getsource(verifier_mod)
    tree = ast.parse(src)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported.add(node.module)
    offending = [m for m in imported if "enforcement_gate" in m]
    assert offending == [], f"verifier must NOT import enforcement_gate; got {offending}"


# --- End-to-end: real ARCH-01 verdict path over the logged chain -----------

class _ChainAdapter:
    """Adapts an ImmutableEventLog to the verify_chain() contract that
    verify_chain_independently(store) expects (ARCH-01 store protocol).

    Independently re-derives chain integrity from the log's own records via the
    shared chain_verifier.verify_chain (the SHA-256 recompute), returning the
    list of mismatched event_ids — exactly the store-protocol shape ARCH-01's
    verify_chain_independently consumes. Does NOT re-run the gate/author."""

    def __init__(self, log):
        self._log = log

    def verify_chain(self):
        from dataclasses import asdict
        from src.protocols.runtime.state.chain_verifier import verify_chain as _recompute

        records = [asdict(r) for r in self._log.get_events()]
        ok, failures_by_seq = _recompute(records)
        if ok:
            return []
        # Map failing sequences back to event_ids for the verdict reasons.
        return [
            records[seq].get("event_id", f"<seq-{seq}>")
            for seq in failures_by_seq
            if seq < len(records)
        ]


def test_real_verify_chain_path_emits_witness_verdict(event_log, tmp_path):
    """End-to-end: registering the REAL ARCH-01 verify_chain_independently +
    emit_witness_verdict (via a store adapter) emits a witness.verdict JSONL
    line over the chain evaluate() just wrote. Proves a verdict path ran."""
    from src.protocols.runtime.witness.verifier import (
        verify_chain_independently,
        emit_witness_verdict,
    )

    emitted: list = []

    def _witness(store):
        verdict = verify_chain_independently(_ChainAdapter(store))
        event_id = emit_witness_verdict(verdict, project_root=tmp_path)
        emitted.append((verdict, event_id))

    set_witness_verifier(_witness)

    gate = EnforcementGate()
    decision = _eval_blocked_hard(gate, event_log)
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD

    # PROBE-FAIL-LOUD: a verdict was produced and emitted to the witness log.
    assert len(emitted) == 1, f"expected 1 emitted verdict, got {len(emitted)}"
    witness_log = tmp_path / "runtime_state" / "witness_events.jsonl"
    lines = witness_log.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert rec["event_type"] == "witness.verdict"
