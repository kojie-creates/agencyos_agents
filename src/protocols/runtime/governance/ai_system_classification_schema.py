"""
WQ-UNI-048 — AI System Classification Engine: Schema

Defines the schema for AI system classification.

Design constraints:
  - Closed taxonomy: System types cannot be extended without WQ item
  - Explicit classification: No implicit or inferred classifications
  - Deterministic: All outputs are reproducible under identical conditions
  - Failure on missing: Missing classification results in failure state
  - Control applicability: Classification drives correct control application
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class AISystemType(str, Enum):
    """
    Closed taxonomy of AI system types.

    Based on MIT gap analysis for overbroad system categorization.
    Cannot be extended without a new WQ item.
    """
    # By capability level
    NARROW_AI = "narrow_ai"              # Single-domain tasks
    GENERAL_AI = "general_ai"            # Cross-domain reasoning
    AUTONOMOUS_AI = "autonomous_ai"      # Self-directed operation

    # By application domain
    CONSUMER_AI = "consumer_ai"          # End-user facing
    ENTERPRISE_AI = "enterprise_ai"      # Business operations
    CRITICAL_AI = "critical_ai"          # Safety-critical systems
    RESEARCH_AI = "research_ai"          # Experimental/research

    # By decision authority
    ADVISORY_AI = "advisory_ai"          # Recommendations only
    SEMI_AUTONOMOUS_AI = "semi_autonomous_ai"  # Human-in-the-loop
    FULLY_AUTONOMOUS_AI = "fully_autonomous_ai"  # No human oversight

    # By data sensitivity
    PUBLIC_DATA_AI = "public_data_ai"    # Public data only
    INTERNAL_DATA_AI = "internal_data_ai"  # Internal business data
    REGULATED_DATA_AI = "regulated_data_ai"  # PII, PHI, financial


AI_SYSTEM_TYPES = frozenset({
    AISystemType.NARROW_AI,
    AISystemType.GENERAL_AI,
    AISystemType.AUTONOMOUS_AI,
    AISystemType.CONSUMER_AI,
    AISystemType.ENTERPRISE_AI,
    AISystemType.CRITICAL_AI,
    AISystemType.RESEARCH_AI,
    AISystemType.ADVISORY_AI,
    AISystemType.SEMI_AUTONOMOUS_AI,
    AISystemType.FULLY_AUTONOMOUS_AI,
    AISystemType.PUBLIC_DATA_AI,
    AISystemType.INTERNAL_DATA_AI,
    AISystemType.REGULATED_DATA_AI,
})


@dataclass(frozen=True)
class AISystemClassification:
    """
    Explicit classification of an AI system.

    Fields:
        classification_id: Unique identifier for this classification
        system_id: Identifier of the AI system being classified
        system_types: List of system types (multi-classification supported)
        classification_basis: Evidence or criteria used for classification
        classified_by: Actor or system that performed classification
        classified_at: ISO8601 timestamp of classification
        validated: Whether classification has been explicitly validated
        validation_hash: Hash for deterministic replay
    """
    classification_id: str
    system_id: str
    system_types: List[AISystemType]
    classification_basis: str
    classified_by: str
    classified_at: str
    validated: bool
    validation_hash: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "classification_id": self.classification_id,
            "system_id": self.system_id,
            "system_types": [st.value for st in self.system_types],
            "classification_basis": self.classification_basis,
            "classified_by": self.classified_by,
            "classified_at": self.classified_at,
            "validated": self.validated,
            "validation_hash": self.validation_hash,
        }


@dataclass(frozen=True)
class ClassificationControlMapping:
    """
    Mapping of AI system classification to applicable controls.

    Fields:
        mapping_id: Unique identifier for this mapping
        system_type: AI system type this mapping applies to
        control_id: Identifier of the governance control
        applicability: "required" | "recommended" | "optional"
        rationale: Explanation for why control applies
        mapped_at: ISO8601 timestamp of mapping
        mapped_by: Actor or system that created the mapping
    """
    mapping_id: str
    system_type: AISystemType
    control_id: str
    applicability: str
    rationale: str
    mapped_at: str
    mapped_by: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "mapping_id": self.mapping_id,
            "system_type": self.system_type.value,
            "control_id": self.control_id,
            "applicability": self.applicability,
            "rationale": self.rationale,
            "mapped_at": self.mapped_at,
            "mapped_by": self.mapped_by,
        }


@dataclass(frozen=True)
class ClassificationValidationReport:
    """
    Validation report for AI system classifications.

    Fields:
        report_id: Unique identifier for this report
        generated_at: ISO8601 timestamp of report generation
        total_systems: Total number of systems evaluated
        classified_count: Number with explicit classification
        unclassified_count: Number without classification
        validated_count: Number with validated classification
        ambiguous_count: Number with ambiguous classification
        classification_details: List of AISystemClassification for each system
        overall_classification_rate: Percentage of systems classified (0.0 to 1.0)
    """
    report_id: str
    generated_at: str
    total_systems: int
    classified_count: int
    unclassified_count: int
    validated_count: int
    ambiguous_count: int
    classification_details: List[AISystemClassification]
    overall_classification_rate: float

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "total_systems": self.total_systems,
            "classified_count": self.classified_count,
            "unclassified_count": self.unclassified_count,
            "validated_count": self.validated_count,
            "ambiguous_count": self.ambiguous_count,
            "classification_details": [c.to_dict() for c in self.classification_details],
            "overall_classification_rate": self.overall_classification_rate,
        }


@dataclass(frozen=True)
class ClassificationAmbiguityError:
    """
    Error record for ambiguous or invalid classification.

    Fields:
        error_id: Unique identifier for this error
        system_id: System that triggered the error
        error_type: Type of error (ambiguous, missing, invalid, overgeneralized)
        reason: Human-readable explanation
        detected_at: ISO8601 timestamp of detection
        detected_by: Actor or system that detected the error
    """
    error_id: str
    system_id: str
    error_type: str
    reason: str
    detected_at: str
    detected_by: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "error_id": self.error_id,
            "system_id": self.system_id,
            "error_type": self.error_type,
            "reason": self.reason,
            "detected_at": self.detected_at,
            "detected_by": self.detected_by,
        }
