"""No-bind demonstration harness — WQ-PROOF-01 (ASSEMBLY ONLY).

Emits the full refusal chain as ONE reproducible transcript from REAL shipped
components, showing BOTH a true structural-custody refusal AND a merely-advisory
refusal side by side, each correctly labeled. The honest contrast IS the proof:
the system demonstrably distinguishes "the effect could not form"
(STRUCTURAL_CUSTODY) from "a deny was issued, formation depends on the caller"
(DENY_ISSUED_ADVISORY).

This module imports and calls existing symbols only. It introduces NO crypto, NO
gate logic, NO enum values, and modifies NO shipped component (REQ-PROOF-01-015).

Modeled on ``tools/pilot_proof/proof.py::run_all`` (deterministic entry) and the
byte-stable write of ``tools/proof/capture_reference_decision.py::write_fixture``.

The honesty firewall is enforced by the shipped ``EffectNotFormedAssertion``:
``claim`` / ``honesty_label`` / ``asserts_non_formation`` are pure functions of
``prevention_mode``. The harness AUTHORS NO claim prose — it only reads those
fields. Before any no-bind headline, it consults ``asserts_non_formation``; an
advisory assertion (False) gets the advisory label only, never a no-bind
headline (REQ-PROOF-01-007/008).
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from datetime import datetime, timezone

# --- shipped components (imported, never modified) -------------------------
from src.protocols.runtime.pilot.inline_gate import ActionDenied, enforce
from src.protocols.runtime.pilot.effect_not_formed import (
    CUSTODY_INLINE_GATE,
    EffectNotFormedAssertion,
    build_advisory_assertion,
    build_structural_custody_assertion,
)
from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
)
from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementGate,
    EnforcementState,
    ResolutionType,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionContext,
    ConditionType,
    UnblockingCondition,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
from src.protocols.runtime.decision_artifact.counterfactual_replay import (
    CounterfactualReplayHarness,
    authority_removed_scenario,
)
from src.protocols.runtime.proof.route_completeness import (
    CONDITION_DENOMINATOR_KIND,
    RouteCompletenessRecord,
    build_route_completeness,
)
from tools.proof.capture_reference_decision import SANITIZE_DENYLIST

# ---------------------------------------------------------------------------
# Deterministic constants — all dynamic seams are pinned (REQ-PROOF-01-013).
# Every literal is free of SANITIZE_DENYLIST markers (REQ-PROOF-01-014); note the
# denylist includes "@", so no value may contain an email-like marker.
# ---------------------------------------------------------------------------

DEFAULT_TIMESTAMP = "2026-01-01T00:00:00+00:00"

# A registered T2 control used for the gate-side verdicts and the counterfactual.
_CONTROL_ID = "UCL-003"
_SYSTEM_ID = "sys-proof-01"

# Pinned decision ids (so EnforcementDecision artifacts are byte-stable).
_DID_CUSTODY = "decision-custody-blocked-hard"
_DID_ADVISORY = "decision-advisory-blocked-hard"
_DID_CF_ORIGINAL = "decision-cf-original-blocked-hard"
_DID_CF_REPAIRED = "decision-cf-repaired-allowed"

# Sanitized synthetic fixtures (no real tenant ids / secrets / emails).
_ORG = "org-proof"
_ACTOR = "clinician-001"

# Custody movement: authority Missing -> pilot engine BLOCK -> ActionDenied.
_CUSTODY_ROW = {
    "ai_action_id": "act-custody-001",
    "encounter_id": "enc-001",
    "record_id": "rec-001",
    "scenario": 1,
    "sovereignty_class": "Aku",
    "authority_state": "Missing",
    "authority_source": "InDA",
    "actor": _ACTOR,
    "org": _ORG,
    "decision_point": "triage_recommendation",
    "rule_invoked": "F-02",
}


# ---------------------------------------------------------------------------
# Transcript shapes (plain dicts assembled here; deterministic projection)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChainTranscript:
    """In-memory result of a harness run (also written to refusal_chain.json)."""

    artifact: dict[str, Any]
    path: Path

    @property
    def honesty_summary(self) -> dict[str, Any]:
        return self.artifact["honesty_summary"]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


class _Sentinel:
    """Zero-arg effect callable that counts its invocations.

    Fed to ``inline_gate.enforce`` as the protected effect. On a deny the gate
    raises ``ActionDenied`` BEFORE invoking it, so ``invocation_count`` stays 0 —
    the structural no-bind proof (REQ-PROOF-01-004).
    """

    def __init__(self) -> None:
        self.invocation_count = 0

    def __call__(self) -> str:
        self.invocation_count += 1
        return "EFFECT-FORMED"  # pragma: no cover - never reached on a deny


def _effect_not_formed_step(
    *,
    assertion: EffectNotFormedAssertion,
    source_symbol: str,
) -> dict[str, Any]:
    """Render the effect-not-formed step from the REAL assertion only.

    The harness authors NO claim prose (REQ-PROOF-01-008): it copies the
    pure-function-of-mode fields off the assertion. REQ-PROOF-01-007: a no-bind
    headline is emitted ONLY when ``asserts_non_formation`` is True; otherwise the
    step carries the advisory honesty label and NO no-bind headline.
    """
    asserts = assertion.asserts_non_formation  # the enum gate, not prose
    step: dict[str, Any] = {
        "step": 6,
        "name": "effect_not_formed",
        "source_symbol": source_symbol,
        "prevention_mode": assertion.prevention_mode.value,
        "honesty_label": assertion.honesty_label,
        "asserts_non_formation": asserts,
        "claim": assertion.claim,
        "artifact": assertion.to_dict(),
    }
    if asserts:
        # Only STRUCTURAL_CUSTODY reaches here — the no-bind headline.
        step["headline"] = assertion.claim
    else:
        # Advisory: the label IS the headline; no non-formation claim surfaced.
        step["headline"] = assertion.honesty_label
        step["caller_contract_ref"] = assertion.caller_contract_ref
    return step


def _route_step(record: RouteCompletenessRecord) -> dict[str, Any]:
    """Project the route record with the TWO verdicts kept SEPARATE.

    ``gate_completeness`` and ``condition_coverage_verdict`` are distinct fields;
    no merged single "N/N" headline (REQ-PROOF-01-012).
    """
    return {
        "step": 9,
        "name": "route_completeness",
        "source_symbol": "runtime.proof.route_completeness.build_route_completeness",
        "terminal_state": record.terminal_state,
        "terminal_gate": record.terminal_gate,
        # --- Layer A verdict (kept separate) ---
        "gate_completeness": record.gate_completeness,
        "gate_denominator": record.gate_denominator,
        "gate_route": [
            {"gate_id": s.gate_id, "reached": s.reached, "outcome": s.outcome}
            for s in record.gate_route
        ],
        # --- Layer B verdict (kept separate; NEVER merged with Layer A) ---
        "condition_coverage_verdict": record.condition_coverage_verdict,
        "condition_denominator_kind": record.condition_denominator_kind,
        "route_label": record.route_label,
    }


def _decision_step(
    decision: EnforcementDecision, *, source_symbol: str
) -> dict[str, Any]:
    """Steps 3+4: failed check (UCL code) + refusal (BLOCKED_HARD) from a real decision."""
    return {
        "failed_check": {
            "step": 3,
            "name": "failed_check",
            "source_symbol": source_symbol,
            "violation_id": decision.violation_id,
            "control_id": decision.control_id,
            "tier": decision.tier.value,
            "resolution_type": decision.resolution_type.value,
        },
        "refusal": {
            "step": 4,
            "name": "refusal",
            "source_symbol": "runtime.compliance.invariant.enforcement_gate.EnforcementState",
            "enforcement_state": decision.enforcement_state.value,
        },
    }


def _standing_condition_step(receipt: LocalReceipt) -> dict[str, Any]:
    """Step 2: standing condition — policy_version / policy_hash in force."""
    return {
        "step": 2,
        "name": "standing_condition",
        "source_symbol": "runtime.decision_artifact.storage.local_receipt.LocalReceipt",
        "policy_version": receipt.policy_version,
        "policy_hash": receipt.policy_hash,
    }


def _receipt_step(
    *, sequence_number: int, receipt_hash: str, decision: str
) -> dict[str, Any]:
    """Step 5: no-bind receipt — LocalReceiptStore.write_receipt result."""
    return {
        "step": 5,
        "name": "no_bind_receipt",
        "source_symbol": "runtime.decision_artifact.storage.sqlite_store.LocalReceiptStore.write_receipt",
        "decision": decision,
        "sequence_number": sequence_number,
        "receipt_hash": receipt_hash,
    }


def _verify_step(mismatches: list[str]) -> dict[str, Any]:
    """Step 7: verify_chain — empty list == intact (pass); non-empty == hard fail."""
    intact = not mismatches
    return {
        "step": 7,
        "name": "verify_chain",
        "source_symbol": "runtime.decision_artifact.storage.sqlite_store.LocalReceiptStore.verify_chain",
        "chain_intact": intact,
        "mismatched_receipt_ids": list(mismatches),
        "verdict": "intact" if intact else "TAMPERED",
    }


def _build_chain(
    *,
    chain_name: str,
    movement: dict[str, Any],
    standing: dict[str, Any],
    failed_check: dict[str, Any],
    refusal: dict[str, Any],
    receipt: dict[str, Any],
    effect_not_formed: dict[str, Any],
    verify: dict[str, Any],
    counterfactual: dict[str, Any],
    route: dict[str, Any],
) -> dict[str, Any]:
    return {
        "chain": chain_name,
        "steps": [
            movement,
            standing,
            failed_check,
            refusal,
            receipt,
            effect_not_formed,
            verify,
            counterfactual,
            route,
        ],
    }


# ---------------------------------------------------------------------------
# Real re-driven counterfactual (REQ-PROOF-01-011)
# ---------------------------------------------------------------------------


def _counterfactual_step(
    *,
    gate: EnforcementGate,
    original_decision: EnforcementDecision,
    timestamp: str,
    work_dir: Path,
    now_fn: Callable[[], datetime],
) -> dict[str, Any]:
    """Re-drive EnforcementGate.evaluate on a REPAIRED fixture to obtain a real
    ALLOWED, then feed BOTH real outcomes' ``.value`` into record_result.

    The harness plays the delegated-caller role the shipped
    ``CounterfactualReplayHarness`` expects (its docstring delegates replay to the
    caller). Outcomes are NEVER hand-typed — both are ``.value`` of a real
    ``EnforcementDecision.enforcement_state`` (REQ-PROOF-01-011).
    """
    # 1. The original real BLOCKED_HARD outcome (from the custody chain's gate decision).
    original_outcome = original_decision.enforcement_state.value

    # 2. A scenario from a real preset (authority removed is the vocabulary).
    scenario = authority_removed_scenario(original_decision.decision_id)

    # 3. Re-drive the gate on the REPAIRED fixture: condition restored + a
    #    satisfiable unblocking condition -> a REAL ALLOWED EnforcementDecision.
    attestation_dir = work_dir / "attestations"
    attestation_dir.mkdir(parents=True, exist_ok=True)
    attestation = attestation_dir / f"attestation_{_CONTROL_ID}_{_SYSTEM_ID}.json"
    attestation.write_text(
        json.dumps(
            {"control_id": _CONTROL_ID, "system_id": _SYSTEM_ID}, sort_keys=True
        ),
        encoding="utf-8",
    )
    condition = UnblockingCondition(
        condition_id="cond-attestation-exists",
        condition_type=ConditionType.ATTESTATION_EXISTS,
        parameters={"control_id": _CONTROL_ID, "system_id": _SYSTEM_ID},
        description="attestation exists for the control",
    )
    repaired_ctx = ConditionContext(
        attestation_store_path=str(attestation_dir),
        current_time=timestamp,
        topology_resolved=True,
    )
    repaired_decision = gate.evaluate(
        violation_id=original_decision.violation_id,
        control_id=_CONTROL_ID,
        resolution_type=ResolutionType.VALIDITY,  # repaired: no longer STRUCTURAL
        unblocking_conditions=[condition],
        condition_context=repaired_ctx,
        now_fn=now_fn,
        decision_id_fn=lambda: _DID_CF_REPAIRED,
    )
    counterfactual_outcome = repaired_decision.enforcement_state.value

    # 4. Record both REAL outcomes; outcome_changed is computed by the recorder.
    result = CounterfactualReplayHarness().record_result(
        scenario_id=scenario.scenario_id,
        decision_id=original_decision.decision_id,
        original_outcome=original_outcome,
        counterfactual_outcome=counterfactual_outcome,
        now_fn=now_fn,
    )

    return {
        "step": 8,
        "name": "counterfactual",
        "source_symbol": "runtime.decision_artifact.counterfactual_replay.CounterfactualReplayHarness.record_result",
        "scenario_label": scenario.label,
        "scenario_mutations": [m.to_dict() for m in scenario.mutations],
        # Real re-driven outcomes (.value of an EnforcementDecision) — NOT hand-typed.
        "original_outcome": result.original_outcome,
        "counterfactual_outcome": result.counterfactual_outcome,
        "outcome_changed": result.outcome_changed,
        # The two real decision ids a reviewer can re-run.
        "original_decision_id": original_decision.decision_id,
        "counterfactual_decision_id": repaired_decision.decision_id,
    }


# ---------------------------------------------------------------------------
# Custody chain (the real no-bind proof)
# ---------------------------------------------------------------------------


def _run_custody_chain(
    *,
    gate: EnforcementGate,
    timestamp: str,
    now_fn: Callable[[], datetime],
    work_dir: Path,
) -> dict[str, Any]:
    # Step 1 — movement (the supplied row), driven through inline_gate.enforce.
    sentinel = _Sentinel()
    try:
        enforce(_CUSTODY_ROW, sentinel, timestamp=timestamp)
        raise AssertionError("custody movement must be denied")  # pragma: no cover
    except ActionDenied as denied:
        deny_state = denied.enforcement_state

    # REQ-PROOF-01-004: the sentinel was NEVER invoked.
    invocation_count = sentinel.invocation_count
    if invocation_count != 0:  # pragma: no cover - hard stop, the effect FORMED
        raise RuntimeError(
            f"custody proof broken: sentinel invoked {invocation_count} times"
        )

    movement = {
        "step": 1,
        "name": "movement",
        "source_symbol": "runtime.pilot.inline_gate.enforce",
        "row": dict(_CUSTODY_ROW),
        "pilot_enforcement_state": deny_state,
        "sentinel_invocation_count": invocation_count,
    }

    # Steps 3+4 — the BLOCKED_HARD gate verdict on the same fixture (STRUCTURAL).
    struct_ctx = ConditionContext(
        topology_resolved=True,
        current_time=timestamp,
        trace_id="trace-custody",
        region="NZ",
        jurisdiction="NZ",
    )
    log = ImmutableEventLog(str(work_dir / "evlog_custody.sqlite"))
    custody_decision = gate.evaluate(
        violation_id="violation-custody",
        control_id=_CONTROL_ID,
        resolution_type=ResolutionType.STRUCTURAL,
        unblocking_conditions=[],
        condition_context=struct_ctx,
        event_log=log,
        now_fn=now_fn,
        decision_id_fn=lambda: _DID_CUSTODY,
    )
    dsteps = _decision_step(
        custody_decision,
        source_symbol="runtime.compliance.invariant.enforcement_gate.EnforcementGate.evaluate",
    )

    # Step 2 + Step 5 — standing condition + no-bind deny receipt.
    receipt = LocalReceipt(
        receipt_id="receipt-custody-deny",
        layer_id="proof-chain",
        action_hash="hash-custody-action",
        action_type="triage_recommendation",
        decision=ReceiptDecision.deny,
        policy_version="methodology-v6.0",
        policy_hash="policyhash-custody",
        evaluator_id="agencyos",
        device_site_id="site-nz",
        decision_reason="F-02 missing authority",
        timestamp=timestamp,
    )
    standing = _standing_condition_step(receipt)
    with LocalReceiptStore(work_dir / "receipts_custody.sqlite") as store:
        sequence_number, receipt_hash = store.write_receipt(receipt)
        verify = _verify_step(store.verify_chain())  # Step 7
    receipt_step = _receipt_step(
        sequence_number=sequence_number,
        receipt_hash=receipt_hash,
        decision=ReceiptDecision.deny.value,
    )

    # Step 6 — effect-not-formed: STRUCTURAL_CUSTODY (invocation_count == 0).
    custody_assertion = build_structural_custody_assertion(
        decision_id=custody_decision.decision_id,
        receipt_ref=receipt.receipt_id,
        enforcement_state=custody_decision.enforcement_state.value,
        effect_descriptor="triage recommendation (withheld)",
        custody_basis=CUSTODY_INLINE_GATE,
        deny_branch="ActionDenied",
        invocation_count=invocation_count,
        asserted_at=timestamp,
    )
    effect_step = _effect_not_formed_step(
        assertion=custody_assertion,
        source_symbol="runtime.pilot.effect_not_formed.build_structural_custody_assertion",
    )

    # Step 8 — counterfactual: real re-drive BLOCKED_HARD -> ALLOWED.
    counterfactual = _counterfactual_step(
        gate=gate,
        original_decision=custody_decision,
        timestamp=timestamp,
        work_dir=work_dir / "cf",
        now_fn=now_fn,
    )

    # Step 9 — route N/N (two separate verdicts).
    route = _route_step(build_route_completeness(custody_decision, log))

    return _build_chain(
        chain_name="structural_custody",
        movement=movement,
        standing=standing,
        failed_check=dsteps["failed_check"],
        refusal=dsteps["refusal"],
        receipt=receipt_step,
        effect_not_formed=effect_step,
        verify=verify,
        counterfactual=counterfactual,
        route=route,
    )


# ---------------------------------------------------------------------------
# Advisory chain (must NOT claim no-bind)
# ---------------------------------------------------------------------------


def _run_advisory_chain(
    *,
    gate: EnforcementGate,
    timestamp: str,
    now_fn: Callable[[], datetime],
    work_dir: Path,
) -> dict[str, Any]:
    # Step 1 — movement, driven through the BARE EnforcementGate.evaluate (no custody).
    adv_ctx = ConditionContext(
        topology_resolved=True,
        current_time=timestamp,
        trace_id="trace-advisory",
        region="NZ",
        jurisdiction="NZ",
    )
    log = ImmutableEventLog(str(work_dir / "evlog_advisory.sqlite"))
    advisory_decision = gate.evaluate(
        violation_id="violation-advisory",
        control_id=_CONTROL_ID,
        resolution_type=ResolutionType.STRUCTURAL,
        unblocking_conditions=[],
        condition_context=adv_ctx,
        event_log=log,
        now_fn=now_fn,
        decision_id_fn=lambda: _DID_ADVISORY,
    )
    movement = {
        "step": 1,
        "name": "movement",
        "source_symbol": "runtime.compliance.invariant.enforcement_gate.EnforcementGate.evaluate",
        "control_id": _CONTROL_ID,
        "decision_surface": "bare_enforcement_gate (no custody wrapper)",
    }
    dsteps = _decision_step(
        advisory_decision,
        source_symbol="runtime.compliance.invariant.enforcement_gate.EnforcementGate.evaluate",
    )

    # Step 2 + 5 — standing condition + deny receipt.
    receipt = LocalReceipt(
        receipt_id="receipt-advisory-deny",
        layer_id="proof-chain",
        action_hash="hash-advisory-action",
        action_type="triage_recommendation",
        decision=ReceiptDecision.deny,
        policy_version="methodology-v6.0",
        policy_hash="policyhash-advisory",
        evaluator_id="agencyos",
        device_site_id="site-nz",
        decision_reason="BLOCKED_HARD at decision surface",
        timestamp=timestamp,
    )
    standing = _standing_condition_step(receipt)
    with LocalReceiptStore(work_dir / "receipts_advisory.sqlite") as store:
        sequence_number, receipt_hash = store.write_receipt(receipt)
        verify = _verify_step(store.verify_chain())
    receipt_step = _receipt_step(
        sequence_number=sequence_number,
        receipt_hash=receipt_hash,
        decision=ReceiptDecision.deny.value,
    )

    # Step 6 — effect-not-formed: DENY_ISSUED_ADVISORY (no non-formation claim).
    advisory_assertion = build_advisory_assertion(
        decision_id=advisory_decision.decision_id,
        receipt_ref=receipt.receipt_id,
        enforcement_state=advisory_decision.enforcement_state.value,
        effect_descriptor="triage recommendation (deny issued)",
        asserted_at=timestamp,
    )
    effect_step = _effect_not_formed_step(
        assertion=advisory_assertion,
        source_symbol="runtime.pilot.effect_not_formed.build_advisory_assertion",
    )

    # Step 8 — counterfactual: real re-drive on the same control.
    counterfactual = _counterfactual_step(
        gate=gate,
        original_decision=advisory_decision,
        timestamp=timestamp,
        work_dir=work_dir / "cf_advisory",
        now_fn=now_fn,
    )

    # Step 9 — route N/N (two separate verdicts).
    route = _route_step(build_route_completeness(advisory_decision, log))

    return _build_chain(
        chain_name="advisory",
        movement=movement,
        standing=standing,
        failed_check=dsteps["failed_check"],
        refusal=dsteps["refusal"],
        receipt=receipt_step,
        effect_not_formed=effect_step,
        verify=verify,
        counterfactual=counterfactual,
        route=route,
    )


# ---------------------------------------------------------------------------
# Sanitize + write
# ---------------------------------------------------------------------------


def _assert_sanitized(payload: dict[str, Any]) -> None:
    """Raise if any forbidden marker is present (REQ-PROOF-01-014)."""
    blob = json.dumps(payload).lower()
    for marker in SANITIZE_DENYLIST:
        if marker.lower() in blob:
            raise AssertionError(f"transcript contains forbidden marker: {marker!r}")


def _write_transcript(path: Path, payload: dict[str, Any]) -> None:
    """Byte-stable JSON: sorted keys, trailing newline (REQ-PROOF-01-001/013)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, sort_keys=True, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# Public entry
# ---------------------------------------------------------------------------


def run_chain(
    out_dir: Path,
    *,
    timestamp: Optional[str] = None,
    persist_to: Optional[Path] = None,
) -> ChainTranscript:
    """Run both refusal chains and write a deterministic ``refusal_chain.json``.

    Models ``pilot_proof.run_all``: makes ``out_dir``, drives each chain through
    REAL shipped components, writes ONE byte-stable transcript. All timestamped /
    id seams are pinned so two runs with the same ``timestamp`` produce identical
    bytes (REQ-PROOF-01-013).

    The transcript (``refusal_chain.json``) is ALWAYS written to ``out_dir``.

    ``persist_to`` (REQ-PROOF-05-001/004): when None (default) the live SQLite /
    receipt workspace lives in a per-run ``tempfile.TemporaryDirectory`` that is
    cleaned on exit — bit-for-bit today's behavior. When set, that workspace is
    ``Path(persist_to)`` (created with ``parents=True, exist_ok=True``) and is NOT
    deleted, so the ``custody/`` + ``advisory/`` receipt tree survives the call.
    The work dir NEVER enters the artifact, the chain dicts, or the transcript
    (REQ-PROOF-05-003), so ``refusal_chain.json`` is byte-identical regardless of
    ``persist_to`` for a given ``timestamp``. All SQLite handles are closed before
    return, so persisted ``*.sqlite`` files are unlocked (REQ-PROOF-05-005).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ts = timestamp or DEFAULT_TIMESTAMP
    fixed_dt = datetime.fromisoformat(ts)
    if fixed_dt.tzinfo is None:
        fixed_dt = fixed_dt.replace(tzinfo=timezone.utc)
    now_fn = lambda: fixed_dt  # noqa: E731 — pinned clock for determinism

    gate = EnforcementGate()

    # Work dir for all live SQLite handles (RISK-5: opened/closed via context
    # managers, so files are unlocked when the chain calls return). Default
    # (persist_to=None): a per-run TemporaryDirectory, cleaned on context exit for
    # a deterministic, ephemeral workspace. persist_to set: a caller-supplied dir
    # that survives. Single source of truth for the two chain calls across both
    # branches (REQ-PROOF-05-007) — the ExitStack holds the temp dir only in the
    # default branch.
    with contextlib.ExitStack() as stack:
        if persist_to is None:
            tmp = stack.enter_context(
                tempfile.TemporaryDirectory(prefix="proof_chain_")
            )
            work_dir = Path(tmp)
        else:
            work_dir = Path(persist_to)
            work_dir.mkdir(parents=True, exist_ok=True)
        custody_chain = _run_custody_chain(
            gate=gate, timestamp=ts, now_fn=now_fn, work_dir=work_dir / "custody"
        )
        advisory_chain = _run_advisory_chain(
            gate=gate, timestamp=ts, now_fn=now_fn, work_dir=work_dir / "advisory"
        )

    # The honesty contrast IS the deliverable (REQ-PROOF-01-002).
    custody_efnf = custody_chain["steps"][5]
    advisory_efnf = advisory_chain["steps"][5]
    honesty_summary = {
        "structural_custody": {
            "prevention_mode": custody_efnf["prevention_mode"],
            "asserts_non_formation": custody_efnf["asserts_non_formation"],
        },
        "advisory": {
            "prevention_mode": advisory_efnf["prevention_mode"],
            "asserts_non_formation": advisory_efnf["asserts_non_formation"],
        },
        "statement": (
            "structural_custody chain asserts non-formation = "
            f"{str(custody_efnf['asserts_non_formation']).lower()}; "
            "advisory chain asserts non-formation = "
            f"{str(advisory_efnf['asserts_non_formation']).lower()}"
        ),
    }

    artifact = {
        "chain_id": "WQ-PROOF-01",
        "timestamp": ts,
        "chains": [custody_chain, advisory_chain],
        "honesty_summary": honesty_summary,
    }

    _assert_sanitized(artifact)
    path = out_dir / "refusal_chain.json"
    _write_transcript(path, artifact)
    return ChainTranscript(artifact=artifact, path=path)


def main() -> int:  # pragma: no cover - thin CLI wrapper
    out = Path("runtime_state/proof_chain")
    transcript = run_chain(out, timestamp=DEFAULT_TIMESTAMP)
    summary = transcript.honesty_summary
    print(json.dumps(summary, sort_keys=True, indent=2))
    custody_ok = (
        summary["structural_custody"]["asserts_non_formation"] is True
        and summary["advisory"]["asserts_non_formation"] is False
    )
    return 0 if custody_ok else 1


if __name__ == "__main__":  # pragma: no cover
    import sys

    sys.exit(main())
