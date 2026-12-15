# coding: utf-8
"""
runtime/compliance/brazil/schema.py -- WQ-BRA-001

Brazil PL-2338/2023 Risk Classification Schema Definitions.

Defines the closed taxonomy for AI system risk classification under Brazil's
Artificial Intelligence Legal Framework (PL-2338/2023).

Design constraints:
    - Closed taxonomy: EXCESSIVE, HIGH, STANDARD only -- no extension permitted
    - Additive implementation: does NOT modify global classification logic
    - All outputs derived from validated inputs only
    - Deterministic and reproducible outputs
    - Temporal validity context on all records

Regulatory basis:
    - PL-2338/2023 (Brazilian AI Legal Framework)
    - Risk-based approach similar to EU AI Act but with Brazil-specific categories
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, Tuple


# ---------------------------------------------------------------------------
# BrazilRiskLevel -- Closed taxonomy enum
# ---------------------------------------------------------------------------


class BrazilRiskLevel(str, Enum):
    """
    Closed taxonomy of risk levels under Brazil PL-2338/2023.

    This enum is CLOSED -- no additional categories may be added without
    explicit regulatory change authorization (WQ item required).

    Values:
        EXCESSIVE -- Prohibited AI practices posing unacceptable risk to rights.
                     These systems are banned from deployment in Brazil.
        HIGH      -- AI systems requiring mandatory Algorithmic Impact Assessment
                     (AIA) prior to deployment. Subject to enhanced oversight.
        STANDARD  -- AI systems with minimal or limited risk. Subject to basic
                     transparency requirements only.

    Note: This taxonomy is specific to Brazil PL-2338/2023 and is independent
          of the EU AI Act risk categories (which use: unacceptable, high, limited, minimal).
    """
    EXCESSIVE = "excessive"
    HIGH = "high"
    STANDARD = "standard"


# Frozen set of all valid risk levels for validation
BRAZIL_RISK_LEVELS: frozenset[BrazilRiskLevel] = frozenset(BrazilRiskLevel)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class BrazilClassificationError(ValueError):
    """
    Raised when Brazil risk classification fails.

    Triggers:
        - Invalid or missing system type information
        - Classification engine receives null/empty input
        - Risk level determination cannot be made from provided data
        - Attempt to use risk level outside closed taxonomy
    """


class BrazilTaxonomyExtensionError(BrazilClassificationError):
    """
    Raised when attempting to extend the closed Brazil risk taxonomy.

    The Brazil PL-2338/2023 taxonomy is CLOSED. Any attempt to add custom
    categories or modify the risk level enum must be rejected.
    """


# ---------------------------------------------------------------------------
# Classification result schema
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BrazilClassificationResult:
    """
    Immutable record of Brazil PL-2338/2023 risk classification.

    This is the internal classification result containing full details
    including sensitive data NOT suitable for public disclosure.

    Fields:
        system_id:           Unique identifier of the AI system being classified.
        risk_level:          BrazilRiskLevel classification (EXCESSIVE, HIGH, STANDARD).
        classification_basis: Human-readable explanation of the classification rationale.
        triggering_factors:  Tuple of specific factors that triggered the risk level.
        aia_required:        True if risk_level is HIGH (AIA workflow mandatory).
        deployment_permitted: True if risk_level is HIGH or STANDARD (EXCESSIVE = False).
        evaluated_at:        ISO8601 UTC timestamp of classification.
        temporal_context:    Description of validity window and re-evaluation triggers.
        cbom_ref:            Reference to CBOMOutput used for classification (if any).

    Admissibility rules:
        - risk_level MUST be from closed BrazilRiskLevel taxonomy
        - aia_required MUST be True when risk_level == HIGH, False otherwise
        - deployment_permitted MUST be False when risk_level == EXCESSIVE
        - All fields derived from validated inputs only
    """
    system_id: str
    risk_level: BrazilRiskLevel
    classification_basis: str
    triggering_factors: Tuple[str, ...]
    aia_required: bool
    deployment_permitted: bool
    evaluated_at: str
    temporal_context: str
    cbom_ref: Optional[str]

    def __post_init__(self) -> None:
        """Validate classification result invariants."""
        # Enforce closed taxonomy
        if self.risk_level not in BRAZIL_RISK_LEVELS:
            raise BrazilTaxonomyExtensionError(
                f"risk_level '{self.risk_level}' is not in Brazil closed taxonomy. "
                f"Valid levels: {[level.value for level in BRAZIL_RISK_LEVELS]}"
            )

        # Enforce AIA requirement invariant
        expected_aia = self.risk_level == BrazilRiskLevel.HIGH
        if self.aia_required != expected_aia:
            raise BrazilClassificationError(
                f"aia_required invariant violated: expected {expected_aia} for "
                f"risk_level '{self.risk_level}', got {self.aia_required}"
            )

        # Enforce deployment permission invariant
        expected_deployment = self.risk_level != BrazilRiskLevel.EXCESSIVE
        if self.deployment_permitted != expected_deployment:
            raise BrazilClassificationError(
                f"deployment_permitted invariant violated: expected {expected_deployment} "
                f"for risk_level '{self.risk_level}', got {self.deployment_permitted}"
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "system_id": self.system_id,
            "risk_level": self.risk_level.value,
            "classification_basis": self.classification_basis,
            "triggering_factors": list(self.triggering_factors),
            "aia_required": self.aia_required,
            "deployment_permitted": self.deployment_permitted,
            "evaluated_at": self.evaluated_at,
            "temporal_context": self.temporal_context,
            "cbom_ref": self.cbom_ref,
        }


# ---------------------------------------------------------------------------
# Public assessment schema (no sensitive data)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BrazilPublicAssessment:
    """
    Public-facing assessment output for Brazil PL-2338/2023 classification.

    This record is designed for public disclosure and MUST NOT contain:
        - Internal system identifiers (use public_id instead)
        - Detailed technical vulnerabilities
        - Proprietary algorithm information
        - Security-sensitive configuration details
        - Raw CBOM references or internal artifacts

    Fields:
        public_id:           Public identifier for the AI system (safe for disclosure).
        risk_level:          BrazilRiskLevel classification (EXCESSIVE, HIGH, STANDARD).
        public_summary:      High-level, accessible description of the system and its risks.
        aia_status:          "required", "completed", or "not_required" based on risk_level.
        transparency_notice: Public transparency notice describing oversight measures.
        published_at:        ISO8601 UTC timestamp of publication.
        validity_notice:     Description of classification validity and review schedule.

    Admissibility rules:
        - No sensitive data fields permitted
        - public_summary must be written for general public comprehension
        - aia_status derived deterministically from risk_level
        - All timestamps ISO8601 UTC
    """
    public_id: str
    risk_level: BrazilRiskLevel
    public_summary: str
    aia_status: str  # "required", "completed", "not_required"
    transparency_notice: str
    published_at: str
    validity_notice: str

    def __post_init__(self) -> None:
        """Validate public assessment invariants."""
        # Enforce closed taxonomy
        if self.risk_level not in BRAZIL_RISK_LEVELS:
            raise BrazilTaxonomyExtensionError(
                f"risk_level '{self.risk_level}' is not in Brazil closed taxonomy"
            )

        # Enforce aia_status invariant
        expected_status: str
        if self.risk_level == BrazilRiskLevel.HIGH:
            expected_status = "required"
        elif self.risk_level == BrazilRiskLevel.EXCESSIVE:
            expected_status = "not_required"  # Excessive = prohibited, no AIA needed
        else:  # STANDARD
            expected_status = "not_required"

        if self.aia_status != expected_status:
            raise BrazilClassificationError(
                f"aia_status invariant violated: expected '{expected_status}' for "
                f"risk_level '{self.risk_level.value}', got '{self.aia_status}'"
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "public_id": self.public_id,
            "risk_level": self.risk_level.value,
            "public_summary": self.public_summary,
            "aia_status": self.aia_status,
            "transparency_notice": self.transparency_notice,
            "published_at": self.published_at,
            "validity_notice": self.validity_notice,
        }


# ---------------------------------------------------------------------------
# AIA workflow trigger schema
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AIAWorkflowTrigger:
    """
    Immutable record triggering Algorithmic Impact Assessment workflow.

    Generated automatically when Brazil classification returns HIGH risk level.
    This trigger initiates the mandatory AIA process before deployment.

    Fields:
        trigger_id:          Unique identifier for this AIA trigger event.
        system_id:           AI system identifier requiring AIA.
        classification_ref:  Reference to the BrazilClassificationResult that triggered this.
        aia_type:            Type of AIA required: "standard" or "enhanced".
        required_artifacts:  Tuple of required AIA artifact types.
        triggered_at:        ISO8601 UTC timestamp of trigger.
        deadline:            ISO8601 UTC deadline for AIA completion.
        status:              Current status: "pending", "in_progress", "completed", "blocked".

    Required AIA artifacts (per PL-2338/2023):
        - Impact assessment on fundamental rights
        - Algorithmic transparency documentation
        - Bias and fairness evaluation
        - Human oversight measures
        - Incident response plan
    """
    trigger_id: str
    system_id: str
    classification_ref: str
    aia_type: str
    required_artifacts: Tuple[str, ...]
    triggered_at: str
    deadline: str
    status: str

    def __post_init__(self) -> None:
        """Validate AIA trigger invariants."""
        valid_types = frozenset({"standard", "enhanced"})
        if self.aia_type not in valid_types:
            raise BrazilClassificationError(
                f"aia_type must be 'standard' or 'enhanced', got '{self.aia_type}'"
            )

        valid_statuses = frozenset({"pending", "in_progress", "completed", "blocked"})
        if self.status not in valid_statuses:
            raise BrazilClassificationError(
                f"status must be one of {valid_statuses}, got '{self.status}'"
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "trigger_id": self.trigger_id,
            "system_id": self.system_id,
            "classification_ref": self.classification_ref,
            "aia_type": self.aia_type,
            "required_artifacts": list(self.required_artifacts),
            "triggered_at": self.triggered_at,
            "deadline": self.deadline,
            "status": self.status,
        }


# ---------------------------------------------------------------------------
# Temporal context constants
# ---------------------------------------------------------------------------

_BRAZIL_TEMPORAL_CONTEXT = (
    "Classification valid from evaluation date until system modification or "
    "regulatory change. Re-evaluate when: (1) system functionality changes materially, "
    "(2) deployment scope expands, (3) PL-2338/2023 regulations are amended, or "
    "(4) annually as part of compliance review cycle."
)

_BRAZIL_VALIDITY_NOTICE = (
    "This classification is valid for 12 months from the published date, "
    "or until material changes to the AI system occur. High-risk classifications "
    "require annual reassessment under PL-2338/2023."
)
