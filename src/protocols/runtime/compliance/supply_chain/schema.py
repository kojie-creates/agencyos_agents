# WQ-UNI-377
"""
WQ-UNI-377 — NIS2 Article 18 Supply Chain Risk Management Schema.

Defines frozen dataclasses and enumerations for NIS2 Article 18 supply chain
obligations: supplier risk register, security requirements catalog,
subcontractor chain mapping, supplier security posture monitoring, and
supply chain incident escalation.

Admissibility rules enforced:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. All records carry recorded_at ISO8601 UTC timestamp.
  4. No recursive data structures — subcontractor depth is bounded.
  5. Deterministic outputs — identical inputs produce identical outputs.

NIS2 Article 18 obligations addressed:
  - Art 18(1): Supply chain risk management measures
  - Art 18(4): Subcontractor chain accountability
  - Art 18(1)(b): Measures to ensure supply chain security
  - Art 18(1)(a): Classification of digital supply chain dependencies
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import List, Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class SupplierCriticalityLevel(str, enum.Enum):
    """
    NIS2 supplier criticality classification.

    Values:
        essential — NIS2 Art 17 essential entity designation
        important  — NIS2 Art 17 important entity designation
        standard   — Below NIS2 threshold
    """
    essential = "essential"
    important = "important"
    standard = "standard"


class DependencyChainDepth(str, enum.Enum):
    """
    Depth of supplier in the dependency chain.

    Values:
        direct     — Direct supplier (Tier-1)
        tier_2     — Subcontractor of direct supplier (Tier-2)
        tier_3_plus — Deep subcontractor chain (Tier-3+)
    """
    direct = "direct"
    tier_2 = "tier_2"
    tier_3_plus = "tier_3_plus"


class IncidentTier(str, enum.Enum):
    """
    Supply chain incident severity tier.

    Values:
        tier_1 — Direct supplier failure affecting service continuity
        tier_2 — Subcontractor incident cascading to direct supplier
        tier_3 — Systemic supply chain compromise
    """
    tier_1 = "tier_1"
    tier_2 = "tier_2"
    tier_3 = "tier_3"


class IncidentStatus(str, enum.Enum):
    """
    Supply chain incident lifecycle status.

    Values:
        reported   — Incident reported, initial triage pending
        investigating — Active investigation
        resolved   — Incident resolved and closed
    """
    reported = "reported"
    investigating = "investigating"
    resolved = "resolved"


class RequirementCategory(str, enum.Enum):
    """
    Security requirement categories for procurement.

    Values:
        encryption           — Encryption standards (at-rest, in-transit)
        incident_notification — Incident notification SLAs
        penetration_testing  — Penetration testing cadence
        business_continuity  — Business continuity requirements
        data_residency       — Data residency constraints
        access_control       — Access control and authentication
        compliance_reporting — Compliance reporting obligations
    """
    encryption = "encryption"
    incident_notification = "incident_notification"
    penetration_testing = "penetration_testing"
    business_continuity = "business_continuity"
    data_residency = "data_residency"
    access_control = "access_control"
    compliance_reporting = "compliance_reporting"


class PostureStatus(str, enum.Enum):
    """
    Security posture status for a supplier.

    Values:
        compliant     — All thresholds met
        threshold_breach — One or more thresholds breached
        unknown       — Insufficient data to determine status
    """
    compliant = "compliant"
    threshold_breach = "threshold_breach"
    unknown = "unknown"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SecurityRequirement:
    """
    Immutable security requirement for procurement.

    Fields:
        requirement_id:  Unique identifier for this requirement.
        category:        RequirementCategory classification.
        description:     Human-readable requirement text.
        minimum_threshold: Minimum acceptable value (e.g., "AES-256", "24h").
        enforcement_method: How compliance is verified (e.g., "contractual", "audit").
        recorded_at:     ISO8601 UTC timestamp when requirement was recorded.
    """
    requirement_id: str
    category: RequirementCategory
    description: str
    minimum_threshold: str
    enforcement_method: str
    recorded_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "requirement_id": self.requirement_id,
            "category": self.category.value,
            "description": self.description,
            "minimum_threshold": self.minimum_threshold,
            "enforcement_method": self.enforcement_method,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class SupplierCriticalityRecord:
    """
    Immutable record of a supplier's NIS2 criticality classification.

    Fields:
        supplier_id:      Unique supplier identifier.
        criticality_level: SupplierCriticalityLevel classification.
        risk_score:       Numeric risk score in range [0.0, 10.0].
        risk_factors:     List of risk factor descriptions.
        assessed_at:      ISO8601 UTC timestamp of assessment.
        recorded_at:      ISO8601 UTC timestamp when record was created.
    """
    supplier_id: str
    criticality_level: SupplierCriticalityLevel
    risk_score: float
    risk_factors: tuple[str, ...]
    assessed_at: str
    recorded_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "supplier_id": self.supplier_id,
            "criticality_level": self.criticality_level.value,
            "risk_score": self.risk_score,
            "risk_factors": list(self.risk_factors),
            "assessed_at": self.assessed_at,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class SubcontractorLink:
    """
    Immutable record of a subcontractor relationship in the supply chain.

    Fields:
        parent_supplier_id:  Identifier of the direct supplier (Tier-1).
        subcontractor_id:    Identifier of the subcontractor.
        depth:               DependencyChainDepth of this subcontractor.
        accountability_chain: Ordered list of supplier IDs from parent to this subcontractor.
        recorded_at:         ISO8601 UTC timestamp when link was recorded.
    """
    parent_supplier_id: str
    subcontractor_id: str
    depth: DependencyChainDepth
    accountability_chain: tuple[str, ...]
    recorded_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "parent_supplier_id": self.parent_supplier_id,
            "subcontractor_id": self.subcontractor_id,
            "depth": self.depth.value,
            "accountability_chain": list(self.accountability_chain),
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class SubcontractorChain:
    """
    Immutable record representing the complete subcontractor chain for a supplier.

    Fields:
        supplier_id:        Identifier of the direct supplier.
        depth:              DependencyChainDepth of the deepest subcontractor.
        links:              Tuple of SubcontractorLink records.
        recorded_at:        ISO8601 UTC timestamp when chain was recorded.
    """
    supplier_id: str
    depth: DependencyChainDepth
    links: tuple[SubcontractorLink, ...]
    recorded_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "supplier_id": self.supplier_id,
            "depth": self.depth.value,
            "links": [link.to_dict() for link in self.links],
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class SecurityPostureReading:
    """
    Immutable record of a supplier security posture measurement.

    Fields:
        supplier_id:   Identifier of the supplier being measured.
        posture_id:   Unique identifier for this reading.
        metrics:      Dict of metric name to numeric value.
        status:       PostureStatus classification.
        breaches:     List of threshold breach descriptions.
        measured_at:  ISO8601 UTC timestamp of measurement.
        recorded_at:  ISO8601 UTC timestamp when reading was recorded.
    """
    supplier_id: str
    posture_id: str
    metrics: tuple[tuple[str, float], ...]
    status: PostureStatus
    breaches: tuple[str, ...]
    measured_at: str
    recorded_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "supplier_id": self.supplier_id,
            "posture_id": self.posture_id,
            "metrics": dict(self.metrics),
            "status": self.status.value,
            "breaches": list(self.breaches),
            "measured_at": self.measured_at,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class SupplyChainIncidentEscalation:
    """
    Immutable record of a supply chain incident escalation.

    Fields:
        incident_id:       Unique identifier for this incident.
        supplier_id:       Identifier of the supplier involved.
        incident_tier:     IncidentTier classification.
        description:       Human-readable incident description.
        escalation_path:   Path to which incident was escalated.
        status:           IncidentStatus of the incident.
        reported_at:      ISO8601 UTC timestamp when incident was reported.
        recorded_at:      ISO8601 UTC timestamp when record was created.
    """
    incident_id: str
    supplier_id: str
    incident_tier: IncidentTier
    description: str
    escalation_path: str
    status: IncidentStatus
    reported_at: str
    recorded_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "incident_id": self.incident_id,
            "supplier_id": self.supplier_id,
            "incident_tier": self.incident_tier.value,
            "description": self.description,
            "escalation_path": self.escalation_path,
            "status": self.status.value,
            "reported_at": self.reported_at,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class SupplyChainRiskRegisterEntry:
    """
    Immutable entry in the supplier risk register.

    Fields:
        supplier_id:           Identifier of the supplier.
        criticality_level:     SupplierCriticalityLevel at time of registration.
        dependency_depth:     DependencyChainDepth of the supplier.
        risk_score:           Numeric risk score in range [0.0, 10.0].
        risk_factors:         Tuple of risk factor descriptions.
        security_requirements: Tuple of requirement_ids not met.
        last_assessed:        ISO8601 UTC timestamp of last risk assessment.
        recorded_at:          ISO8601 UTC timestamp when entry was recorded.
    """
    supplier_id: str
    criticality_level: SupplierCriticalityLevel
    dependency_depth: DependencyChainDepth
    risk_score: float
    risk_factors: tuple[str, ...]
    security_requirements: tuple[str, ...]
    last_assessed: str
    recorded_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "supplier_id": self.supplier_id,
            "criticality_level": self.criticality_level.value,
            "dependency_depth": self.dependency_depth.value,
            "risk_score": self.risk_score,
            "risk_factors": list(self.risk_factors),
            "security_requirements": list(self.security_requirements),
            "last_assessed": self.last_assessed,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class ComplianceResult:
    """
    Immutable result of a compliance check against security requirements.

    Fields:
        supplier_id:       Identifier of the supplier checked.
        requirement_ids:   Tuple of requirement IDs checked.
        passed:            True if all requirements met.
        failures:          Tuple of failed requirement IDs.
        checked_at:        ISO8601 UTC timestamp of check.
        recorded_at:       ISO8601 UTC timestamp when result was recorded.
    """
    supplier_id: str
    requirement_ids: tuple[str, ...]
    passed: bool
    failures: tuple[str, ...]
    checked_at: str
    recorded_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "supplier_id": self.supplier_id,
            "requirement_ids": list(self.requirement_ids),
            "passed": self.passed,
            "failures": list(self.failures),
            "checked_at": self.checked_at,
            "recorded_at": self.recorded_at,
        }