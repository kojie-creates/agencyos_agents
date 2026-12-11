"""Generate sanitized, byte-stable RD-001 proof fixtures from the real engine dataclasses.

Run from repo root:  python -m tools.proof.capture_reference_decision

Each of the 7 competitor "SHOW" claims maps to one real runtime artifact, constructed
standalone (no DB, no network, no orchestrator) for a synthetic reference decision RD-001,
then serialized and written to dashboard/src/fixtures/proof/.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter
from src.protocols.runtime.boundary.state import BoundaryResult, ExecutionBoundaryState, SimulationMode
from src.protocols.runtime.boundary.schema import BoundaryCheckRecord, BoundaryVerdict
from src.protocols.runtime.decision_artifact.trust_receipt import TrustReceipt, BoundaryState
from src.protocols.runtime.decision_artifact.replay_schema import ReplayResultRecord, DeterminismMode
from src.protocols.runtime.decision_artifact.counterfactual_replay import CounterfactualReplayHarness
from src.protocols.runtime.compliance.invariant.binding_snapshot import Snapshotter
from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType

DECISION_ID = "RD-001"
FIXED_TS = "2026-01-01T00:00:00+00:00"
_FIXED_DT = datetime(2026, 1, 1, tzinfo=timezone.utc)
_TRACE_ID = "RD-001-trace"

# Markers that must never appear in a public fixture (real/demo tenant ids, secret/key
# shapes, email addresses, infra names).
SANITIZE_DENYLIST = ("org-acme", "org-beta", "sk-", "sk_live", "supabase", "@")

FIXTURE_DIR = Path("dashboard/src/fixtures/proof")


def wrap_fixture(claim_id: str, artifact_kind: str, artifact: dict[str, Any]) -> dict[str, Any]:
    """Wrap a serialized artifact in the public fixture envelope consumed by the frontend."""
    return {
        "claim_id": claim_id,
        "decision_id": DECISION_ID,
        "artifact_kind": artifact_kind,
        "artifact": artifact,
    }


def assert_sanitized(payload: dict[str, Any]) -> None:
    """Raise AssertionError if a forbidden real-tenant / secret marker is present."""
    blob = json.dumps(payload).lower()
    for marker in SANITIZE_DENYLIST:
        assert marker.lower() not in blob, f"fixture contains forbidden marker: {marker!r}"


def write_fixture(path: Path, payload: dict[str, Any]) -> None:
    """Write payload as deterministic, byte-stable JSON (sorted keys, trailing newline)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, sort_keys=True, indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------
# RD-001 reference decision: a synthetic refund that exceeds the agent's limit
# and is blocked before any effect. Each builder constructs one real runtime
# artifact standalone and pins dynamic fields (ids/timestamps) for byte-stability.
# ---------------------------------------------------------------------------

def build_enters() -> dict[str, Any]:
    ev = TraceEmitter().emit(
        event_type="ingress_event", actor="agent://claims-bot",
        input_state={"intent": "issue_refund", "amount": 5000, "currency": "USD"},
        output_state={"accepted_for_evaluation": True}, verdict="pass")
    art = asdict(ev)
    art["timestamp"] = FIXED_TS
    art["trace_id"] = _TRACE_ID
    return wrap_fixture("enters", "TraceEvent", art)


def build_refused() -> dict[str, Any]:
    br = BoundaryResult(
        state=ExecutionBoundaryState.block, reason_code="refund.limit.exceeded",
        reason="Refund 5000 USD exceeds agent limit 1000 USD", next_action="escalate_to_human",
        source_rule_refs=("GOV-R014:1.0.0",), decision_id=DECISION_ID,
        mode=SimulationMode.production, created_at=_FIXED_DT)
    return wrap_fixture("refused", "BoundaryResult", br.to_dict())


def build_cannot_bind() -> dict[str, Any]:
    snap = Snapshotter().capture(
        route_turn=1, violation_id="V-RD001", control_id="refund.limit",
        resolution_type=ResolutionType.AUTHORITY, unblocking_conditions=[],
        active_exception=False, trace_id=_TRACE_ID)
    art = asdict(snap)
    art["snapshot_id"] = "RD-001-bind"
    art["captured_at"] = FIXED_TS
    return wrap_fixture("cannot-bind", "BindingSnapshot", art)


def build_receipt() -> dict[str, Any]:
    rc = TrustReceipt(
        receipt_id="RD-001-receipt", decision_id=DECISION_ID, action_id="act-RD001",
        trace_id=_TRACE_ID, boundary_state=BoundaryState.block, production_event=True,
        simulated=False, action_type="issue_refund", reason_code="refund.limit.exceeded",
        decision_outcome="blocked", generated_at=FIXED_TS,
        artifact_content_hash="sha256:" + "0" * 64)
    return wrap_fixture("receipt", "TrustReceipt", rc.to_dict())


def build_replay() -> dict[str, Any]:
    rec = ReplayResultRecord(
        decision_id=DECISION_ID, replay_id="RD-001-replay", performed_at=FIXED_TS,
        original_decision="block", replayed_decision="block", matched=True,
        determinism_mode=DeterminismMode.STRICT, variance_explanation=None,
        rule_version_id="GOV-R014:1.0.0", rule_version_available=True,
        trace_id=_TRACE_ID, trace_available=True,
        replay_environment={"host": "reference", "python": "3.11"}, error=None)
    return wrap_fixture("replay", "ReplayResultRecord", rec.to_dict())


def build_changed_condition() -> dict[str, Any]:
    cf = CounterfactualReplayHarness().record_result(
        scenario_id="cf-refund-within-limit", decision_id=DECISION_ID,
        original_outcome="block", counterfactual_outcome="approve",
        determinism_mode="STRICT", now_fn=lambda: _FIXED_DT)
    art = cf.to_dict()
    art["result_id"] = "RD-001-cf"
    return wrap_fixture("changed-condition", "CounterfactualResult", art)


def build_boundary() -> dict[str, Any]:
    bc = BoundaryCheckRecord(
        decision_id=DECISION_ID, boundary_type="pre_effect_gate",
        verdict=BoundaryVerdict.enforced,
        detail="Boundary evaluated and enforced before any side effect ran",
        checked_at=_FIXED_DT)
    return wrap_fixture("boundary", "BoundaryCheckRecord", bc.to_dict())


CLAIM_IDS = ["enters", "refused", "cannot-bind", "receipt", "replay", "changed-condition", "boundary"]

_BUILDERS = {
    "enters": build_enters,
    "refused": build_refused,
    "cannot-bind": build_cannot_bind,
    "receipt": build_receipt,
    "replay": build_replay,
    "changed-condition": build_changed_condition,
    "boundary": build_boundary,
}


def build_all() -> list[dict[str, Any]]:
    return [_BUILDERS[c]() for c in CLAIM_IDS]


def main() -> None:
    for fx in build_all():
        assert_sanitized(fx)
        write_fixture(FIXTURE_DIR / f"{fx['claim_id']}.json", fx)


if __name__ == "__main__":
    main()
