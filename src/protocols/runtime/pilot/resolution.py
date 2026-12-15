"""Resolution / de-escalation loop — Methodology v6.0 §Phase 5b (WQ-PILOT-17).

A collective-sovereignty Hold (Ōku/Mixed held pending collective authority) can be
resolved by a collective-authority attestation. On a *granted* attestation the
engine re-decides the same action as collectively-authorized (sovereignty mapped
to the individual-authority path) and its existing rules determine the resolved
state — a still-failing gate (offshore/expired/withdrawn consent/Critical clinical)
keeps it held or blocked. A *denied* attestation leaves the state unchanged. The
resolution emits one lineage-chained §11 receipt anchored to the original receipt.

The enforcement engine is unchanged: this module only supplies the new authority
fact and re-invokes ``scenario_decision``.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional

from src.protocols.runtime.pilot.contract import PilotInputRow
from src.protocols.runtime.pilot.receipt import PilotEnforcementState, PilotTrustReceipt, build_pilot_receipt
from src.protocols.runtime.pilot.scenarios import scenario_decision

_RESOLVABLE_SOVEREIGNTY = frozenset({"Ōku", "Mixed"})


@dataclass(frozen=True)
class Attestation:
    granted: bool
    authority_body: str
    attestation_id: str
    scope: str = "local_clinical"


@dataclass(frozen=True)
class ResolutionResult:
    from_state: str
    to_state: str
    changed: bool
    reason: str
    attestation_id: str
    receipt: Optional[PilotTrustReceipt]


def resolve(
    row: PilotInputRow,
    attestation: Attestation,
    *,
    prior_evidence_hash: Optional[str] = None,
    timestamp: Optional[str] = None,
) -> ResolutionResult:
    """Attempt to resolve a held action with a collective-authority attestation."""
    original = scenario_decision(row)
    orig_state = original.enforcement_state

    def _unchanged(reason: str) -> ResolutionResult:
        return ResolutionResult(orig_state.value, orig_state.value, False, reason,
                                attestation.attestation_id, None)

    if orig_state != PilotEnforcementState.HOLD:
        return _unchanged(f"not a Hold ({orig_state.value}) — nothing to resolve")
    if row.sovereignty_class not in _RESOLVABLE_SOVEREIGNTY:
        return _unchanged(
            f"{row.sovereignty_class} Hold is not resolvable by a collective-authority attestation")
    if not attestation.granted:
        return _unchanged("attestation denied — Hold stands (permanent-deny)")

    authorized = replace(row, sovereignty_class="Āku")
    new = scenario_decision(authorized)
    new_state = new.enforcement_state
    changed = new_state != orig_state

    receipt = build_pilot_receipt(
        enforcement_state=new_state,
        receipt_id=f"r:resolve:{row.ai_action_id}",
        ai_action_id=row.ai_action_id,
        encounter_id=row.encounter_id,
        record_id=row.record_id,
        scenario=row.scenario,
        decision_point=row.decision_point,
        actor=row.actor,
        org=row.org,
        authority_source=attestation.authority_body,
        authority_state=row.authority_state,
        sovereignty_class=row.sovereignty_class,
        rule_invoked=(
            f"R-resolution: {orig_state.value}->{new_state.value} via {attestation.attestation_id} "
            f"({attestation.authority_body}; {new.basis})"),
        consent_status=row.consent_status,
        vendor_location=row.vendor_location,
        demographic_context=row.demographic_context,
        fairness_flag=row.fairness_flag,
        equity_assessment_outcome=row.equity_assessment_outcome,
        clinical_risk_tier=row.clinical_risk_tier,
        escalation_target=new.escalation_target,
        prior_evidence_hash=prior_evidence_hash,
        timestamp=timestamp,
    )
    reason = (f"collective authority granted by {attestation.authority_body}; "
              f"re-decided {orig_state.value}->{new_state.value}")
    return ResolutionResult(orig_state.value, new_state.value, changed, reason,
                            attestation.attestation_id, receipt)
