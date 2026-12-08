"""
WQ-UNI-045 — Sector Coverage Enforcement Engine: Schema

Defines the schema for sector coverage enforcement.

Design constraints:
  - Closed taxonomy: Sectors cannot be extended without WQ item
  - Explicit mapping: No implicit assumptions or inferred sector coverage
  - Deterministic: All outputs are reproducible under identical conditions
  - Temporal validity: All outputs include temporal validity context
  - Failure on missing: Any missing sector results in a failure state
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class SectorType(str, Enum):
    """
    Closed taxonomy of sectors requiring governance coverage.

    Based on MIT gap analysis for uneven sector coverage.
    Cannot be extended without a new WQ item.
    """
    # Consumer-facing sectors
    CONSUMER_SERVICES = "consumer_services"
    RETAIL = "retail"
    HOSPITALITY = "hospitality"
    ENTERTAINMENT = "entertainment"

    # Labor-intensive industries
    MANUFACTURING = "manufacturing"
    AGRICULTURE = "agriculture"
    CONSTRUCTION = "construction"
    LOGISTICS = "logistics"

    # Critical infrastructure
    ENERGY = "energy"
    TRANSPORT = "transport"
    HEALTH = "health"
    FINANCE = "finance"
    WATER = "water"
    TELECOM = "telecom"
    DEFENCE = "defence"

    # Public sector
    GOVERNMENT = "government"
    EDUCATION = "education"
    PUBLIC_SAFETY = "public_safety"


SECTOR_TYPES = frozenset({
    SectorType.CONSUMER_SERVICES,
    SectorType.RETAIL,
    SectorType.HOSPITALITY,
    SectorType.ENTERTAINMENT,
    SectorType.MANUFACTURING,
    SectorType.AGRICULTURE,
    SectorType.CONSTRUCTION,
    SectorType.LOGISTICS,
    SectorType.ENERGY,
    SectorType.TRANSPORT,
    SectorType.HEALTH,
    SectorType.FINANCE,
    SectorType.WATER,
    SectorType.TELECOM,
    SectorType.DEFENCE,
    SectorType.GOVERNMENT,
    SectorType.EDUCATION,
    SectorType.PUBLIC_SAFETY,
})


@dataclass(frozen=True)
class SectorMapping:
    """
    Explicit mapping of an entity to its sector coverage.

    Fields:
        mapping_id: Unique identifier for this mapping
        entity_id: Identifier of the entity being mapped
        entity_type: Type of entity (e.g., "workflow", "agent", "system")
        sectors: List of sectors this entity operates in (must be explicit)
        mapped_by: Actor or system that created this mapping
        mapped_at: ISO8601 timestamp of mapping
        temporal_validity: Optional temporal validity context
    """
    mapping_id: str
    entity_id: str
    entity_type: str
    sectors: List[SectorType]
    mapped_by: str
    mapped_at: str
    temporal_validity: Optional[str] = None  # ISO8601 duration or range

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "mapping_id": self.mapping_id,
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
            "sectors": [s.value for s in self.sectors],
            "mapped_by": self.mapped_by,
            "mapped_at": self.mapped_at,
            "temporal_validity": self.temporal_validity,
        }


@dataclass(frozen=True)
class SectorCoverageViolation:
    """
    Violation raised when sector coverage is missing or invalid.

    Fields:
        violation_id: Unique identifier for this violation
        entity_id: Entity that triggered the violation
        violation_type: Type of violation (missing_sector, invalid_sector, etc.)
        missing_sectors: List of sectors that are missing (if applicable)
        reason: Human-readable explanation
        detected_at: ISO8601 timestamp of detection
        detected_by: Actor or system that detected the violation
    """
    violation_id: str
    entity_id: str
    violation_type: str
    missing_sectors: List[str]
    reason: str
    detected_at: str
    detected_by: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "violation_id": self.violation_id,
            "entity_id": self.entity_id,
            "violation_type": self.violation_type,
            "missing_sectors": self.missing_sectors,
            "reason": self.reason,
            "detected_at": self.detected_at,
            "detected_by": self.detected_by,
        }


@dataclass(frozen=True)
class SectorCoverageResult:
    """
    Result of sector coverage enforcement evaluation.

    Fields:
        result_id: Unique identifier for this result
        entity_id: Entity that was evaluated
        coverage_status: "covered" | "partial" | "missing"
        covered_sectors: List of sectors with coverage
        missing_sectors: List of sectors without coverage
        controls_enforced: List of sector-specific controls applied
        evaluated_at: ISO8601 timestamp of evaluation
        trace_id: Correlation to causal trace
        deterministic_hash: Hash for replay validation
    """
    result_id: str
    entity_id: str
    coverage_status: str
    covered_sectors: List[str]
    missing_sectors: List[str]
    controls_enforced: List[str]
    evaluated_at: str
    trace_id: str
    deterministic_hash: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "result_id": self.result_id,
            "entity_id": self.entity_id,
            "coverage_status": self.coverage_status,
            "covered_sectors": self.covered_sectors,
            "missing_sectors": self.missing_sectors,
            "controls_enforced": self.controls_enforced,
            "evaluated_at": self.evaluated_at,
            "trace_id": self.trace_id,
            "deterministic_hash": self.deterministic_hash,
        }
