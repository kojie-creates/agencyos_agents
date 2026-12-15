# WQ-UNI-009
"""
WQ-UNI-009 — Third-Party Risk & Vendor Dependency Mapping: Schema.

Defines the closed data model for vendor risk tracking:
    - VendorTier: Risk classification enum (critical/high/medium/low).
    - VendorRecord: Immutable vendor identity and compliance record.
    - VendorDependency: Immutable mapping of vendor to system component.
    - VendorRiskAssessment: Immutable risk assessment output for a vendor.

Admissibility:
    - All records are frozen dataclasses — immutable after creation.
    - Temporal fields use ISO8601 UTC strings for deterministic comparison.
    - VendorTier is a closed enum — cannot extend without a WQ item.
    - Outputs are deterministic: identical inputs produce identical outputs.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# ---------------------------------------------------------------------------
# VendorTier — Closed risk tier taxonomy
# ---------------------------------------------------------------------------


class VendorTier(str, Enum):
    """Closed taxonomy of vendor risk tiers — cannot extend without WQ item.

    Tiers reflect impact of vendor failure or compromise on system integrity.
    """
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


# ---------------------------------------------------------------------------
# Data records
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VendorRecord:
    """Immutable record of vendor identity and compliance metadata.

    Fields:
        vendor_id: Unique stable identifier for this vendor.
        name: Human-readable vendor name.
        tier: VendorTier risk classification.
        services: List of services provided by this vendor.
        compliance_frameworks: List of compliance framework identifiers
            (e.g. "SOC2", "ISO27001", "GDPR") the vendor is certified under.
        last_assessed: ISO8601 UTC timestamp of the last risk assessment.
    """
    vendor_id: str
    name: str
    tier: VendorTier
    services: list
    compliance_frameworks: list
    last_assessed: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "vendor_id": self.vendor_id,
            "name": self.name,
            "tier": self.tier.value,
            "services": list(self.services),
            "compliance_frameworks": list(self.compliance_frameworks),
            "last_assessed": self.last_assessed,
        }


@dataclass(frozen=True)
class VendorDependency:
    """Immutable record mapping a vendor to a dependent system component.

    Fields:
        vendor_id: Identifier of the vendor providing the dependency.
        component_id: Identifier of the system component that depends on
            this vendor.
        dependency_type: Nature of the dependency (e.g. "infrastructure",
            "api", "data_processing", "identity").
    """
    vendor_id: str
    component_id: str
    dependency_type: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "vendor_id": self.vendor_id,
            "component_id": self.component_id,
            "dependency_type": self.dependency_type,
        }


@dataclass(frozen=True)
class VendorRiskAssessment:
    """Immutable risk assessment output for a single vendor.

    Fields:
        vendor_id: Identifier of the assessed vendor.
        risk_score: Numeric risk score in range [0.0, 10.0].
            Higher values indicate greater risk.
        findings: List of human-readable risk findings from the assessment.
        assessed_at: ISO8601 UTC timestamp of when assessment was performed.
    """
    vendor_id: str
    risk_score: float
    findings: list
    assessed_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "vendor_id": self.vendor_id,
            "risk_score": self.risk_score,
            "findings": list(self.findings),
            "assessed_at": self.assessed_at,
        }
