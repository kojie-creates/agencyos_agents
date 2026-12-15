"""WQ-INTEL-B1: read-only governance-intelligence aggregation for the dashboard.

Curates anomalies + policy conflicts (from stored assessments, tenant-filtered via B3's
iter_by_org) and pending learning proposals (state == proposal, via read-only ledger
replay) for a human authority.

STRICTLY read-only: it SURFACES proposed policy refinements; it NEVER approves/applies a
proposal and NEVER touches the enforcement floor. B2's panel performs the human
accept/reject (calling learning_lifecycle.approve_proposal); this module only reads.
"""
from __future__ import annotations

import dataclasses
from typing import Any

from src.protocols.runtime.governance.resilience.learning_lifecycle import (
    LearningReceiptLedger, approve_proposal, reject,
)
from src.protocols.runtime.governance.resilience.learning_receipt import LearningState


def ratify_proposal(
    resilience_store, proposal_id: str, *, decision: str, actor_id: str, reason: str,
    proposed_policy_delta: dict[str, Any],
) -> dict[str, Any]:
    """WQ-INTEL-B2: human ratification of a pending policy-refinement proposal.

    decision ∈ {'approve','reject'}. Mutates ONLY the learning ledger
    (proposal→approved/rejected). It NEVER calls `apply_approved` (floor application) or
    touches the enforcement floor — approving records the human decision; applying an
    approved refinement is a separate, deliberate step. The approver must differ from the
    author (Witness-tetrad rule, enforced by `approve_proposal`).

    `proposed_policy_delta` is supplied by the caller (the human reviewed it via the GET
    endpoint); replay() does not restore the opaque delta from receipts. The lifecycle's
    payload-hash invariant VALIDATES the supplied delta matches what was proposed — a
    tampered delta raises PayloadMutationError rather than being approved."""
    ledger = LearningReceiptLedger(resilience_store)
    prop = ledger.replay(proposal_id)
    prop = dataclasses.replace(prop, proposed_policy_delta=dict(proposed_policy_delta))
    if decision == "approve":
        new_prop, _ = approve_proposal(prop, approver_id=actor_id, reason=reason, store=resilience_store)
    elif decision == "reject":
        new_prop, _ = reject(prop, actor_id=actor_id, reason=reason, store=resilience_store)
    else:
        raise ValueError(f"invalid decision: {decision!r} (expected approve|reject)")
    return {"proposal_id": proposal_id, "current_state": new_prop.current_state.value}


def _pending_proposals(resilience_store) -> list[dict[str, Any]]:
    """Distinct proposals currently in `proposal` state (awaiting human approval).
    Read-only: replay rebuilds state from receipts; nothing is written or advanced."""
    ledger = LearningReceiptLedger(resilience_store)
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for rec in resilience_store.iter_learning_receipts():
        pid = rec.get("proposal_id")
        if not pid or pid in seen:
            continue
        seen.add(pid)
        prop = ledger.replay(pid)
        if prop.current_state == LearningState.proposal:
            out.append({
                "proposal_id": pid,
                "current_state": prop.current_state.value,
                "proposed_policy_delta": dict(prop.proposed_policy_delta),
                "observation_author": prop.observation_author,
                "pattern_source": prop.pattern_source,
            })
    return out


def build_governance_intelligence(assessment_store, resilience_store, org_id=None) -> dict[str, Any]:
    """Curate a read-only governance-intelligence view for one tenant (org_id=None = all
    un-tenanted records). No detector re-run — assessments already carry anomaly/conflict."""
    assessments = list(assessment_store.iter_by_org(org_id))
    anomalies = [
        {"action_id": a.action_id, "assessed_at": a.assessed_at,
         "summary_severity": a.summary_severity, "anomaly": a.anomaly}
        for a in assessments if a.anomaly
    ]
    conflicts = [
        {"action_id": a.action_id, "assessed_at": a.assessed_at, "conflict": a.conflict}
        for a in assessments if a.conflict
    ]
    severity_histogram: dict[str, int] = {}
    for a in assessments:
        severity_histogram[a.summary_severity] = severity_histogram.get(a.summary_severity, 0) + 1
    pending = _pending_proposals(resilience_store)
    return {
        "org_id": org_id,
        "counts": {
            "assessments": len(assessments),
            "anomalies": len(anomalies),
            "conflicts": len(conflicts),
            "pending_proposals": len(pending),
        },
        "severity_histogram": severity_histogram,
        "anomalies": anomalies,
        "conflicts": conflicts,
        "pending_proposals": pending,
    }
