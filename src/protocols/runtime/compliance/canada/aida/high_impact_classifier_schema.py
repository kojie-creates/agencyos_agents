# WQ-UNI-390
"""
runtime/compliance/canada/aida/high_impact_classifier_schema.py -- WQ-UNI-390

AIDA (AI and Data Act) High-Impact Classifier — Schema Definitions.

AIDA uses OUTCOME-BASED triggers for high-impact classification, NOT sector-based
like EU Annex III. This is orthogonal to EU AI Act Annex III — a system could be
HIGH_RISK under Annex III but not HIGH_IMPACT under AIDA (different trigger criteria).

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - Bill C-27 (3rd Session, 44th Parliament), AI and Data Act §7-8
    - High-impact AI systems trigger enhanced obligations
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# AIDA Impact Tier
# ---------------------------------------------------------------------------

class AIDAImpactTier(str, Enum):
    """
    AIDA impact tier for AI systems.

    Values:
        PROHIBITED    — AIDA §6 — cannot deploy (checked before classification)
        HIGH_IMPACT  — AIDA §7-8 — enhanced obligations apply
        STANDARD     — Below high-impact threshold; standard obligations
        PENDING      — AIDA not yet in force; status is pending_applicability
    """
    PROHIBITED = "prohibited"
    HIGH_IMPACT = "high_impact"
    STANDARD = "standard"
    PENDING = "pending"  # AIDA not yet in force


# ---------------------------------------------------------------------------
# AIDA Prohibition Section Reference
# ---------------------------------------------------------------------------

class AIDAProhibitionSection(str, Enum):
    """
    AIDA §6 prohibition section references.

    Used in AIDAProhibitionResult and AIDAImpactClassificationResult
    to cite the specific section that applies.
    """
    S6_1_A = "AIDA-§6(1)(a)"
    S6_1_B = "AIDA-§6(1)(b)"
    S6_1_C = "AIDA-§6(1)(c)"
    S6_1_D = "AIDA-§6(1)(d)"
    S6_1_E = "AIDA-§6(1)(e)"
    S6_1_F = "AIDA-§6(1)(f)"
    S6_1_G = "AIDA-§6(1)(g)"


# ---------------------------------------------------------------------------
# AIDA Impact Classification Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AIDAImpactClassificationResult:
    """
    Result of an AIDA outcome-based high-impact classification.

    Fields:
        tier:                   AIDAImpactTier classification tier.
        basis:                  Outcome-based trigger citation.
        assessed_at:            ISO8601 UTC timestamp.
        confidence:             "high" | "medium" | "low" confidence in assessment.
        applicable_provisions:   Tuple of provisions that apply (e.g., §7, §8).
        system_id:              Unique identifier of the AI system assessed.

    Admissibility rules:
        - tier is required and must be from AIDAImpactTier enum
        - applicable_provisions is non-empty when tier is HIGH_IMPACT
        - assessed_at must be ISO8601 UTC
    """
    system_id: str
    tier: AIDAImpactTier
    basis: str
    confidence: str
    applicable_provisions: tuple[str, ...]
    assessed_at: str

    def __post_init__(self) -> None:
        if self.confidence not in ("high", "medium", "low"):
            raise ValueError(
                f"confidence must be 'high', 'medium', or 'low', got {self.confidence!r}"
            )
        if self.tier == AIDAImpactTier.HIGH_IMPACT and not self.applicable_provisions:
            raise ValueError(
                "applicable_provisions is required when tier=HIGH_IMPACT"
            )

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "tier": self.tier.value,
            "basis": self.basis,
            "confidence": self.confidence,
            "applicable_provisions": list(self.applicable_provisions),
            "assessed_at": self.assessed_at,
        }
