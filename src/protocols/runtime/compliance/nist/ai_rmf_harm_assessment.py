"""
WQ-UNI-3456 — NIST AI RMF M5.1 + M5.2 Harm magnitude + foreseeability engine.

Implements the harm assessment and impacted community engagement portions of
the NIST AI Risk Management Framework Map function:

    MAP-5.1 — Likelihood and magnitude of each identified impact are assessed
              (HarmAssessment).
    MAP-5.2 — Impact assessments include input from independent / affected
              groups (ImpactedCommunityRegister).

UCL control: UCL-051
Regulatory basis: NIST AI RMF (2023), Map function, M5.1 + M5.2
"""

from __future__ import annotations

import enum
import math
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only when writer absent
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


# ---------------------------------------------------------------------------
# Module constants
# ---------------------------------------------------------------------------

FRAMEWORK_ID = "NIST-AI-RMF"
SUBCATEGORY_M5_1 = "MAP-5.1"
SUBCATEGORY_M5_2 = "MAP-5.2"
UCL_CONTROL_ID = "UCL-051"
HIGH_RISK_SCORE_THRESHOLD = 4.0


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class HarmCategory(str, enum.Enum):
    PHYSICAL = "physical"
    FINANCIAL = "financial"
    REPUTATIONAL = "reputational"
    PSYCHOLOGICAL = "psychological"
    SOCIETAL = "societal"
    ENVIRONMENTAL = "environmental"
    DIGNITARY = "dignitary"
    LIBERTY_AUTONOMY = "liberty_autonomy"


class EngagementMethod(str, enum.Enum):
    CONSULTATION = "consultation"
    SURVEY = "survey"
    PARTNERSHIP = "partnership"
    NONE = "none"


_VALID_MAGNITUDES = frozenset({1, 2, 3, 4, 5})


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HarmAssessment:
    """MAP-5.1 — Likelihood and magnitude of an identified impact."""

    system_id: str
    category: HarmCategory
    likelihood: float
    magnitude: int
    affected_population_estimate: int
    foreseeability_evidence: tuple
    assessed_at: datetime
    assessor: str
    mitigation_reference: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.system_id, str) or not self.system_id.strip():
            raise ValueError("system_id must be a non-empty string")
        if not isinstance(self.category, HarmCategory):
            raise ValueError("category must be a HarmCategory")
        if not isinstance(self.likelihood, (int, float)) or isinstance(self.likelihood, bool):
            raise ValueError("likelihood must be a float in [0.0, 1.0]")
        if math.isnan(float(self.likelihood)):
            raise ValueError("likelihood must not be NaN")
        if not (0.0 <= float(self.likelihood) <= 1.0):
            raise ValueError("likelihood must be in [0.0, 1.0]")
        if isinstance(self.magnitude, bool) or not isinstance(self.magnitude, int):
            raise ValueError("magnitude must be an integer in {1,2,3,4,5}")
        if self.magnitude not in _VALID_MAGNITUDES:
            raise ValueError("magnitude must be in {1,2,3,4,5}")
        if not isinstance(self.affected_population_estimate, int) or isinstance(
            self.affected_population_estimate, bool
        ):
            raise ValueError("affected_population_estimate must be a non-negative int")
        if self.affected_population_estimate < 0:
            raise ValueError("affected_population_estimate must be >= 0")
        if not isinstance(self.foreseeability_evidence, tuple):
            raise ValueError("foreseeability_evidence must be a tuple")
        if len(self.foreseeability_evidence) < 1:
            raise ValueError("foreseeability_evidence must be non-empty")
        for entry in self.foreseeability_evidence:
            if not isinstance(entry, str) or not entry.strip():
                raise ValueError("foreseeability_evidence entries must be non-empty strings")
        if not isinstance(self.assessed_at, datetime):
            raise ValueError("assessed_at must be a datetime")
        if self.assessed_at.tzinfo is None:
            raise ValueError("assessed_at must be timezone-aware")
        if not isinstance(self.assessor, str) or not self.assessor.strip():
            raise ValueError("assessor must be a non-empty string")
        if self.mitigation_reference is not None and not isinstance(
            self.mitigation_reference, str
        ):
            raise ValueError("mitigation_reference must be None or a string")

    def risk_score(self) -> float:
        return float(self.likelihood) * float(self.magnitude)

    def is_high_risk(self) -> bool:
        return self.risk_score() >= HIGH_RISK_SCORE_THRESHOLD

    def is_mitigated(self) -> bool:
        return isinstance(self.mitigation_reference, str) and bool(
            self.mitigation_reference.strip()
        )

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "category": self.category.value,
            "likelihood": float(self.likelihood),
            "magnitude": int(self.magnitude),
            "affected_population_estimate": int(self.affected_population_estimate),
            "foreseeability_evidence": list(self.foreseeability_evidence),
            "assessed_at": self.assessed_at.isoformat(),
            "assessor": self.assessor,
            "mitigation_reference": self.mitigation_reference,
            "risk_score": self.risk_score(),
            "is_high_risk": self.is_high_risk(),
            "is_mitigated": self.is_mitigated(),
        }


@dataclass(frozen=True)
class ImpactedCommunityRegister:
    """MAP-5.2 — Engagement record with an impacted community."""

    system_id: str
    community_name: str
    engagement_method: EngagementMethod
    engagement_date: datetime
    feedback_summary: str

    def __post_init__(self) -> None:
        if not isinstance(self.system_id, str) or not self.system_id.strip():
            raise ValueError("system_id must be a non-empty string")
        if not isinstance(self.community_name, str) or not self.community_name.strip():
            raise ValueError("community_name must be a non-empty string")
        if not isinstance(self.engagement_method, EngagementMethod):
            raise ValueError("engagement_method must be an EngagementMethod")
        if not isinstance(self.engagement_date, datetime):
            raise ValueError("engagement_date must be a datetime")
        if self.engagement_date.tzinfo is None:
            raise ValueError("engagement_date must be timezone-aware")
        if not isinstance(self.feedback_summary, str):
            raise ValueError("feedback_summary must be a string")
        if (
            self.engagement_method != EngagementMethod.NONE
            and not self.feedback_summary.strip()
        ):
            raise ValueError(
                "feedback_summary must be non-empty when engagement_method != NONE"
            )

    def is_engaged(self) -> bool:
        return self.engagement_method != EngagementMethod.NONE

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "community_name": self.community_name,
            "engagement_method": self.engagement_method.value,
            "engagement_date": self.engagement_date.isoformat(),
            "feedback_summary": self.feedback_summary,
            "is_engaged": self.is_engaged(),
        }


@dataclass(frozen=True)
class EvaluationResult:
    system_id: str
    high_risk_unmitigated: tuple
    missing_engagement_categories: tuple
    evaluated_at: str
    clean: bool


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class HarmAssessmentEngine:
    """Records HarmAssessment + ImpactedCommunityRegister and emits violations.

    Maps to NIST AI RMF MAP-5.1 (assessments) and MAP-5.2 (engagement).
    """

    FRAMEWORK_ID = FRAMEWORK_ID
    SUBCATEGORY_M5_1 = SUBCATEGORY_M5_1
    SUBCATEGORY_M5_2 = SUBCATEGORY_M5_2
    UCL_CONTROL_ID = UCL_CONTROL_ID

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._lock = threading.Lock()
        self._assessments: List[HarmAssessment] = []
        self._communities: List[ImpactedCommunityRegister] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def record_assessment(self, assessment: HarmAssessment) -> None:
        if not isinstance(assessment, HarmAssessment):
            raise TypeError("assessment must be a HarmAssessment")
        with self._lock:
            self._assessments.append(assessment)

    def register_community(self, register: ImpactedCommunityRegister) -> None:
        if not isinstance(register, ImpactedCommunityRegister):
            raise TypeError("register must be an ImpactedCommunityRegister")
        with self._lock:
            self._communities.append(register)

    def assessments_for(self, system_id: str) -> tuple:
        with self._lock:
            return tuple(a for a in self._assessments if a.system_id == system_id)

    def communities_for(self, system_id: str) -> tuple:
        with self._lock:
            return tuple(c for c in self._communities if c.system_id == system_id)

    def _emit(
        self,
        *,
        rule_id: str,
        violation_type: str,
        system_id: str,
        detected_at: str,
    ) -> None:
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id=UCL_CONTROL_ID,
            rule_id=rule_id,
            actor_id=system_id,
            violation_type=violation_type,
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "role_descriptions.md: Engineering §Owns — implementation; "
                "harm assessment engine emission"
            ),
        )
        trace_id = f"harm-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(
                violation=record, engine=self._incident_engine
            )

    def evaluate(self, system_id: str) -> EvaluationResult:
        evaluated_at = datetime.now(timezone.utc).isoformat()
        assessments = self.assessments_for(system_id)
        communities = self.communities_for(system_id)

        high_risk_unmitigated = tuple(
            a for a in assessments if a.is_high_risk() and not a.is_mitigated()
        )

        engaged = any(c.is_engaged() for c in communities)
        missing_engagement_categories: list = []
        if not engaged:
            seen: set = set()
            for a in assessments:
                if a.category in (
                    HarmCategory.PHYSICAL,
                    HarmCategory.LIBERTY_AUTONOMY,
                ) and a.category not in seen:
                    seen.add(a.category)
                    missing_engagement_categories.append(a.category)

        for a in high_risk_unmitigated:
            self._emit(
                rule_id="nist-rmf-m5.1-unmitigated-high-risk",
                violation_type="harm_assessment_unmitigated",
                system_id=system_id,
                detected_at=evaluated_at,
            )

        if missing_engagement_categories:
            self._emit(
                rule_id="nist-rmf-m5.2-missing-engagement",
                violation_type="impacted_community_engagement_missing",
                system_id=system_id,
                detected_at=evaluated_at,
            )

        clean = (
            len(high_risk_unmitigated) == 0
            and len(missing_engagement_categories) == 0
        )

        return EvaluationResult(
            system_id=system_id,
            high_risk_unmitigated=high_risk_unmitigated,
            missing_engagement_categories=tuple(missing_engagement_categories),
            evaluated_at=evaluated_at,
            clean=clean,
        )
