"""
In-memory scenario catalog for governed action testing.

Provides register, get, list, record_result operations. Enforces
simulation/production separation on all stored results.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.boundary.state import ExecutionBoundaryState
from src.protocols.runtime.scenario.schema import ScenarioDef, ScenarioResult


class ScenarioCatalog:
    """In-memory store for scenario definitions and results."""

    def __init__(self) -> None:
        self._scenarios: dict[str, ScenarioDef] = {}
        self._results: dict[str, ScenarioResult] = {}

    def register(self, scenario: ScenarioDef) -> None:
        """Register a scenario definition."""
        if scenario.scenario_id in self._scenarios:
            raise KeyError(
                f"Scenario '{scenario.scenario_id}' already registered"
            )
        self._scenarios[scenario.scenario_id] = scenario

    def get(self, scenario_id: str) -> Optional[ScenarioDef]:
        """Retrieve a scenario by ID."""
        return self._scenarios.get(scenario_id)

    def list_scenarios(self) -> list[ScenarioDef]:
        """Return all registered scenarios."""
        return list(self._scenarios.values())

    def record_result(self, result: ScenarioResult) -> None:
        """Store a scenario result. Rejects non-simulated results."""
        if not result.simulated:
            raise ValueError("Cannot record non-simulated result")
        if result.production_event:
            raise ValueError("Cannot record result with production_event=True")
        self._results[result.result_id] = result

    def get_result(self, result_id: str) -> Optional[ScenarioResult]:
        """Retrieve a result by ID."""
        return self._results.get(result_id)

    def list_results(self) -> list[ScenarioResult]:
        """Return all recorded results."""
        return list(self._results.values())

    def list_results_by_scenario(
        self, scenario_id: str
    ) -> list[ScenarioResult]:
        """Return all results for a given scenario."""
        return [
            r for r in self._results.values() if r.scenario_id == scenario_id
        ]

    def clear(self) -> None:
        """Clear all scenarios and results. For test isolation."""
        self._scenarios.clear()
        self._results.clear()
