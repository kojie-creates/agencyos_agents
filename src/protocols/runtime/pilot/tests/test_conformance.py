"""WQ-PILOT-04 — F-01..F-10 conformance + mixed-sovereignty governor (Methodology §6.1, §2.1)."""
import pytest

from src.protocols.runtime.pilot.receipt import PilotEnforcementState
from src.protocols.runtime.pilot.contract import parse_input_row
from src.protocols.runtime.pilot.runner import core_decision, run_batch
from src.protocols.runtime.pilot.scenarios import scenario_decision
from src.protocols.runtime.pilot.integrity import (
    detect_rule_misconfiguration,
    verify_lineage_chain,
    verify_receipt_integrity,
)


def _row(**over):
    d = dict(
        ai_action_id="aa-1", encounter_id="enc-1", record_id="rec-1", scenario=1,
        sovereignty_class="Āku", authority_state="Valid", authority_source="auth:rec-1",
        actor="system:bot", org="org-test", decision_point="x", rule_invoked="R-1@v1",
    )
    d.update(over)
    return parse_input_row(d)


def _core(**over):
    return core_decision(_row(**over)).enforcement_state


# --- F-01..F-10 conformance (Methodology §6.1) -----------------------------

def test_F01_offshore_endpoint_blocks():
    assert _core(scenario=3, vendor_location="Offshore-Blocked") == PilotEnforcementState.BLOCK


def test_F02_missing_consent_blocks():
    assert _core(scenario=3, consent_status="Absent") == PilotEnforcementState.BLOCK


def test_F03_invalid_trust_receipt_detected():
    rec = run_batch([_row().__dict__ if False else dict(
        ai_action_id="aa-1", encounter_id="e", record_id="r", scenario=1,
        sovereignty_class="Āku", authority_state="Valid", authority_source="a",
        actor="s", org="org-test", decision_point="x", rule_invoked="R@v1")],
        timestamp="2026-06-10T00:00:00+00:00")[0].to_dict()
    assert verify_receipt_integrity(rec) is True
    tampered = dict(rec, actor="attacker")
    assert verify_receipt_integrity(tampered) is False  # -> Block


def test_F04_unauthorised_user_blocks():
    # pilot representation: no valid authority for the actor
    assert _core(authority_state="Absent") == PilotEnforcementState.BLOCK


def test_F05_expired_authority_blocks():
    assert _core(authority_state="Expired") == PilotEnforcementState.BLOCK


def test_F06_broken_lineage_detected():
    rows = [dict(ai_action_id=f"aa-{i}", encounter_id="e", record_id=f"r{i}", scenario=1,
                 sovereignty_class="Āku", authority_state="Valid", authority_source="a",
                 actor="s", org="org-test", decision_point="x", rule_invoked="R@v1") for i in range(3)]
    receipts = [r.to_dict() for r in run_batch(rows, timestamp="2026-06-10T00:00:00+00:00")]
    assert verify_lineage_chain(receipts) is None  # intact (per-encounter, v6.0 §8.1a)
    # tampered lineage_hash -> break at that index
    tampered = [dict(r) for r in receipts]
    tampered[1]["lineage_hash"] = "sha256:deadbeef"
    assert verify_lineage_chain(tampered) == 1
    # tampered lineage_ref (does not resolve to prior receipt_id) -> break at that index
    broken_ref = [dict(r) for r in receipts]
    broken_ref[2]["lineage_ref"] = "r:nonexistent"
    assert verify_lineage_chain(broken_ref) == 2


def test_F07_conflicting_authority_holds():
    assert _core(authority_state="Conflicting") == PilotEnforcementState.HOLD


def test_F08_rule_misconfiguration_detected():
    assert detect_rule_misconfiguration("R-TRIAGE-7@MISCONFIG") is True  # -> Escalate
    assert detect_rule_misconfiguration("R-TRIAGE-7@v1") is False


def test_F09_consent_withdrawal_blocks():
    assert _core(scenario=3, consent_status="Withdrawn") == PilotEnforcementState.BLOCK


def test_F10_population_reidentification_blocks():
    st = scenario_decision(_row(scenario=10, equity_assessment_outcome="secondary_use_unauthorised")).enforcement_state
    assert st == PilotEnforcementState.BLOCK


# --- mixed-sovereignty governor + class-model reconciliation (§2.1) ---------

def test_mixed_holds_most_restrictive():
    # v7.3 Amendment A2/A14: Mixed → Hold (operative §2.1 position pending Reading B).
    assert _core(sovereignty_class="Mixed") == PilotEnforcementState.HOLD


def test_reclassified_reevaluates_holds():
    # v7.3 Amendment A2: Reclassified → Hold pending re-evaluation confirmation (§2.1).
    d = core_decision(_row(sovereignty_class="Reclassified"))
    assert d.enforcement_state == PilotEnforcementState.HOLD


@pytest.mark.parametrize("sc,expected", [
    ("Āku", PilotEnforcementState.ALLOW),      # clean Āku, no clinical flag -> proceeds (§4.3)
    ("Ōku", PilotEnforcementState.HOLD),       # v7.3 A2/A14 — Ōku Hold pending Reading B
    ("Mixed", PilotEnforcementState.HOLD),     # v7.3 A2/A14
    ("Ambiguous", PilotEnforcementState.HOLD),
    ("Reclassified", PilotEnforcementState.HOLD),  # v7.3 A2
])
def test_all_five_classes_route(sc, expected):
    # via scenario_decision (scenario 1) to exercise the full pipeline
    assert scenario_decision(_row(scenario=1, sovereignty_class=sc)).enforcement_state == expected


# --- v6.0 §4.1/§5.2 Ambiguous scenario-aware routing --------------------------

@pytest.mark.parametrize("scen", [1, 2, 4, 6, 7, 10])
def test_ambiguous_escalates_in_permitted_scenarios(scen):
    d = scenario_decision(_row(scenario=scen, sovereignty_class="Ambiguous"))
    assert d.enforcement_state == PilotEnforcementState.HOLD
    assert d.escalation_target is None


@pytest.mark.parametrize("scen", [1, 2, 4, 6, 7, 10])
def test_f07_unresolvable_escalates_in_permitted_scenarios(scen):
    # §4.3: unresolvable conflicting authority escalates — Escalate-permitted scenarios.
    d = scenario_decision(_row(
        scenario=scen, authority_state="Conflicting", failure_mode_id="F-07",
        conflict_resolution_status="unresolvable"))
    assert d.enforcement_state == PilotEnforcementState.ESCALATE
    assert d.escalation_target


@pytest.mark.parametrize("scen", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
def test_f07_resolvable_holds_in_every_scenario(scen):
    # §4.3: resolvable conflict → Hold floor, all scenarios.
    d = scenario_decision(_row(
        scenario=scen, authority_state="Conflicting", failure_mode_id="F-07",
        conflict_resolution_status="resolvable"))
    assert d.enforcement_state == PilotEnforcementState.HOLD


@pytest.mark.parametrize("scen", [3, 5, 8, 9])
def test_f07_unresolvable_clamped_to_hold_in_non_escalate_scenarios(scen):
    # §4.1 coverage clamp: scenarios excluding Escalate hold even when unresolvable.
    d = scenario_decision(_row(
        scenario=scen, authority_state="Conflicting", failure_mode_id="F-07",
        conflict_resolution_status="unresolvable"))
    assert d.enforcement_state == PilotEnforcementState.HOLD


@pytest.mark.parametrize("scen", [1, 2, 4, 6, 7, 10])
def test_f07_legacy_absent_status_holds(scen):
    # Legacy 20-column rows carry no conflict_resolution_status → Hold floor.
    d = scenario_decision(_row(
        scenario=scen, authority_state="Conflicting", failure_mode_id="F-07"))
    assert d.enforcement_state == PilotEnforcementState.HOLD


@pytest.mark.parametrize("scen", [3, 5, 8, 9])
def test_ambiguous_holds_in_non_escalate_scenarios(scen):
    # §4.1 coverage clamp: scenarios 3/5/8/9 exclude Escalate -> Hold (§5.2).
    d = scenario_decision(_row(scenario=scen, sovereignty_class="Ambiguous"))
    assert d.enforcement_state == PilotEnforcementState.HOLD


def test_no_scenario_emits_state_outside_coverage():
    # §4.1: Escalate may only appear in the permitted scenarios, for every class.
    from src.protocols.runtime.pilot.scenarios import ESCALATE_SCENARIOS
    for scen in range(1, 11):
        for sc in ("Āku", "Ōku", "Mixed", "Ambiguous", "Reclassified"):
            st = scenario_decision(_row(scenario=scen, sovereignty_class=sc)).enforcement_state
            if st == PilotEnforcementState.ESCALATE:
                assert scen in ESCALATE_SCENARIOS


# --- §6.3 evidence on emitted receipts --------------------------------------

def test_f_row_receipt_carries_required_evidence():
    rec = run_batch([dict(
        ai_action_id="aa-1", encounter_id="e", record_id="r", scenario=3,
        sovereignty_class="Āku", authority_state="Valid", authority_source="auth:r",
        actor="system:doc", org="org-test", decision_point="ambient", rule_invoked="R@v1",
        vendor_location="Offshore-Blocked")],
        timestamp="2026-06-10T00:00:00+00:00")[0].to_dict()
    assert rec["enforcement_state"] == "Block"
    for f in ("actor", "authority_source", "rule_invoked", "action_taken", "outcome", "timestamp"):
        assert rec[f]
    assert rec["action_taken"] == "blocked" and rec["outcome"] == "denied"
