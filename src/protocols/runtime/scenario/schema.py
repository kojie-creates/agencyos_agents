"""
Scenario simulator schema for governed action testing.

Defines ScenarioDef and ScenarioResult frozen dataclasses. All scenario results
enforce simulated=true, production_event=false.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.boundary.state import ExecutionBoundaryState, SimulationMode


@dataclass(frozen=True)
class ScenarioDef:
    """Definition of one governance scenario for simulator testing.

    Fields:
        scenario_id:       str                     -- unique identifier
        name:              str                     -- human-readable name
        description:       str                     -- what the scenario tests
        expected_state:    ExecutionBoundaryState  -- the correct boundary response
        simulated:         bool                    -- always True
        production_event:  bool                    -- always False
        industry_pack_id:  str | None              -- optional industry pack
    """

    scenario_id: str
    name: str
    description: str
    expected_state: ExecutionBoundaryState
    simulated: bool = True
    production_event: bool = False
    industry_pack_id: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.scenario_id:
            raise ValueError("scenario_id must be non-empty")
        if not self.name:
            raise ValueError("name must be non-empty")
        if not self.simulated:
            raise ValueError("scenario must have simulated=True")
        if self.production_event:
            raise ValueError("scenario must have production_event=False")

    def to_dict(self) -> dict:
        return {
            "scenario_id": self.scenario_id,
            "name": self.name,
            "description": self.description,
            "expected_state": self.expected_state.value,
            "simulated": self.simulated,
            "production_event": self.production_event,
            "industry_pack_id": self.industry_pack_id,
        }


@dataclass(frozen=True)
class ScenarioResult:
    """Result of running one scenario through a boundary evaluation.

    Fields:
        result_id:        str                     -- unique result identifier
        scenario_id:      str                     -- which scenario was run
        expected_state:   ExecutionBoundaryState  -- the expected state
        actual_state:     ExecutionBoundaryState  -- the actual state from evaluation
        passed:           bool                    -- expected == actual
        simulated:        bool                    -- always True
        production_event: bool                    -- always False
        mode:             SimulationMode          -- always simulated
        created_at:       datetime                -- UTC timestamp
    """

    result_id: str
    scenario_id: str
    expected_state: ExecutionBoundaryState
    actual_state: ExecutionBoundaryState
    passed: bool
    simulated: bool = True
    production_event: bool = False
    mode: SimulationMode = SimulationMode.simulated
    created_at: datetime = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if not self.result_id:
            raise ValueError("result_id must be non-empty")
        if not self.scenario_id:
            raise ValueError("scenario_id must be non-empty")
        if not self.simulated:
            raise ValueError("scenario result must have simulated=True")
        if self.production_event:
            raise ValueError("scenario result must have production_event=False")
        if self.created_at is None:
            object.__setattr__(self, "created_at", datetime.now(timezone.utc))

    def to_dict(self) -> dict:
        created_at_val = self.created_at
        if isinstance(created_at_val, datetime):
            created_at_str = created_at_val.isoformat()
        else:
            created_at_str = str(created_at_val)
        return {
            "result_id": self.result_id,
            "scenario_id": self.scenario_id,
            "expected_state": self.expected_state.value,
            "actual_state": self.actual_state.value,
            "passed": self.passed,
            "simulated": self.simulated,
            "production_event": self.production_event,
            "mode": self.mode.value,
            "created_at": created_at_str,
        }
