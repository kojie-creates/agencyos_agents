# coding: utf-8
# WQ-UNI-3435
"""
EU AI Act Article 6(3) filter schema.

Defines immutable outputs for provider-side assessment of the four Article
6(3) exemption conditions. The schema records a deterministic filter result;
it does not perform Article 6(4) self-assessment or EU database registration.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional

# WQ-UNI-3446: stable reason prefix used by Art63FilterEngine pre-flight
# short-circuit when an Annex III system also exhibits profiling signals.
# Downstream parsers may match on this prefix in FilterAssessment.reasoning.
PROFILING_VOIDS_DEROGATION_REASON = "profiling_of_natural_persons_voids_derogation"


class Art63FilterCondition(str, Enum):
    """
    Article 6(3) exemption condition taxonomy.

    NONE is used when the supplied intended-use descriptor does not support
    any Article 6(3) exemption condition.
    """

    NARROW_PROCEDURAL_TASK = "NARROW_PROCEDURAL_TASK"
    IMPROVES_COMPLETED_HUMAN_ACTIVITY = "IMPROVES_COMPLETED_HUMAN_ACTIVITY"
    DETECTS_DECISION_PATTERNS = "DETECTS_DECISION_PATTERNS"
    PREPARATORY_TASK = "PREPARATORY_TASK"
    NONE = "NONE"


class Art63MaterialInfluenceEvidence(str, Enum):
    """
    WQ-UNI-3450: typed evidence categories for Article 6(3)(c) material-
    influence evaluation under Article 6(4) self-assessment.

    UNCLASSIFIED is a back-compat sentinel for plain-string evidence_refs
    coerced during the one-release deprecation window. It cannot satisfy the
    DETECTS_DECISION_PATTERNS gating rule.
    """

    OUTPUT_BYPASS_RATE = "OUTPUT_BYPASS_RATE"
    HUMAN_REVIEW_STEP_COUNT = "HUMAN_REVIEW_STEP_COUNT"
    OVERRIDE_TELEMETRY_REF = "OVERRIDE_TELEMETRY_REF"
    DECISION_DELTA_STUDY = "DECISION_DELTA_STUDY"
    USER_AUTONOMY_AUDIT = "USER_AUTONOMY_AUDIT"
    CONTROL_HIERARCHY_DIAGRAM = "CONTROL_HIERARCHY_DIAGRAM"
    UNCLASSIFIED = "UNCLASSIFIED"


@dataclass(frozen=True)
class TypedEvidenceRef:
    """
    WQ-UNI-3450: typed evidence reference for Article 6(4) self-assessment.

    Fields:
        category: Material-influence evidence category.
        ref: Non-empty reference token (URI, doc id, etc.).
        quantitative_metric: Optional numeric metric paired with the ref.
    """

    category: Art63MaterialInfluenceEvidence
    ref: str
    quantitative_metric: Optional[float] = None

    def __post_init__(self) -> None:
        if not isinstance(self.category, Art63MaterialInfluenceEvidence):
            raise TypeError("category must be Art63MaterialInfluenceEvidence")
        if not isinstance(self.ref, str) or not self.ref or not self.ref.strip():
            raise ValueError("ref is required and must be non-empty")
        if self.quantitative_metric is not None and not isinstance(
            self.quantitative_metric, (int, float)
        ):
            raise TypeError("quantitative_metric must be numeric or None")

    def to_dict(self) -> dict:
        return {
            "category": self.category.value,
            "ref": self.ref,
            "quantitative_metric": self.quantitative_metric,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TypedEvidenceRef":
        return cls(
            category=Art63MaterialInfluenceEvidence(data["category"]),
            ref=data["ref"],
            quantitative_metric=data.get("quantitative_metric"),
        )


@dataclass(frozen=True)
class FilterAssessment:
    """
    Immutable Article 6(3) filter assessment.

    Fields:
        system_id: Unique identifier of the AI system assessed.
        condition_applied: The Article 6(3) condition applied, or NONE.
        exempted: True when one Article 6(3) exemption condition matched.
        reasoning: Human-readable explanation of the filter outcome.
        assessed_at: Timezone-aware datetime for the assessment.
    """

    system_id: str
    condition_applied: Art63FilterCondition
    exempted: bool
    reasoning: str
    assessed_at: datetime

    def __post_init__(self) -> None:
        if not self.system_id or not self.system_id.strip():
            raise ValueError("system_id is required and must be non-empty")
        if not self.reasoning or not self.reasoning.strip():
            raise ValueError("reasoning is required and must be non-empty")
        if self.assessed_at.tzinfo is None:
            raise ValueError("assessed_at must be timezone-aware")
        if self.exempted and self.condition_applied == Art63FilterCondition.NONE:
            raise ValueError("exempted=True requires an Article 6(3) condition")
        if not self.exempted and self.condition_applied != Art63FilterCondition.NONE:
            raise ValueError("exempted=False requires condition_applied=NONE")

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "condition_applied": self.condition_applied.value,
            "exempted": self.exempted,
            "reasoning": self.reasoning,
            "assessed_at": self.assessed_at.isoformat(),
        }
