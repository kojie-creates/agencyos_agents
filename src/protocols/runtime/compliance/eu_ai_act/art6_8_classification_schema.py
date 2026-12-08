# coding: utf-8
# WQ-UNI-3067
"""
runtime/compliance/eu_ai_act/art6_8_classification_schema.py -- WQ-UNI-3067

EU AI Act Articles 6-8 High-Risk Classification and Substantial Modification -- Schema Definitions.

Dataclasses for high-risk AI system classification under Articles 6, 7, and 8,
and substantial modification assessment under Article 25 (referenced from Art 6(3)/8).

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC via datetime objects
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 6 (classification rules for high-risk AI systems)
    - Regulation (EU) 2024/1689 (EU AI Act), Article 7 (amendments to Annex III)
    - Regulation (EU) 2024/1689 (EU AI Act), Article 8 (compliance obligations for high-risk AI systems)
    - Regulation (EU) 2024/1689 (EU AI Act), Article 25 (substantial modification)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Classification Rule Types
# ---------------------------------------------------------------------------

class ClassificationRuleType(str, Enum):
    """
    Taxonomy of classification rules that determine high-risk status.

    Values:
        ANNEX_III_CATEGORY       -- Art 6(1): system falls under an Annex III category
        SAFETY_COMPONENT         -- Art 6(2): system is a safety component of a regulated product
        SUBSTANTIAL_MODIFICATION -- Art 25: change to a deployed system triggers re-classification
    """
    ANNEX_III_CATEGORY = "ANNEX_III_CATEGORY"
    SAFETY_COMPONENT = "SAFETY_COMPONENT"
    SUBSTANTIAL_MODIFICATION = "SUBSTANTIAL_MODIFICATION"


# ---------------------------------------------------------------------------
# Classification Assessment
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ClassificationAssessment:
    """
    Immutable record of an EU AI Act Articles 6-8 high-risk classification assessment.

    Fields:
        system_id:                 Unique identifier of the AI system assessed.
        classification_rules_applied:  List of ClassificationRuleType values that were
                                     triggered during this assessment.
        is_high_risk:              True if the system qualifies as high-risk under Art 6.
        annex_iii_categories:      Which Annex III categories apply (non-empty when
                                   is_high_risk is True and ANNEX_III_CATEGORY rule applied).
        reasoning:                 Human-readable explanation of the classification decision.
        classified_at:             ISO8601 UTC datetime of the assessment.

    Admissibility rules:
        - system_id must be non-empty
        - classification_rules_applied must contain at least one rule when is_high_risk is True
        - When is_high_risk is True and ANNEX_III_CATEGORY is in rules_applied,
          annex_iii_categories must be non-empty
        - reasoning must be non-empty
        - classified_at must be a timezone-aware datetime
    """
    system_id: str
    classification_rules_applied: list[ClassificationRuleType]
    is_high_risk: bool
    annex_iii_categories: list[str]
    reasoning: str
    classified_at: datetime

    def __post_init__(self) -> None:
        if not self.system_id or not self.system_id.strip():
            raise ValueError("system_id is required and must be non-empty")
        if self.is_high_risk and not self.classification_rules_applied:
            raise ValueError(
                "classification_rules_applied must not be empty when is_high_risk=True"
            )
        if self.is_high_risk and ClassificationRuleType.ANNEX_III_CATEGORY in self.classification_rules_applied:
            if not self.annex_iii_categories:
                raise ValueError(
                    "annex_iii_categories must be non-empty when "
                    "ANNEX_III_CATEGORY rule is applied and is_high_risk=True"
                )
        if not self.reasoning or not self.reasoning.strip():
            raise ValueError("reasoning is required and must be non-empty")
        if self.classified_at.tzinfo is None:
            raise ValueError("classified_at must be timezone-aware (ISO8601 UTC)")

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "classification_rules_applied": [r.value for r in self.classification_rules_applied],
            "is_high_risk": self.is_high_risk,
            "annex_iii_categories": self.annex_iii_categories,
            "reasoning": self.reasoning,
            "classified_at": self.classified_at.isoformat(),
        }


# ---------------------------------------------------------------------------
# Substantial Modification Assessment
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SubstantialModificationAssessment:
    """
    Immutable record of a substantial modification assessment under EU AI Act Article 25.

    Assesses whether a change to a deployed high-risk AI system is substantial enough
    to trigger re-classification and re-assessment of compliance obligations.

    Fields:
        system_id:                  Unique identifier of the AI system assessed.
        previous_classification:    The previous ClassificationAssessment, if available.
        change_description:         Human-readable description of the change made.
        is_substantial_modification: True if the change qualifies as substantial under Art 25.
        triggers_reassessment:      True if the modification requires a full re-assessment
                                    of the system's classification and compliance.
        assessed_at:                ISO8601 UTC datetime of the assessment.

    Admissibility rules:
        - system_id must be non-empty
        - change_description must be non-empty
        - When triggers_reassessment is True, is_substantial_modification must be True
        - assessed_at must be a timezone-aware datetime
    """
    system_id: str
    previous_classification: Optional[ClassificationAssessment]
    change_description: str
    is_substantial_modification: bool
    triggers_reassessment: bool
    assessed_at: datetime

    def __post_init__(self) -> None:
        if not self.system_id or not self.system_id.strip():
            raise ValueError("system_id is required and must be non-empty")
        if not self.change_description or not self.change_description.strip():
            raise ValueError("change_description is required and must be non-empty")
        if self.triggers_reassessment and not self.is_substantial_modification:
            raise ValueError(
                "is_substantial_modification must be True when triggers_reassessment is True"
            )
        if self.assessed_at.tzinfo is None:
            raise ValueError("assessed_at must be timezone-aware (ISO8601 UTC)")

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "previous_classification": (
                self.previous_classification.to_dict()
                if self.previous_classification
                else None
            ),
            "change_description": self.change_description,
            "is_substantial_modification": self.is_substantial_modification,
            "triggers_reassessment": self.triggers_reassessment,
            "assessed_at": self.assessed_at.isoformat(),
        }
