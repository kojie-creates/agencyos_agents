"""
WQ-UNI-042 — Temporal Validity Engine: Validity Window Schema

Defines the temporal validity window dataclass used across all
compliance, cryptographic, and governance validity evaluations.

Every validity output must include:
  - valid_from: ISO8601 datetime when validity begins
  - valid_until: ISO8601 datetime when validity expires (None = indefinite)
  - evaluated_at: ISO8601 datetime of evaluation
  - condition: VALID | EXPIRED | DEPRECATED | NOT_YET_VALID
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class ValidityCondition(str, Enum):
    """
    Closed taxonomy of validity conditions.

    VALID:         Within temporal validity window
    EXPIRED:       Past valid_until date
    DEPRECATED:    Past sunset date but before hard deadline
    NOT_YET_VALID: Before valid_from date
    """
    VALID = "valid"
    EXPIRED = "expired"
    DEPRECATED = "deprecated"
    NOT_YET_VALID = "not_yet_valid"


VALIDITY_CONDITIONS = frozenset({
    ValidityCondition.VALID,
    ValidityCondition.EXPIRED,
    ValidityCondition.DEPRECATED,
    ValidityCondition.NOT_YET_VALID,
})


@dataclass(frozen=True)
class TemporalValidityWindow:
    """
    Temporal validity window for any compliance, cryptographic, or governance state.

    Fields:
        valid_from: ISO8601 datetime when validity begins
        valid_until: ISO8601 datetime when validity expires (None = indefinite)
        evaluated_at: ISO8601 datetime of evaluation
        condition: Validity condition at evaluation time
        entity_id: Identifier of the entity being evaluated
        entity_type: Type of entity (e.g., "framework", "algorithm", "rule", "workflow")
    """
    valid_from: str
    valid_until: Optional[str]
    evaluated_at: str
    condition: ValidityCondition
    entity_id: str
    entity_type: str

    @property
    def is_valid(self) -> bool:
        """True if condition is VALID."""
        return self.condition == ValidityCondition.VALID

    @property
    def is_expired(self) -> bool:
        """True if condition is EXPIRED."""
        return self.condition == ValidityCondition.EXPIRED

    @property
    def is_deprecated(self) -> bool:
        """True if condition is DEPRECATED."""
        return self.condition == ValidityCondition.DEPRECATED

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
            "evaluated_at": self.evaluated_at,
            "condition": self.condition.value,
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
        }


@dataclass(frozen=True)
class ValidityReport:
    """
    Aggregated validity report for a multi-entity evaluation run.

    Fields:
        report_id: Unique report identifier
        evaluated_at: ISO8601 timestamp of evaluation
        total_entities: Total number of entities evaluated
        valid_count: Number of entities with VALID condition
        expired_count: Number of entities with EXPIRED condition
        deprecated_count: Number of entities with DEPRECATED condition
        not_yet_valid_count: Number of entities with NOT_YET_VALID condition
        validity_windows: List of TemporalValidityWindow for each entity
    """
    report_id: str
    evaluated_at: str
    total_entities: int
    valid_count: int
    expired_count: int
    deprecated_count: int
    not_yet_valid_count: int
    validity_windows: list[TemporalValidityWindow]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "report_id": self.report_id,
            "evaluated_at": self.evaluated_at,
            "total_entities": self.total_entities,
            "valid_count": self.valid_count,
            "expired_count": self.expired_count,
            "deprecated_count": self.deprecated_count,
            "not_yet_valid_count": self.not_yet_valid_count,
            "validity_windows": [w.to_dict() for w in self.validity_windows],
        }
