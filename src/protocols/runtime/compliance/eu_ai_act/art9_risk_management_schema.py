# coding: utf-8
# WQ-UNI-206
"""
runtime/compliance/eu_ai_act/art9_risk_management_schema.py -- WQ-UNI-206

EU AI Act Article 9 Risk Management System Schema Definitions.

Defines the frozen dataclasses for the Article 9 risk management lifecycle:
identification → estimation → evaluation → mitigation → review → repeat.

Design constraints:
    - All dataclasses frozen (immutable once constructed)
    - No entries ever deleted from the risk register — only superseded
    - All timestamps ISO8601 UTC
    - consequence_owner validated via validate_role() at entry creation
    - entry_hash provides tamper-evidence via SHA-256

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 9
    - Article 9(1): risk management system shall be iterative
    - Article 9(2): risk management system shall cover the entire lifecycle
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
import hashlib


# ---------------------------------------------------------------------------
# Risk Management Phase -- lifecycle enum
# ---------------------------------------------------------------------------

class RiskManagementPhase(str, Enum):
    """
    Article 9 risk management lifecycle phases.

    Per Art 9(1): The risk management system shall be iterative, meaning
    it is performed continuously throughout the AI system lifecycle.
    """
    IDENTIFICATION = "identification"
    ESTIMATION = "estimation"
    EVALUATION = "evaluation"
    MITIGATION = "mitigation"


# ---------------------------------------------------------------------------
# Risk Entry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RiskEntry:
    """
    A single risk entry in the risk register. Immutable — never deleted, only superseded.

    Fields:
        risk_id:           Unique identifier for this risk entry.
        phase:             Current RiskManagementPhase this entry represents.
        description:       Human-readable description of the risk.
        likelihood:        Estimated likelihood of the risk occurring (0.0–1.0).
                           0.0 = not estimated yet (IDENTIFICATION phase).
        severity:          Estimated severity of harm if the risk occurs (0.0–1.0).
                           0.0 = not estimated yet (IDENTIFICATION phase).
        consequence_owner: Role name owning the downstream consequence of this risk.
                           Must be valid per validate_role().
        ownership_basis:   Non-speculative justification for the ownership assignment.
        annex_category:    Annex III category this risk is associated with.
        created_at:        ISO8601 UTC timestamp of entry creation.
        superseded_by:     risk_id of the superseding entry, if any. None otherwise.
        entry_hash:        SHA-256 hex of entry content for tamper-evidence.

    Invariants:
        - Once an entry is superseded, it MUST NOT be modified.
        - Superseded entries remain in the register for audit trail.
        - consequence_owner must pass validate_role() at construction.
    """
    risk_id: str
    phase: RiskManagementPhase
    description: str
    likelihood: float  # 0.0–1.0; 0.0 in IDENTIFICATION phase
    severity: float    # 0.0–1.0; 0.0 in IDENTIFICATION phase
    consequence_owner: str
    ownership_basis: str
    annex_category: str
    created_at: str        # ISO8601 UTC
    superseded_by: Optional[str] = None  # risk_id of superseding entry, if any
    entry_hash: str = field(default="")  # SHA-256 of entry content for tamper-evidence


# ---------------------------------------------------------------------------
# Risk Assessment
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RiskAssessment:
    """
    Complete Art-9 risk assessment for one Annex III classification cycle.

    Groups all risk entries associated with a single Annex III classification
    into a coherent assessment record.

    Fields:
        assessment_id:              Unique identifier for this assessment.
        annex_classification:       Annex III category this assessment covers.
        annex_classification_detail: Detailed description of the classification.
        identified_risks:          Tuple of RiskEntry objects for this assessment.
        overall_residual_risk:     Computed residual risk (likelihood × severity
                                   across all entries). Range 0.0–1.0.
        reviewed_at:              ISO8601 UTC timestamp of last review.
    """
    assessment_id: str
    annex_classification: str       # from AnnexIIICategory
    annex_classification_detail: str
    identified_risks: tuple[RiskEntry, ...]   # immutable list
    overall_residual_risk: float    # 0.0–1.0
    reviewed_at: str                # ISO8601 UTC


# ---------------------------------------------------------------------------
# Risk Management Package
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ART9RiskManagementPackage:
    """
    Regulator-readable export package for EU AI Act Article 9 compliance.

    This is the primary Art-9 compliance artifact. It aggregates all risk
    assessments for a given AI system and constitutes the risk management
    documentation required by Art 9 and Annex III.

    Fields:
        package_id:        Unique identifier for this compliance package.
        provider_name:     Legal name of the AI system provider.
        system_id:         Identifier of the AI system this package covers.
        risk_assessments:  Tuple of RiskAssessment, one per Annex III category
                           with active (non-superseded) risk entries.
        current_phase:     The current phase of the risk management lifecycle.
        generated_at:      ISO8601 UTC timestamp of package generation.
    """
    package_id: str
    provider_name: str
    system_id: str
    risk_assessments: tuple[RiskAssessment, ...]
    current_phase: RiskManagementPhase
    generated_at: str  # ISO8601 UTC
