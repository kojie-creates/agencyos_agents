"""
WQ-UNI-048 — AI System Classification Engine: Schema

Defines the schema for AI system classification.

Design constraints:
    - Closed taxonomy: AI system types cannot be extended without WQ item
    - Explicit classification: No implicit or inferred classifications allowed
    - Deterministic: All classifications are reproducible under identical conditions
    - Failure on missing: Missing classification results in failure state
    - Control applicability: Classification drives which controls apply
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class AISystemType(str, Enum):
    """
    Closed taxonomy of AI system types for governance classification.

    Based on MIT gap analysis for overbroad system categorization.
    Cannot be extended without a new WQ item.

    Each type maps to specific control sets — classification determines
    which governance controls apply.
    """
    # Clinical/Healthcare AI systems
    DIAGNOSTIC = "diagnostic"              # Supports clinical diagnosis
    TREATMENT = "treatment"                # Recommends or proposes treatment
    MONITORING = "monitoring"              # Patient monitoring/alerting

    # Administrative/Operational AI systems
    OPERATIONAL = "operational"            # Administrative/operational tasks
    BILLING = "billing"                    # Billing, coding, revenue cycle
    WORKFLOW = "workflow"                  # Workflow optimization/scheduling

    # Patient-facing AI systems
    PATIENT_ENGAGEMENT = "patient_engagement"  # Patient communication/tools
    TRIAGE = "triage"                      # Symptom checking/triage

    # Research/Development AI systems
    RESEARCH = "research"                  # Research/training only, not clinical
    QUALITY_IMPROVEMENT = "quality_improvement"  # QI initiatives

    # Infrastructure AI systems
    INFRASTRUCTURE = "infrastructure"      # IT infrastructure, not patient-facing


AI_SYSTEM_TYPES = frozenset({
    AISystemType.DIAGNOSTIC,
    AISystemType.TREATMENT,
    AISystemType.MONITORING,
    AISystemType.OPERATIONAL,
    AISystemType.BILLING,
    AISystemType.WORKFLOW,
    AISystemType.PATIENT_ENGAGEMENT,
    AISystemType.TRIAGE,
    AISystemType.RESEARCH,
    AISystemType.QUALITY_IMPROVEMENT,
    AISystemType.INFRASTRUCTURE,
})


class RiskTier(str, Enum):
    """
    Risk tier classification for AI systems.

    Determines intensity of governance controls applied.
    Higher risk tiers require more controls and stricter validation.
    """
    HIGH = "high"          # Direct patient impact, clinical decisions
    MEDIUM = "medium"      # Indirect patient impact, administrative
    LOW = "low"            # No patient impact, infrastructure only


RISK_TIERS = frozenset({
    RiskTier.HIGH,
    RiskTier.MEDIUM,
    RiskTier.LOW,
})


@dataclass(frozen=True)
class AISystemClassification:
    """
    Immutable record of an AI system classification.

    Created by AISystemClassifier.classify() when a system is classified.
    Stored in AISystemClassificationStore for audit and control mapping.

    Fields:
        classification_id: Unique identifier for this classification
        system_id: Identifier of the AI system being classified
        system_type: The classified AI system type (closed taxonomy)
        risk_tier: Risk tier determining control intensity
        applicable_controls: List of control IDs that apply to this system
        classified_at: ISO8601 timestamp of classification
        classified_by: Actor or system that performed classification
        temporal_validity: Optional temporal validity context (start/end)
        classification_basis: Optional justification/reason for classification
    """
    classification_id: str
    system_id: str
    system_type: AISystemType
    risk_tier: RiskTier
    applicable_controls: List[str]
    classified_at: str
    classified_by: str
    temporal_validity: Optional[str] = None
    classification_basis: Optional[str] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "classification_id": self.classification_id,
            "system_id": self.system_id,
            "system_type": self.system_type.value,
            "risk_tier": self.risk_tier.value,
            "applicable_controls": self.applicable_controls,
            "classified_at": self.classified_at,
            "classified_by": self.classified_by,
            "temporal_validity": self.temporal_validity,
            "classification_basis": self.classification_basis,
        }


@dataclass(frozen=True)
class ClassificationResult:
    """
    Result envelope for classification operation.

    Wraps AISystemClassification with validation status and deterministic hash.
    Enables caller to check for errors before using classification.

    Fields:
        classification: The AISystemClassification record (None if failed)
        validation_errors: List of validation error messages (empty if success)
        deterministic_hash: SHA256 hash for replay validation
        classification_status: "success" | "failure"
    """
    classification: Optional[AISystemClassification]
    validation_errors: List[str]
    deterministic_hash: str
    classification_status: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "classification": self.classification.to_dict() if self.classification else None,
            "validation_errors": self.validation_errors,
            "deterministic_hash": self.deterministic_hash,
            "classification_status": self.classification_status,
        }


@dataclass(frozen=True)
class ClassificationSummary:
    """
    Summary of AI system classifications across an entity.

    Provides aggregate view for governance dashboards and audits.

    Fields:
        summary_id: Unique identifier for this summary
        entity_id: Entity being summarized (e.g., organization, department)
        total_systems: Total number of systems classified
        by_type: Count by AI system type
        by_risk_tier: Count by risk tier
        generated_at: ISO8601 timestamp of summary generation
        deterministic_hash: Hash for replay validation
    """
    summary_id: str
    entity_id: str
    total_systems: int
    by_type: Dict[str, int]
    by_risk_tier: Dict[str, int]
    generated_at: str
    deterministic_hash: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "summary_id": self.summary_id,
            "entity_id": self.entity_id,
            "total_systems": self.total_systems,
            "by_type": self.by_type,
            "by_risk_tier": self.by_risk_tier,
            "generated_at": self.generated_at,
            "deterministic_hash": self.deterministic_hash,
        }
