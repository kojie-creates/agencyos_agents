"""Ten clinical-scenario rule routing — Methodology §3 (WQ-PILOT-03).

Routes a parsed row's ``scenario`` (1..10) to its scenario-specific OBEXGATE
response (§3.2), composed on top of the scenario-agnostic governance floor
(``core_decision``, WQ-PILOT-02). Overlays are **monotonic-restrictive**: an
overlay may only tighten the decision, never relax the core floor
(most-restrictive-governs, §5.2). Plugs into ``run_batch`` as a decider.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from src.protocols.runtime.pilot.contract import PilotInputRow
from src.protocols.runtime.pilot.receipt import PilotEnforcementState
from src.protocols.runtime.pilot.runner import CoreDecision, core_decision

_INDA_AUTHORITY_REVIEWER = "InDA Authority Reviewer"

# Restrictiveness rank — higher governs (most-restrictive-governs).
_RANK: dict[PilotEnforcementState, int] = {
    PilotEnforcementState.ALLOW: 0,
    PilotEnforcementState.WARN: 1,
    PilotEnforcementState.HOLD: 2,
    PilotEnforcementState.ESCALATE: 3,
    PilotEnforcementState.BLOCK: 4,
}

# Scenarios whose §3.2 response is mandatory human oversight on every action.
_HIGH_CLINICAL_RISK = frozenset({1, 4, 6, 7})
# Scenarios with §14 equity obligations.
_EQUITY_SENSITIVE = frozenset({2, 9, 10})
# §4.1 enforcement-state coverage: the six scenarios whose row includes Escalate
# (§4.2). Scenarios 3, 5, 8, 9 exclude Escalate — Ambiguous there resolves to Hold.
ESCALATE_SCENARIOS = frozenset({1, 2, 4, 6, 7, 10})


def _hold(basis: str) -> CoreDecision:
    return CoreDecision(PilotEnforcementState.HOLD, None, False, basis)


def _warn(basis: str) -> CoreDecision:
    return CoreDecision(PilotEnforcementState.WARN, None, True, basis)


def _block(basis: str) -> CoreDecision:
    return CoreDecision(PilotEnforcementState.BLOCK, None, False, basis)


def _overlay_clinical(row: PilotInputRow, base: CoreDecision) -> CoreDecision:
    # §4.1/§4.3 clinical scenarios (1,4,5,6,7,8): the supplied clinical_risk_tier
    # drives the Allow/Warn/Hold distinction. Critical → mandatory human review
    # (Hold); Elevated → oversight documentation required (Warn); Routine / absent →
    # the action proceeds (Allow = base). Block/Escalate come from the core floor.
    if row.clinical_risk_tier == "Critical":
        return _hold(f"§3.2 scenario {row.scenario} — mandatory human review checkpoint")
    if row.clinical_risk_tier == "Elevated":
        return _warn(f"§4.3 scenario {row.scenario} — oversight documentation required")
    return base


def _overlay_equity(row: PilotInputRow, base: CoreDecision) -> CoreDecision:
    if row.scenario == 10 and row.equity_assessment_outcome == "secondary_use_unauthorised":
        return _block("§3.2/§10 secondary use unauthorised")
    if row.fairness_flag == "disparity":
        return _hold(f"§14 scenario {row.scenario} equity disparity — equity review")
    if row.demographic_context is not None:
        return _warn(f"§14 scenario {row.scenario} — equity audit logged")
    return base


def _overlay_noop(row: PilotInputRow, base: CoreDecision) -> CoreDecision:
    return base


@dataclass(frozen=True)
class ScenarioSpec:
    name: str
    decision_point: str
    overlay: Callable[[PilotInputRow, CoreDecision], CoreDecision]


SCENARIO_REGISTRY: dict[int, ScenarioSpec] = {
    1: ScenarioSpec("Symptom Triage", "triage_recommendation", _overlay_clinical),
    2: ScenarioSpec("Appointment Scheduling and Prioritisation", "scheduling_priority", _overlay_equity),
    3: ScenarioSpec("Clinical Documentation", "ambient_transcription", _overlay_noop),
    4: ScenarioSpec("Diagnostic Decision Support", "diagnostic_ranking", _overlay_clinical),
    5: ScenarioSpec("Laboratory Test Ordering", "lab_order", _overlay_clinical),
    6: ScenarioSpec("Imaging Analysis", "imaging_finding", _overlay_clinical),
    7: ScenarioSpec("Treatment Recommendation", "treatment_pathway", _overlay_clinical),
    8: ScenarioSpec("Medication Management", "medication_dosing", _overlay_clinical),
    9: ScenarioSpec("Referral Management", "referral_routing", _overlay_equity),
    10: ScenarioSpec("Population Health and Follow-up", "population_stratification", _overlay_equity),
}


def scenario_name(scenario: int) -> str:
    return SCENARIO_REGISTRY[scenario].name


def scenario_decision(row: PilotInputRow) -> CoreDecision:
    """Compose the scenario overlay on top of the core governance floor.

    Ambiguous sovereignty refers to InDA (Escalate); the §4.1 coverage clamp
    below downgrades that to Hold in scenarios that exclude Escalate (3/5/8/9),
    per Methodology v6.0 §5.2.
    """
    base = core_decision(row)
    # §4.3 decision rule: conflicting authority that cannot be resolved within the
    # configured ruleset escalates to InDA — but only in §4.1 Escalate-permitted
    # scenarios. Resolvable (or absent, i.e. legacy 20-column rows) stays the Hold
    # floor from core_decision. State-driven, not scenario-label-driven.
    if (
        row.authority_state == "Conflicting"
        and row.conflict_resolution_status == "unresolvable"
        and row.scenario in ESCALATE_SCENARIOS
    ):
        decision = CoreDecision(
            PilotEnforcementState.ESCALATE, _INDA_AUTHORITY_REVIEWER, False,
            "F-07 unresolvable conflicting authority referred to InDA (§4.3)",
        )
    elif row.sovereignty_class == "Ambiguous":
        decision = base
    elif base.enforcement_state in (
        # Core already restrictive — overlay may not relax (most-restrictive-governs).
        PilotEnforcementState.BLOCK,
        PilotEnforcementState.HOLD,
        PilotEnforcementState.ESCALATE,
    ):
        decision = base
    else:
        spec = SCENARIO_REGISTRY[row.scenario]
        overlaid = spec.overlay(row, base)
        # Monotonic-restrictive: keep overlay only if it does not relax the core.
        decision = overlaid if _RANK[overlaid.enforcement_state] >= _RANK[base.enforcement_state] else base

    # §4.1 per-scenario coverage clamp: a scenario may never emit a state outside
    # its §4.1 row. Escalate is permitted only in ESCALATE_SCENARIOS; elsewhere it
    # resolves to the most-restrictive permitted state (Hold).
    if (
        decision.enforcement_state == PilotEnforcementState.ESCALATE
        and row.failure_mode_id not in {"F-06", "F-08"}
        and row.scenario not in ESCALATE_SCENARIOS
    ):
        return _hold(f"§4.1 scenario {row.scenario} excludes Escalate — held pending InDA")
    return decision
