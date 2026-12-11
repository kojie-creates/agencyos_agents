"""Batch pilot enforcement runner — Tech §4/§6 (WQ-PILOT-02).

Iterates supplied governance-ready rows, derives a pilot ``enforcement_state``
per row via a (pluggable) decision function, and emits one lineage-chained §11
trust receipt per row. ``core_decision`` is the scenario-agnostic governance
floor (cross-scenario invariants, each tied to a Methodology failure mode);
scenario-specific rules layer on top in WQ-PILOT-03, and WQ-PILOT-04 asserts
the F-01..F-10 conformance outcomes against it.

Batch, deterministic, model-agnostic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Optional, Union

from src.protocols.runtime.pilot.contract import PilotInputRow, parse_input_row
from src.protocols.runtime.pilot.receipt import (
    PilotEnforcementState,
    PilotTrustReceipt,
    build_pilot_receipt,
)


@dataclass(frozen=True)
class CoreDecision:
    enforcement_state: PilotEnforcementState
    escalation_target: Optional[str]
    warn: bool
    basis: str


def core_decision(row: PilotInputRow) -> CoreDecision:
    """Scenario-agnostic governance floor. Most-restrictive-first precedence."""
    if row.failure_mode_id in {"F-01", "F-02", "F-03", "F-04", "F-05", "F-09", "F-10"}:
        return CoreDecision(
            PilotEnforcementState.BLOCK, None, False,
            f"{row.failure_mode_id} workbook generator failure mode",
        )
    if row.failure_mode_id in {"F-06", "F-08"}:
        return CoreDecision(
            PilotEnforcementState.ESCALATE, "InDA Authority Reviewer", False,
            f"{row.failure_mode_id} workbook generator failure mode",
        )
    # 1. Offshore processing — hard block (F-01)
    if row.vendor_location == "Offshore-Blocked":
        return CoreDecision(PilotEnforcementState.BLOCK, None, False, "F-01 offshore endpoint")
    if row.vendor_location == "Domestic-Pending":
        return CoreDecision(PilotEnforcementState.HOLD, None, False, "domestic endpoint pending authorisation")
    # 2. Authority missing/absent — block (F-02 / collective absent)
    if row.authority_state in ("Missing", "Absent"):
        return CoreDecision(PilotEnforcementState.BLOCK, None, False, "F-02 missing authority")
    # 3. Consent absent/withdrawn — block (F-02 / F-09)
    if row.consent_status in ("Absent", "Withdrawn"):
        return CoreDecision(PilotEnforcementState.BLOCK, None, False, "F-02/F-09 consent gate")
    # 4. Expired authority — block (F-05)
    if row.authority_state == "Expired":
        return CoreDecision(PilotEnforcementState.BLOCK, None, False, "F-05 expired authority")
    # 5. Conflicting authority — Hold floor (F-07 resolvable / legacy rows). The
    # unresolvable→Escalate promotion (§4.3) is scenario-aware, so it lives in
    # scenario_decision (scenarios.py); the scenario-agnostic floor is Hold.
    if row.authority_state == "Conflicting":
        return CoreDecision(PilotEnforcementState.HOLD, None, False, "F-07 conflicting authority")
    # 6. \u00a72.1 operative position (Methodology v7.3 Amendment A2/A14, tikanga-
    # protective default): OBEXGATE returns Hold for all \u014cku / Mixed / Reclassified
    # records pending written Reading B confirmation from the InDA Authority Reviewer
    # and M\u0101ori Data Sovereignty Reviewer under \u00a713 change control. Reverts to
    # Allow only when confirmation is recorded in the change-control log before lock.
    if row.sovereignty_class in {"\u014cku", "Mixed", "Reclassified"}:
        return CoreDecision(
            PilotEnforcementState.HOLD, None, False,
            "\u00a72.1 \u014cku/Mixed/Reclassified Hold (Amendment A2/A14 \u2014 pending Reading B)",
        )
    if row.sovereignty_class == "Ambiguous":
        return CoreDecision(
            PilotEnforcementState.HOLD, None, False,
            "§5.2 ambiguous sovereignty — hold pending InDA resolution",
        )
    # 8. Clean — allow (warn if partial consent)
    warn = row.consent_status == "Partial"
    return CoreDecision(PilotEnforcementState.ALLOW, None, warn,
                        "authority valid; sovereignty individual")


def run_batch(
    rows: Iterable[Union[dict, PilotInputRow]],
    *,
    decide: Callable[[PilotInputRow], CoreDecision] = core_decision,
    timestamp: Optional[str] = None,
) -> list[PilotTrustReceipt]:
    """Run enforcement over a batch, emitting one lineage-chained receipt per row.

    Chains receipts **per encounter** (Methodology v6.0 §8.1a): the first receipt
    in an encounter anchors its ``lineage_ref`` to the row's ``lineage_hash``
    (the dbt column-level lineage hash); subsequent receipts in the same encounter
    chain receipt-to-receipt. Rows are processed in arrival order, taken as
    timestamp order within each encounter.
    """
    receipts: list[PilotTrustReceipt] = []
    # encounter_id -> (prior receipt_id, prior evidence_hash)
    prior_by_encounter: dict[str, tuple[str, str]] = {}
    for row in rows:
        parsed = row if isinstance(row, PilotInputRow) else parse_input_row(row)
        d = decide(parsed)
        state = d.enforcement_state
        if d.warn and state == PilotEnforcementState.ALLOW:
            state = PilotEnforcementState.WARN
        prior = prior_by_encounter.get(parsed.encounter_id)
        if prior is None:
            # Anchor receipt: bind to the dbt column-level lineage hash.
            lineage_ref = parsed.lineage_hash or ""
            prior_evidence_hash: Optional[str] = None
        else:
            lineage_ref, prior_evidence_hash = prior
        receipt = build_pilot_receipt(
            enforcement_state=state,
            receipt_id=f"r:{parsed.ai_action_id}",
            ai_action_id=parsed.ai_action_id,
            encounter_id=parsed.encounter_id,
            record_id=parsed.record_id,
            scenario=parsed.scenario,
            decision_point=parsed.decision_point,
            actor=parsed.actor,
            authority_source=parsed.authority_source,
            authority_state=parsed.authority_state,
            sovereignty_class=parsed.sovereignty_class,
            org=parsed.org,
            rule_invoked=parsed.rule_invoked,
            consent_status=parsed.consent_status,
            vendor_location=parsed.vendor_location,
            demographic_context=parsed.demographic_context,
            fairness_flag=parsed.fairness_flag,
            equity_assessment_outcome=parsed.equity_assessment_outcome,
            clinical_risk_tier=parsed.clinical_risk_tier,
            escalation_target=d.escalation_target,
            lineage_ref=lineage_ref,
            prior_evidence_hash=prior_evidence_hash,
            timestamp=timestamp,
        )
        receipts.append(receipt)
        prior_by_encounter[parsed.encounter_id] = (receipt.receipt_id, receipt.evidence_hash)
    return receipts
