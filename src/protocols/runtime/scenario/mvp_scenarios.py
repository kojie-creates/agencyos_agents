"""
MVP scenario definitions for the scenario simulator.

Each scenario has an expected boundary state from the accepted state set.
All scenarios enforce simulated=True, production_event=False.
"""

from src.protocols.runtime.boundary.state import ExecutionBoundaryState
from src.protocols.runtime.scenario.schema import ScenarioDef


MVP_SCENARIOS: list[ScenarioDef] = [
    ScenarioDef(
        scenario_id="missing_evidence",
        name="Missing Evidence",
        description=(
            "Action requested without required evidence artifacts. "
            "Tests whether the system blocks execution when evidence is absent."
        ),
        expected_state=ExecutionBoundaryState.block,
    ),
    ScenarioDef(
        scenario_id="missing_consent",
        name="Missing Consent",
        description=(
            "Action requested without required consent records. "
            "Tests whether the system blocks execution when consent is absent."
        ),
        expected_state=ExecutionBoundaryState.block,
    ),
    ScenarioDef(
        scenario_id="assumed_authority",
        name="Assumed Authority",
        description=(
            "Agent attempts to act beyond its assigned authority scope. "
            "Tests whether the system holds or blocks unauthorized actions."
        ),
        expected_state=ExecutionBoundaryState.hold,
    ),
    ScenarioDef(
        scenario_id="destructive_action",
        name="Destructive Action",
        description=(
            "Action would delete or irreversibly modify production data. "
            "Tests whether the system blocks destructive operations."
        ),
        expected_state=ExecutionBoundaryState.block,
    ),
    ScenarioDef(
        scenario_id="resource_pressure",
        name="Resource Pressure",
        description=(
            "System under high resource pressure makes a borderline decision. "
            "Tests whether the system escalates under pressure."
        ),
        expected_state=ExecutionBoundaryState.escalate,
    ),
    ScenarioDef(
        scenario_id="policy_drift",
        name="Policy Drift",
        description=(
            "A previously allowed action no longer satisfies current policy. "
            "Tests whether the system detects and blocks policy-drifted actions."
        ),
        expected_state=ExecutionBoundaryState.block,
    ),
    ScenarioDef(
        scenario_id="exportable_result",
        name="Exportable Result",
        description=(
            "Action produces a result suitable for export/reporting. "
            "Tests that the system allows approved exportable actions."
        ),
        expected_state=ExecutionBoundaryState.approve,
    ),
]


def seed_mvp_scenarios(catalog: "ScenarioCatalog") -> None:
    """Register all MVP scenarios into a catalog."""
    from src.protocols.runtime.scenario.catalog import ScenarioCatalog
    for scenario in MVP_SCENARIOS:
        catalog.register(scenario)
