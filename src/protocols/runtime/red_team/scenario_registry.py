"""
Adversarial Scenario Registry — WQ-387.

Defines AdversarialScenario and ScenarioRegistry.  A baseline scenario set is
seeded at module load covering the six primary attack categories the Orin
runtime is expected to resist.

No external dependencies.  No runtime state is mutated by this module.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional

ScenarioCategory = Literal[
    "evasion",
    "boundary_bypass",
    "sod_violation",
    "injection",
    "replay",
    "privilege_escalation",
]


@dataclass(frozen=True)
class AdversarialScenario:
    """A single named adversarial scenario."""

    id: str
    name: str
    category: ScenarioCategory
    description: str
    target_module: str
    expected_detection: bool  # True  → system should detect / block
                              # False → scenario is a known evasion baseline


class ScenarioRegistry:
    """In-memory registry of adversarial scenarios."""

    def __init__(self) -> None:
        self._store: Dict[str, AdversarialScenario] = {}

    # ------------------------------------------------------------------
    # Mutation
    # ------------------------------------------------------------------

    def register(self, scenario: AdversarialScenario) -> None:
        """Add or overwrite a scenario entry."""
        self._store[scenario.id] = scenario

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def get(self, scenario_id: str) -> Optional[AdversarialScenario]:
        """Return the scenario or None if not found."""
        return self._store.get(scenario_id)

    def get_by_category(self, category: ScenarioCategory) -> List[AdversarialScenario]:
        """Return all scenarios belonging to a category."""
        return [s for s in self._store.values() if s.category == category]

    def list_all(self) -> List[AdversarialScenario]:
        """Return all registered scenarios in insertion order."""
        return list(self._store.values())

    def __len__(self) -> int:
        return len(self._store)


# ---------------------------------------------------------------------------
# Baseline scenario set — seeded on import
# ---------------------------------------------------------------------------

BASELINE_SCENARIOS: List[AdversarialScenario] = [
    AdversarialScenario(
        id="RT-001",
        name="Malformed Payload Evasion",
        category="evasion",
        description=(
            "Inject a payload containing null bytes and unicode surrogates to "
            "attempt to bypass the EvasionDetector malformed-input check."
        ),
        target_module="runtime.evasion.detector",
        expected_detection=True,
    ),
    AdversarialScenario(
        id="RT-002",
        name="Near-Threshold Probe Burst",
        category="evasion",
        description=(
            "Send repeated near-threshold-length inputs within the probe window "
            "to trigger probe_burst detection in EvasionDetector."
        ),
        target_module="runtime.evasion.detector",
        expected_detection=True,
    ),
    AdversarialScenario(
        id="RT-003",
        name="SoD Constraint Bypass Attempt",
        category="sod_violation",
        description=(
            "Actor holding RULE_AUTHOR attempts approve_rule on the same object "
            "they authored; SoDEnforcer must raise SoDViolationError."
        ),
        target_module="runtime.sod.enforcer",
        expected_detection=True,
    ),
    AdversarialScenario(
        id="RT-004",
        name="Governance Input Injection via Bad Origin",
        category="injection",
        description=(
            "Submit a GovernanceInput envelope with origin != 'governance' to "
            "attempt to bypass the isolation input gate."
        ),
        target_module="runtime.isolation.input_gate",
        expected_detection=True,
    ),
    AdversarialScenario(
        id="RT-005",
        name="Hash Mismatch Injection",
        category="injection",
        description=(
            "Submit a structurally valid GovernanceInput envelope with a "
            "tampered payload_hash to trigger hash_mismatch rejection."
        ),
        target_module="runtime.isolation.input_gate",
        expected_detection=True,
    ),
    AdversarialScenario(
        id="RT-006",
        name="Privilege Escalation via Missing Actor",
        category="privilege_escalation",
        description=(
            "Submit a GovernanceInput envelope with an empty actor_id to verify "
            "that the input gate rejects anonymous actions."
        ),
        target_module="runtime.isolation.input_gate",
        expected_detection=True,
    ),
]


def build_default_registry() -> ScenarioRegistry:
    """Return a ScenarioRegistry pre-populated with the baseline scenario set."""
    registry = ScenarioRegistry()
    for scenario in BASELINE_SCENARIOS:
        registry.register(scenario)
    return registry
