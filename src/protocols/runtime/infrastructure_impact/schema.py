"""
Schema types for Infrastructure & Resource Impact Engine — WQ-UNI-055.

Design decisions:
  - InfrastructureImpactInput is frozen so a single input object cannot be
    mutated between validation and evaluation, preserving determinism.
  - InfrastructureImpactResult carries a trace_id and evaluated_at for full
    temporal traceability — every result can be replayed or audited.
  - InfrastructureImpactViolation wraps a reason string so callers can catch
    it and surface a structured failure without parsing exception messages.
  - All valid enumeration values are declared as module-level constants so
    engine and test code reference the same source of truth.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


# ---------------------------------------------------------------------------
# Valid enumeration values — authoritative constants for this module
# ---------------------------------------------------------------------------

VALID_COMPUTE_SCALES = frozenset({"small", "medium", "large", "hyperscale"})

VALID_ENERGY_TIERS = frozenset({"negligible", "low", "moderate", "high", "critical"})

VALID_INFRASTRUCTURE_SECTORS = frozenset(
    {"energy", "transport", "health", "finance", "water", "telecom", "defence"}
)

VALID_IMPACT_LEVELS = ("none", "low", "significant", "critical")

# Sectors that trigger an elevation of impact_level by one step
ELEVATION_SECTORS = frozenset({"energy", "transport", "health", "defence", "water"})


# ---------------------------------------------------------------------------
# Input type
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class InfrastructureImpactInput:
    """
    All data required to evaluate an AI system's infrastructure externalities.

    Attributes:
      system_id             -- identifier of the AI system under evaluation
      compute_scale         -- one of VALID_COMPUTE_SCALES
      energy_tier           -- one of VALID_ENERGY_TIERS
      infrastructure_sectors -- zero or more sectors from VALID_INFRASTRUCTURE_SECTORS
      evaluated_at          -- ISO-8601 timestamp establishing temporal validity

    All fields are required. No field may be absent, None, or set to an
    unrecognised value — any such condition results in a failure state.
    """
    system_id: str
    compute_scale: str
    energy_tier: str
    infrastructure_sectors: List[str]
    evaluated_at: str

    def __post_init__(self) -> None:
        # Validate that list field is actually a list (frozen dataclass does not
        # enforce element types at construction time).
        if not isinstance(self.infrastructure_sectors, list):
            raise TypeError(
                f"infrastructure_sectors must be a list, got "
                f"{type(self.infrastructure_sectors).__name__}"
            )


# ---------------------------------------------------------------------------
# Output type
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class InfrastructureImpactResult:
    """
    Deterministic governance classification result for one AI system evaluation.

    Attributes:
      system_id                -- propagated from input for traceability
      impact_level             -- one of VALID_IMPACT_LEVELS
      triggered_policy_domains -- which national policy areas apply
      national_policy_flags    -- specific policy obligations triggered
      evaluated_at             -- propagated from input for temporal traceability
      trace_id                 -- unique identifier for this evaluation result
    """
    system_id: str
    impact_level: str
    triggered_policy_domains: List[str]
    national_policy_flags: List[str]
    evaluated_at: str
    trace_id: str


# ---------------------------------------------------------------------------
# Violation type
# ---------------------------------------------------------------------------

class InfrastructureImpactViolation(Exception):
    """
    Raised by InfrastructureImpactEngine.check() when inputs are missing,
    unrecognised, or result in an indeterminate state.

    Attributes:
      reason -- human-readable explanation of why evaluation cannot proceed
    """

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"Infrastructure impact evaluation failed: {reason}")
