"""Resolution / de-escalation loop tests — Methodology v6.0 §Phase 5b (WQ-PILOT-17)."""
from __future__ import annotations

from src.protocols.runtime.pilot.contract import PilotInputRow
from src.protocols.runtime.pilot.resolution import Attestation, resolve


def _row(**overrides) -> PilotInputRow:
    base = dict(
        ai_action_id="aa-1",
        encounter_id="e-1",
        record_id="r-1",
        scenario=1,
        sovereignty_class="Ōku",
        authority_state="Valid",
        authority_source="src",
        actor="actor",
        org="org-test",
        decision_point="triage_recommendation",
        rule_invoked="R-1@v1",
        consent_status="Confirmed",
        vendor_location="Domestic-Authorised",
        demographic_context=None,
        fairness_flag=None,
        equity_assessment_outcome=None,
        clinical_risk_tier="Routine",
        lineage_hash="sha256:anchor",
    )
    base.update(overrides)
    return PilotInputRow(**base)


def _granted() -> Attestation:
    return Attestation(granted=True, authority_body="Example iwi authority", attestation_id="att-1")


def _denied() -> Attestation:
    return Attestation(granted=False, authority_body="Example iwi authority", attestation_id="att-1")


def test_oku_clean_granted_resolves_to_allow():
    # v7.3 A2/A14: clean Ōku is now a collective-authority Hold. A granted
    # attestation re-decides on the individual-authority path → Allow, changed,
    # with a lineage-chained resolution receipt.
    row = _row()
    res = resolve(row, _granted(), prior_evidence_hash="sha256:prior-ev")
    assert res.from_state == "Hold"
    assert res.to_state == "Allow"
    assert res.changed is True
    assert res.receipt is not None


def test_oku_clean_denied_hold_stands_no_receipt():
    # Denied attestation leaves the collective-authority Hold in place.
    row = _row()
    res = resolve(row, _denied())
    assert res.from_state == "Hold"
    assert res.to_state == "Hold"
    assert res.changed is False
    assert res.receipt is None


def test_ambiguous_hold_granted_not_resolvable():
    # Scenario 3 excludes Escalate → Ambiguous resolves to Hold, but is not
    # a collective-authority Hold (sovereignty_class Ambiguous), so unchanged.
    row = _row(scenario=3, sovereignty_class="Ambiguous",
               decision_point="ambient_transcription", clinical_risk_tier=None)
    res = resolve(row, _granted())
    assert res.from_state == "Hold"
    assert res.to_state == "Hold"
    assert res.changed is False
    assert res.receipt is None


def test_oku_hold_granted_critical_clinical_still_held():
    # Ōku scenario-1 Critical: granting collective authority maps to Āku, but the
    # clinical gate re-fires → recomputed state is Hold; a receipt IS produced.
    row = _row(scenario=1, clinical_risk_tier="Critical")
    res = resolve(row, _granted(), prior_evidence_hash="sha256:prior-ev")
    assert res.from_state == "Hold"
    assert res.to_state == "Hold"
    assert res.changed is False
    assert res.receipt is not None
    assert res.receipt.enforcement_state == "Hold"


def test_non_hold_original_unchanged_no_receipt():
    # Clean Āku scenario-1 Routine → core Allow → not a Hold, nothing to resolve.
    row = _row(sovereignty_class="Āku")
    res = resolve(row, _granted())
    assert res.from_state == "Allow"
    assert res.to_state == "Allow"
    assert res.changed is False
    assert res.receipt is None
    assert "not a Hold" in res.reason
