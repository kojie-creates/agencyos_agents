"""WQ-ARCH-10 — witness verifier ↔ live ImmutableEventLog adapter.

Makes the ARCH-07 advisory witness wire produce REAL verdicts on the live
ImmutableEventLog. All tests run against a REAL ImmutableEventLog (no mocks).

Covers (REQ-ARCH10-001..006):
  * ImmutableEventLog.verify_chain(): clean -> [] ; tampered -> non-empty list;
    RETURNS (does NOT raise) even on tamper — distinct from audit_integrity.
  * verify_chain_independently(live_event_log): PASS on clean, BLOCK on tampered,
    end-to-end through the REAL verifier + REAL store.
  * registered-verifier path: a real EnforcementGate.evaluate() with the real
    witness registered emits a real witness verdict (PASS on a clean chain).
  * ARCH-07 invariants still hold: fail-soft, independence, advisory.

PROBE-FAIL-LOUD: assertions verify positive markers through independent paths
(read the witness JSONL back; recompute the chain). No hasattr/except escapes.
"""
from __future__ import annotations

import ast
import inspect
import json
from pathlib import Path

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
from src.protocols.runtime.state.integrity_breach_handler import (
    EventLogIntegrityError,
    get_breach_handler,
)
from src.protocols.runtime.substrate.schema import GateVerdict
from src.protocols.runtime.witness.bootstrap import (
    make_event_log_witness,
    register_event_log_witness,
)
from src.protocols.runtime.witness.verifier import verify_chain_independently


# --------------------------------------------------------------------------- #
# Fixtures — REAL ImmutableEventLog with crypto enabled (the chain has real
# entry hashes/signatures so tampering is detectable).
# --------------------------------------------------------------------------- #

@pytest.fixture
def real_log(tmp_path):
    return ImmutableEventLog(tmp_path / "events.jsonl", enable_crypto=True)


def _reset_breach() -> None:
    handler = get_breach_handler()
    if handler.is_breached():
        handler.reset(acknowledged_by="wq-arch-10-test")


@pytest.fixture(autouse=True)
def _clear_verifier_and_breach():
    """No verifier and no breach state leaks across tests."""
    set_witness_verifier(None)
    _reset_breach()
    try:
        yield
    finally:
        set_witness_verifier(None)
        _reset_breach()


def _append_two_real_events(log: ImmutableEventLog) -> None:
    log.append_event(
        trace_id="t-arch10",
        turn_number=0,
        sequence=0,
        event_type="governance.decision",
        payload={"a": 1},
        region="EU",
        jurisdiction="EU",
        ai_system_id="sys-arch10",
    )
    log.append_event(
        trace_id="t-arch10",
        turn_number=0,
        sequence=1,
        event_type="governance.decision",
        payload={"b": 2},
        region="EU",
        jurisdiction="EU",
        ai_system_id="sys-arch10",
    )


def _tamper_first_payload(log_path: Path) -> None:
    """Mutate a logged field on disk so the chain recompute fails."""
    lines = log_path.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[0])
    rec["payload"] = {"a": 999}  # mutate a hashed field
    lines[0] = json.dumps(rec)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _trace_ctx() -> ConditionContext:
    return ConditionContext(
        trace_id="t-arch10",
        turn_number=0,
        sequence=0,
        region="EU",
        jurisdiction="EU",
        topology_resolved=True,
    )


def _eval_blocked_hard(gate: EnforcementGate, event_log) -> object:
    return gate.evaluate(
        violation_id="viol-arch10",
        control_id="UCL-001",  # T1 -> BLOCKED_HARD
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        active_exception=False,
        event_log=event_log,
        condition_context=_trace_ctx(),
    )


# --------------------------------------------------------------------------- #
# REQ-ARCH10-001 — ImmutableEventLog.verify_chain()
# --------------------------------------------------------------------------- #

def test_verify_chain_clean_returns_empty_list(real_log):
    """A clean real chain -> [] (PASS shape)."""
    _append_two_real_events(real_log)
    result = real_log.verify_chain()
    assert result == [], f"clean chain must yield [], got {result!r}"


def test_verify_chain_tampered_returns_nonempty_list(real_log, tmp_path):
    """A tampered real chain -> non-empty list of failed sequence numbers."""
    _append_two_real_events(real_log)
    _tamper_first_payload(tmp_path / "events.jsonl")
    # Fresh instance to bypass the read cache and re-read tampered bytes.
    tampered = ImmutableEventLog(tmp_path / "events.jsonl", enable_crypto=True)

    result = tampered.verify_chain()

    assert result, f"tampered chain must yield a non-empty list, got {result!r}"
    assert 0 in result, f"tampered seq 0 must be listed, got {result!r}"


def test_verify_chain_does_not_raise_on_tamper(real_log, tmp_path):
    """verify_chain RETURNS on tamper (distinct from audit_integrity, which
    RAISES). Proven by asserting audit_integrity raises on the SAME tampered
    chain while verify_chain returns a list."""
    _append_two_real_events(real_log)
    _tamper_first_payload(tmp_path / "events.jsonl")
    tampered = ImmutableEventLog(tmp_path / "events.jsonl", enable_crypto=True)

    # verify_chain returns (no raise).
    returned = tampered.verify_chain()
    assert isinstance(returned, list) and returned

    # audit_integrity on the SAME tampered chain RAISES — confirms the two
    # methods are behaviourally distinct (verify_chain is the non-raising one).
    _reset_breach()
    fresh = ImmutableEventLog(tmp_path / "events.jsonl", enable_crypto=True)
    with pytest.raises(EventLogIntegrityError):
        fresh.audit_integrity()


# --------------------------------------------------------------------------- #
# REQ-ARCH10-002 — verify_chain_independently over the LIVE store
# --------------------------------------------------------------------------- #

def test_independent_verify_pass_on_clean_live_store(real_log):
    """verify_chain_independently(live_event_log) -> PASS on a clean chain,
    end-to-end through the REAL verifier + REAL store."""
    _append_two_real_events(real_log)
    verdict = verify_chain_independently(real_log)
    assert verdict.verdict == GateVerdict.PASS, verdict
    assert verdict.checks == (("chain_integrity", True),)


def test_independent_verify_block_on_tampered_live_store(real_log, tmp_path):
    """verify_chain_independently(live_event_log) -> BLOCK on a tampered chain,
    listing the mismatch in reasons."""
    _append_two_real_events(real_log)
    _tamper_first_payload(tmp_path / "events.jsonl")
    tampered = ImmutableEventLog(tmp_path / "events.jsonl", enable_crypto=True)

    verdict = verify_chain_independently(tampered)

    assert verdict.verdict == GateVerdict.BLOCK, verdict
    assert verdict.checks == (("chain_integrity", False),)
    assert verdict.reasons, "BLOCK must carry mismatch reasons"


# --------------------------------------------------------------------------- #
# REQ-ARCH10-002 — registered real verifier emits a REAL verdict on evaluate()
# (the property missing in ARCH-07).
# --------------------------------------------------------------------------- #

def test_registered_real_verifier_emits_pass_verdict_on_evaluate(
    real_log, tmp_path
):
    """The whole point of WQ-ARCH-10: register the REAL witness verifier, run a
    REAL EnforcementGate.evaluate() with an event_log, and assert a REAL witness
    verdict (PASS, clean chain) is emitted to the witness JSONL audit log."""
    register_event_log_witness(project_root=tmp_path)

    gate = EnforcementGate()
    decision = _eval_blocked_hard(gate, real_log)
    # Advisory: the enforcement decision is unchanged by the witness.
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD

    # PROBE-FAIL-LOUD: read the verdict back from the witness log (independent
    # path — not a captured-callback flag).
    witness_log = tmp_path / "runtime_state" / "witness_events.jsonl"
    lines = witness_log.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1, f"expected 1 witness verdict, got {len(lines)}"
    rec = json.loads(lines[0])
    assert rec["event_type"] == "witness.verdict"
    assert rec["verdict"] == GateVerdict.PASS.value
    assert ["chain_integrity", True] in rec["checks"]


# --------------------------------------------------------------------------- #
# REQ-ARCH10-003/004 — ARCH-07 invariants preserved
# --------------------------------------------------------------------------- #

def test_raising_verifier_does_not_break_evaluate(real_log):
    """Fail-soft: a verifier that raises must NOT break evaluate() — the
    enforcement decision is still produced."""
    def _boom(store):
        raise RuntimeError("witness exploded")

    set_witness_verifier(_boom)

    gate = EnforcementGate()
    decision = _eval_blocked_hard(gate, real_log)  # must not raise
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD


def test_verifier_module_does_not_import_enforcement_gate():
    """Independence: runtime.witness.verifier imports no enforcement_gate."""
    from src.protocols.runtime.witness import verifier as verifier_mod

    tree = ast.parse(inspect.getsource(verifier_mod))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    offending = [m for m in imported if "enforcement_gate" in m]
    assert offending == [], f"verifier must NOT import enforcement_gate; {offending}"


def test_evaluate_return_contract_unchanged_with_witness(real_log, tmp_path):
    """Advisory: registering the witness does not change evaluate()'s return
    contract — same decision shape as ARCH-07 produced without a witness."""
    register_event_log_witness(project_root=tmp_path)
    gate = EnforcementGate()
    with_witness = _eval_blocked_hard(gate, real_log)

    set_witness_verifier(None)
    log2 = ImmutableEventLog(tmp_path / "events2.jsonl", enable_crypto=True)
    without_witness = _eval_blocked_hard(EnforcementGate(), log2)

    assert with_witness.enforcement_state == without_witness.enforcement_state
    assert with_witness.tier == without_witness.tier
    assert with_witness.resolution_type == without_witness.resolution_type


def test_bootstrap_make_witness_is_independent_callable(real_log):
    """make_event_log_witness returns a callable usable directly with the live
    store (no gate dependency in the witness-side wiring path)."""
    witness = make_event_log_witness()
    _append_two_real_events(real_log)
    # Calling it does not raise on a clean chain.
    assert witness(real_log) is None
