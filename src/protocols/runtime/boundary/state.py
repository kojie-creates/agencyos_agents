"""
Execution boundary state primitives for governed action lifecycle.

Defines ExecutionBoundaryState enum, SimulationMode enum, and BoundaryResult
frozen dataclass. These are the reusable building blocks for enforcement,
simulation, receipt, and dashboard layers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class ExecutionBoundaryState(str, Enum):
    """Auditable control decision for one action at an execution boundary."""

    observe = "observe"
    hold = "hold"
    block = "block"
    approve = "approve"
    escalate = "escalate"
    override = "override"
    deny = "deny"


class SimulationMode(str, Enum):
    """Whether a boundary result represents production, simulation, or replay."""

    production = "production"
    simulated = "simulated"
    replay = "replay"


@dataclass(frozen=True)
class BoundaryResult:
    """Immutable result of evaluating one action against an execution boundary.

    Fields:
        state:              ExecutionBoundaryState  -- the control decision
        reason_code:        str                     -- machine-readable code (e.g. "POLICY_VIOLATION")
        reason:             str | None              -- human-readable explanation
        next_action:        str | None              -- required next step (e.g. "escalate_to_human")
        source_rule_refs:   tuple[str, ...]         -- rule/policy references that produced this result
        decision_id:        str                     -- identifies the decision being evaluated
        mode:               SimulationMode          -- production, simulated, or replay
        created_at:         datetime                -- UTC timestamp of the evaluation
    """

    state: ExecutionBoundaryState
    reason_code: str
    reason: Optional[str]
    next_action: Optional[str]
    source_rule_refs: tuple[str, ...]
    decision_id: str
    mode: SimulationMode
    created_at: datetime

    def __post_init__(self) -> None:
        if not self.reason_code:
            raise ValueError("reason_code must be non-empty")
        if not self.decision_id:
            raise ValueError("decision_id must be non-empty")

    def to_dict(self) -> dict:
        """Return a JSON-safe dict representation."""
        created_at_val = self.created_at
        if isinstance(created_at_val, datetime):
            created_at_str = created_at_val.isoformat()
        else:
            created_at_str = str(created_at_val)
        return {
            "state": self.state.value,
            "reason_code": self.reason_code,
            "reason": self.reason,
            "next_action": self.next_action,
            "source_rule_refs": list(self.source_rule_refs),
            "decision_id": self.decision_id,
            "mode": self.mode.value,
            "created_at": created_at_str,
        }

    def for_export(self) -> dict:
        """Return export dict (identical to to_dict for now; may gain hashes later)."""
        return self.to_dict()
