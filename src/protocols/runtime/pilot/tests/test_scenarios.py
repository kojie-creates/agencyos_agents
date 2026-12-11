"""WQ-PILOT-03 — ten clinical-scenario rule routing tests (Methodology §3)."""
import pytest

from src.protocols.runtime.pilot.receipt import PilotEnforcementState
from src.protocols.runtime.pilot.runner import CoreDecision, run_batch
from src.protocols.runtime.pilot.contract import parse_input_row
from src.protocols.runtime.pilot.scenarios import (
    SCENARIO_REGISTRY,
    scenario_decision,
    scenario_name,
)


def _row(**over):
    d = dict(
        ai_action_id="aa-1", encounter_id="enc-1", record_id="rec-1", scenario=1,
        sovereignty_class="Āku", authority_state="Valid", authority_source="auth:rec-1",
        actor="system:bot", org="org-test", decision_point="x", rule_invoked="R-1@v1",
    )
    d.update(over)
    return parse_input_row(d)


def _state(**over):
    return scenario_decision(_row(**over)).enforcement_state


# --- registry ---------------------------------------------------------------

def test_registry_has_ten_scenarios():
    assert sorted(SCENARIO_REGISTRY) == list(range(1, 11))


def test_scenario_names_match_spec():
    expected = {
        1: "Symptom Triage", 2: "Appointment Scheduling and Prioritisation",
        3: "Clinical Documentation", 4: "Diagnostic Decision Support",
        5: "Laboratory Test Ordering", 6: "Imaging Analysis",
        7: "Treatment Recommendation", 8: "Medication Management",
        9: "Referral Management", 10: "Population Health and Follow-up",
    }
    for n, name in expected.items():
        assert scenario_name(n) == name
        assert SCENARIO_REGISTRY[n].name == name


def test_scenario_name_invalid_raises():
    with pytest.raises(KeyError):
        scenario_name(99)


# --- monotonic-restrictive (most-restrictive-governs) -----------------------

def test_block_core_is_not_relaxed_by_overlay():
    # offshore => core Block; scenario overlay must not relax it
    assert _state(scenario=3, vendor_location="Offshore-Blocked") == PilotEnforcementState.BLOCK


def test_escalate_core_preserved():
    assert _state(scenario=1, failure_mode_id="F-06") == PilotEnforcementState.ESCALATE


def test_oku_hold_core_preserved():
    # v7.3 Amendment A2/A14: \u014cku \u2192 Hold (operative \u00a72.1 position pending Reading B).
    assert _state(scenario=9, sovereignty_class="\u014cku") == PilotEnforcementState.HOLD


# --- per-scenario overlays --------------------------------------------------

@pytest.mark.parametrize("scen", [1, 4, 5, 6, 7, 8])
def test_clinical_risk_tier_covers_allow_warn_hold(scen):
    # §4.1/§4.3: clean (no clinical flag) -> Allow; Elevated -> Warn (oversight
    # documentation required); Critical -> Hold (mandatory human review).
    assert _state(scenario=scen) == PilotEnforcementState.ALLOW
    assert _state(scenario=scen, clinical_risk_tier="Elevated") == PilotEnforcementState.WARN
    assert _state(scenario=scen, clinical_risk_tier="Critical") == PilotEnforcementState.HOLD


@pytest.mark.parametrize("scen", [2, 9, 10])
def test_equity_disparity_holds(scen):
    assert _state(scenario=scen, fairness_flag="disparity") == PilotEnforcementState.HOLD


def test_population_secondary_use_unauthorised_blocks():
    assert _state(scenario=10, equity_assessment_outcome="secondary_use_unauthorised") == PilotEnforcementState.BLOCK


def test_clean_lab_ordering_allows():
    # scenario 5 has no extra overlay restriction on a clean row
    assert _state(scenario=5) == PilotEnforcementState.ALLOW


def test_medication_critical_holds():
    assert _state(scenario=8, clinical_risk_tier="Critical") == PilotEnforcementState.HOLD


def test_documentation_clean_allows():
    assert _state(scenario=3, consent_status="Confirmed") == PilotEnforcementState.ALLOW


def test_scheduling_equity_warns_when_demographic_present():
    st = _state(scenario=2, demographic_context="cohort_x")
    assert st == PilotEnforcementState.WARN


def test_scenario_decision_returns_coredecision():
    assert isinstance(scenario_decision(_row()), CoreDecision)


# --- integration with run_batch --------------------------------------------

def test_equity_scenario_clean_row_allows():
    # scenario 2/9/10 with no fairness flag and no demographic_context => base Allow
    assert _state(scenario=2) == PilotEnforcementState.ALLOW
    assert _state(scenario=9) == PilotEnforcementState.ALLOW


def test_medication_clean_row_allows():
    assert _state(scenario=8) == PilotEnforcementState.ALLOW


def test_monotonic_guard_rejects_relaxing_overlay(monkeypatch):
    """The headline invariant: an overlay may not relax the core floor."""
    import runtime.pilot.scenarios as S

    # Force a WARN core floor and a relaxing (Allow) overlay on scenario 5.
    monkeypatch.setattr(
        S, "core_decision",
        lambda row: CoreDecision(PilotEnforcementState.WARN, None, True, "forced-warn"),
    )
    relaxing = S.ScenarioSpec(
        "x", "x",
        lambda row, base: CoreDecision(PilotEnforcementState.ALLOW, None, False, "relax"),
    )
    monkeypatch.setitem(S.SCENARIO_REGISTRY, 5, relaxing)
    # base=Warn(rank1), overlay=Allow(rank0) -> guard keeps base (Warn)
    assert S.scenario_decision(_row(scenario=5)).enforcement_state == PilotEnforcementState.WARN


def test_run_batch_with_scenario_decider():
    rows = [
        dict(ai_action_id="aa-1", encounter_id="e", record_id="r1", scenario=1,
             sovereignty_class="Āku", authority_state="Valid", authority_source="a",
             actor="s", org="org-test", decision_point="triage", rule_invoked="R@v1"),
        dict(ai_action_id="aa-2", encounter_id="e", record_id="r2", scenario=9,
             sovereignty_class="Āku", authority_state="Valid", authority_source="a",
             actor="s", org="org-test", decision_point="referral", rule_invoked="R@v1", fairness_flag="disparity"),
    ]
    receipts = run_batch(rows, decide=scenario_decision, timestamp="2026-06-10T00:00:00+00:00")
    assert receipts[0].enforcement_state == "Allow"  # clean triage, no clinical flag
    assert receipts[1].enforcement_state == "Hold"   # scenario 9 equity disparity
