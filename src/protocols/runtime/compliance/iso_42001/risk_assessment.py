"""
WQ-UNI-102 — ISO 42001 Clause 6.1 Risk Assessment & Treatment Planning.

Implements AI risk assessment process documented per ISO 42001 Clause 6.1.
Provides risk identification, assessment, treatment planning, and UCL control
linkage for AI system governance.

Depends on: WQ-UNI-014 (Global Standards Mapping), WQ-UNI-002 (Unified Control Layer)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All records carry recorded_at ISO8601 UTC timestamp.
  5. UCL control traceability via ucl_control_id references (WQ-UNI-002).
  6. Risk treatment plans reference UCL controls as treatments, not replace them.
  7. All dataclasses frozen — no mutation after construction.

ISO 42001 Clause 6.1 Coverage:
  - 6.1.1: Establishing AI risk assessment process
  - 6.1.2: AI risk identification
  - 6.1.3: AI risk assessment (likelihood & impact)
  - 6.1.4: AI risk treatment
  - 6.1.5: Risk treatment plan documentation
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine

# Import ControlViolationWriter from WQ-UNI-007 (WQ-UNI-176 integration)
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class RiskTreatmentType(str, enum.Enum):
    """
    Enumeration of risk treatment options per ISO 42001 Clause 6.1.4.

    Values:
        avoid     — Eliminate the risk source or cease the risky activity.
        mitigate  — Implement controls to reduce likelihood or impact.
        transfer  — Share or transfer the risk (e.g., insurance, outsourcing).
        accept    — Retain the risk after informed decision.
    """
    avoid = "avoid"
    mitigate = "mitigate"
    transfer = "transfer"
    accept = "accept"


class RiskLevel(str, enum.Enum):
    """
    Risk level classification based on likelihood and impact matrix.

    Values:
        very_low    — Negligible risk, no action required.
        low         — Minor risk, monitor only.
        medium      — Moderate risk, treatment recommended.
        high        — Significant risk, treatment required.
        critical    — Severe risk, immediate action required.
    """
    very_low = "very_low"
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class RiskCategory(str, enum.Enum):
    """
    Enumeration of AI system risk categories for classification.

    Values:
        safety      — Risks to physical safety or health.
        security    — Cybersecurity and data protection risks.
        fairness    — Bias, discrimination, disparate impact risks.
        transparency — Explainability and opacity risks.
        reliability — System failure, accuracy, robustness risks.
        privacy     — Personal data and privacy violation risks.
        compliance  — Regulatory and legal compliance risks.
        operational — Business continuity and operational risks.
    """
    safety = "safety"
    security = "security"
    fairness = "fairness"
    transparency = "transparency"
    reliability = "reliability"
    privacy = "privacy"
    compliance = "compliance"
    operational = "operational"


# ---------------------------------------------------------------------------
# Core Types — Frozen Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class IdentifiedRisk:
    """
    An identified AI system risk per ISO 42001 Clause 6.1.2.

    Fields:
        risk_id:        Unique identifier for this risk (format: RISK-XXX).
        title:          Short descriptive title of the risk.
        description:    Detailed description of the risk scenario.
        category:       RiskCategory classification.
        source:         The AI system component or process generating this risk.
        identified_at:  ISO8601 UTC timestamp when risk was identified.
    """
    risk_id: str
    title: str
    description: str
    category: RiskCategory
    source: str
    identified_at: str

    def to_dict(self) -> dict:
        return {
            "risk_id": self.risk_id,
            "title": self.title,
            "description": self.description,
            "category": self.category.value,
            "source": self.source,
            "identified_at": self.identified_at,
        }


@dataclass(frozen=True)
class RiskAssessment:
    """
    Risk assessment record per ISO 42001 Clause 6.1.3.

    Evaluates an identified risk's likelihood and impact to determine
    overall risk level.

    Fields:
        assessment_id:  Unique identifier for this assessment (format: ASSESS-XXX).
        risk_id:        Reference to the IdentifiedRisk being assessed.
        likelihood:     Likelihood score (1-5, where 5 is most likely).
        impact:         Impact score (1-5, where 5 is most severe).
        risk_level:     Computed RiskLevel from likelihood × impact matrix.
        rationale:      Written justification for the scores assigned.
        assessed_at:    ISO8601 UTC timestamp of assessment.
        assessed_by:    Identifier of the assessor (person or system).
    """
    assessment_id: str
    risk_id: str
    likelihood: int
    impact: int
    risk_level: RiskLevel
    rationale: str
    assessed_at: str
    assessed_by: str

    def __post_init__(self) -> None:
        """Validate likelihood and impact are within bounds."""
        if not 1 <= self.likelihood <= 5:
            raise ValueError(f"likelihood must be 1-5, got {self.likelihood}")
        if not 1 <= self.impact <= 5:
            raise ValueError(f"impact must be 1-5, got {self.impact}")

    def to_dict(self) -> dict:
        return {
            "assessment_id": self.assessment_id,
            "risk_id": self.risk_id,
            "likelihood": self.likelihood,
            "impact": self.impact,
            "risk_level": self.risk_level.value,
            "rationale": self.rationale,
            "assessed_at": self.assessed_at,
            "assessed_by": self.assessed_by,
        }


@dataclass(frozen=True)
class RiskTreatment:
    """
    Risk treatment definition per ISO 42001 Clause 6.1.4.

    Specifies the treatment approach for an assessed risk, including
    reference to UCL controls that implement the treatment.

    Fields:
        treatment_id:       Unique identifier (format: TREAT-XXX).
        assessment_id:      Reference to the RiskAssessment being treated.
        treatment_type:     RiskTreatmentType (avoid/mitigate/transfer/accept).
        description:        Detailed description of the treatment approach.
        ucl_control_ids:    List of UCL control IDs (WQ-UNI-002) implementing this treatment.
        residual_risk_level: Expected RiskLevel after treatment implementation.
        justification:      Rationale for selecting this treatment approach.
        defined_at:         ISO8601 UTC timestamp when treatment was defined.
    """
    treatment_id: str
    assessment_id: str
    treatment_type: RiskTreatmentType
    description: str
    ucl_control_ids: Tuple[str, ...]
    residual_risk_level: RiskLevel
    justification: str
    defined_at: str

    def to_dict(self) -> dict:
        return {
            "treatment_id": self.treatment_id,
            "assessment_id": self.assessment_id,
            "treatment_type": self.treatment_type.value,
            "description": self.description,
            "ucl_control_ids": list(self.ucl_control_ids),
            "residual_risk_level": self.residual_risk_level.value,
            "justification": self.justification,
            "defined_at": self.defined_at,
        }


@dataclass(frozen=True)
class TreatmentPlan:
    """
    Risk treatment plan per ISO 42001 Clause 6.1.5.

    Aggregates all treatments for a risk assessment into a documented
    plan with responsibilities and timelines.

    Fields:
        plan_id:            Unique identifier (format: PLAN-XXX).
        assessment_id:      Reference to the RiskAssessment this plan addresses.
        treatments:         Tuple of RiskTreatment records in this plan.
        owner:              Identifier of the plan owner (role or person).
        priority:           Priority level (1=highest, 5=lowest).
        target_date:        Target implementation date (ISO8601 YYYY-MM-DD).
        status:             Plan status (draft/approved/in_progress/completed).
        created_at:         ISO8601 UTC timestamp of plan creation.
    """
    plan_id: str
    assessment_id: str
    treatments: tuple[RiskTreatment, ...]
    owner: str
    priority: int
    target_date: str
    status: str
    created_at: str

    def __post_init__(self) -> None:
        """Validate priority is within bounds."""
        if not 1 <= self.priority <= 5:
            raise ValueError(f"priority must be 1-5, got {self.priority}")
        if self.status not in ("draft", "approved", "in_progress", "completed"):
            raise ValueError(f"invalid status: {self.status}")

    def to_dict(self) -> dict:
        return {
            "plan_id": self.plan_id,
            "assessment_id": self.assessment_id,
            "treatments": [t.to_dict() for t in self.treatments],
            "owner": self.owner,
            "priority": self.priority,
            "target_date": self.target_date,
            "status": self.status,
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# Risk Level Computation
# ---------------------------------------------------------------------------

# ISO 42001 risk matrix: likelihood × impact → risk level
# Matrix values represent the risk level for each (likelihood, impact) pair
_RISK_MATRIX: Dict[Tuple[int, int], RiskLevel] = {
    # likelihood=1 (very unlikely)
    (1, 1): RiskLevel.very_low,
    (1, 2): RiskLevel.very_low,
    (1, 3): RiskLevel.low,
    (1, 4): RiskLevel.low,
    (1, 5): RiskLevel.medium,
    # likelihood=2 (unlikely)
    (2, 1): RiskLevel.very_low,
    (2, 2): RiskLevel.low,
    (2, 3): RiskLevel.medium,
    (2, 4): RiskLevel.medium,
    (2, 5): RiskLevel.high,
    # likelihood=3 (possible)
    (3, 1): RiskLevel.low,
    (3, 2): RiskLevel.medium,
    (3, 3): RiskLevel.medium,
    (3, 4): RiskLevel.high,
    (3, 5): RiskLevel.high,
    # likelihood=4 (likely)
    (4, 1): RiskLevel.low,
    (4, 2): RiskLevel.medium,
    (4, 3): RiskLevel.high,
    (4, 4): RiskLevel.high,
    (4, 5): RiskLevel.critical,
    # likelihood=5 (almost certain)
    (5, 1): RiskLevel.medium,
    (5, 2): RiskLevel.high,
    (5, 3): RiskLevel.high,
    (5, 4): RiskLevel.critical,
    (5, 5): RiskLevel.critical,
}


def compute_risk_level(likelihood: int, impact: int) -> RiskLevel:
    """
    Compute risk level from likelihood and impact scores using ISO 42001 matrix.

    Args:
        likelihood: Likelihood score (1-5, where 5 is most likely).
        impact:     Impact score (1-5, where 5 is most severe).

    Returns:
        RiskLevel computed from the risk matrix.

    Raises:
        ValueError: If likelihood or impact is outside valid range (1-5).
    """
    if not 1 <= likelihood <= 5:
        raise ValueError(f"likelihood must be 1-5, got {likelihood}")
    if not 1 <= impact <= 5:
        raise ValueError(f"impact must be 1-5, got {impact}")
    return _RISK_MATRIX[(likelihood, impact)]


# ---------------------------------------------------------------------------
# In-Memory Store
# ---------------------------------------------------------------------------

class RiskAssessmentStore:
    """
    In-memory, thread-safe store for risk assessments and treatment plans.

    Supports write and lookup by risk_id, assessment_id, and treatment_id.
    No persistence layer — in-memory only, matching the ComplianceStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._risks: List[IdentifiedRisk] = []
        self._assessments: List[RiskAssessment] = []
        self._treatments: List[RiskTreatment] = []
        self._plans: List[TreatmentPlan] = []
        self._org_items: List[OrgRiskAndOpportunity] = []
        self._acceptance_criteria: List[RiskAcceptanceCriteria] = []

    # ------------------------------------------------------------------
    # Risk write / read
    # ------------------------------------------------------------------

    def add_risk(self, risk: IdentifiedRisk) -> None:
        """Store an identified risk."""
        with self._lock:
            self._risks.append(risk)

    def get_risk(self, risk_id: str) -> Optional[IdentifiedRisk]:
        """Return the risk with the given risk_id, or None."""
        with self._lock:
            for r in self._risks:
                if r.risk_id == risk_id:
                    return r
            return None

    def list_all_risks(self) -> List[IdentifiedRisk]:
        """Return all identified risks."""
        with self._lock:
            return list(self._risks)

    # ------------------------------------------------------------------
    # Assessment write / read
    # ------------------------------------------------------------------

    def add_assessment(self, assessment: RiskAssessment) -> None:
        """Store a risk assessment."""
        with self._lock:
            self._assessments.append(assessment)

    def get_assessment(self, assessment_id: str) -> Optional[RiskAssessment]:
        """Return the assessment with the given assessment_id, or None."""
        with self._lock:
            for a in self._assessments:
                if a.assessment_id == assessment_id:
                    return a
            return None

    def get_assessments_by_risk(self, risk_id: str) -> List[RiskAssessment]:
        """Return all assessments for the given risk_id."""
        with self._lock:
            return [a for a in self._assessments if a.risk_id == risk_id]

    def list_all_assessments(self) -> List[RiskAssessment]:
        """Return all risk assessments."""
        with self._lock:
            return list(self._assessments)

    # ------------------------------------------------------------------
    # Treatment write / read
    # ------------------------------------------------------------------

    def add_treatment(self, treatment: RiskTreatment) -> None:
        """Store a risk treatment."""
        with self._lock:
            self._treatments.append(treatment)

    def get_treatment(self, treatment_id: str) -> Optional[RiskTreatment]:
        """Return the treatment with the given treatment_id, or None."""
        with self._lock:
            for t in self._treatments:
                if t.treatment_id == treatment_id:
                    return t
            return None

    def get_treatments_by_assessment(
        self, assessment_id: str
    ) -> List[RiskTreatment]:
        """Return all treatments for the given assessment_id."""
        with self._lock:
            return [t for t in self._treatments if t.assessment_id == assessment_id]

    def list_all_treatments(self) -> List[RiskTreatment]:
        """Return all risk treatments."""
        with self._lock:
            return list(self._treatments)

    # ------------------------------------------------------------------
    # Treatment plan write / read
    # ------------------------------------------------------------------

    def add_plan(self, plan: TreatmentPlan) -> None:
        """Store a treatment plan."""
        with self._lock:
            self._plans.append(plan)

    def get_plan(self, plan_id: str) -> Optional[TreatmentPlan]:
        """Return the plan with the given plan_id, or None."""
        with self._lock:
            for p in self._plans:
                if p.plan_id == plan_id:
                    return p
            return None

    def get_plans_by_assessment(
        self, assessment_id: str
    ) -> List[TreatmentPlan]:
        """Return all plans for the given assessment_id."""
        with self._lock:
            return [p for p in self._plans if p.assessment_id == assessment_id]

    def list_all_plans(self) -> List[TreatmentPlan]:
        """Return all treatment plans."""
        with self._lock:
            return list(self._plans)

    # ------------------------------------------------------------------
    # Organizational risk / opportunity (WQ-UNI-3527)
    # ------------------------------------------------------------------

    def add_org_item(self, item: OrgRiskAndOpportunity) -> None:
        """Store an organizational risk or opportunity."""
        with self._lock:
            self._org_items.append(item)

    def get_org_item(self, org_item_id: str) -> Optional[OrgRiskAndOpportunity]:
        """Return the org item with the given id, or None."""
        with self._lock:
            for item in self._org_items:
                if item.org_item_id == org_item_id:
                    return item
            return None

    def list_all_org_items(self) -> List[OrgRiskAndOpportunity]:
        """Return all organizational risks and opportunities."""
        with self._lock:
            return list(self._org_items)

    def list_org_items_by_type(self, category: OrgItemType) -> List[OrgRiskAndOpportunity]:
        """Return org items filtered by type (risk or opportunity)."""
        with self._lock:
            return [i for i in self._org_items if i.category == category]

    # ------------------------------------------------------------------
    # Risk acceptance criteria (WQ-UNI-3527)
    # ------------------------------------------------------------------

    def add_acceptance_criteria(self, criteria: RiskAcceptanceCriteria) -> None:
        """Store risk acceptance criteria."""
        with self._lock:
            self._acceptance_criteria.append(criteria)

    def get_acceptance_criteria(self, criteria_id: str) -> Optional[RiskAcceptanceCriteria]:
        """Return acceptance criteria by id, or None."""
        with self._lock:
            for c in self._acceptance_criteria:
                if c.criteria_id == criteria_id:
                    return c
            return None

    def get_acceptance_criteria_by_level(self, risk_level: RiskLevel) -> Optional[RiskAcceptanceCriteria]:
        """Return acceptance criteria for a specific risk level."""
        with self._lock:
            for c in self._acceptance_criteria:
                if c.risk_level == risk_level:
                    return c
            return None

    def list_all_acceptance_criteria(self) -> List[RiskAcceptanceCriteria]:
        """Return all acceptance criteria."""
        with self._lock:
            return list(self._acceptance_criteria)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class RiskAssessmentEngine:
    """
    Orchestrates AI risk assessment and treatment planning per ISO 42001 Clause 6.1.

    Responsibilities:
      - identify_risks(): Identify AI system risks with categorization.
      - assess_risk_level(): Evaluate likelihood and impact to determine risk level.
      - define_treatment(): Specify treatment approach with UCL control linkage.
      - link_ucl_control(): Associate treatment with UCL controls (WQ-UNI-002).
      - create_treatment_plan(): Aggregate treatments into documented plans.

    All operations write to the provided RiskAssessmentStore.
    All outputs are deterministic and reproducible with identical inputs.

    UCL control traceability:
      RiskTreatment records carry ucl_control_ids, linking each treatment
      to UCL controls defined in WQ-UNI-002 (Unified Control Layer).
    """

    def __init__(
        self,
        store: RiskAssessmentStore,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._store = store
        self._control_writer = control_writer
        self._incident_engine = IncidentResponseEngine()

    def identify_risks(
        self,
        risk_id: str,
        title: str,
        description: str,
        category: RiskCategory,
        source: str,
        recorded_at: Optional[str] = None,
    ) -> IdentifiedRisk:
        """
        Identify and record an AI system risk per ISO 42001 Clause 6.1.2.

        Args:
            risk_id:       Unique identifier (format: RISK-XXX).
            title:         Short descriptive title.
            description:   Detailed description of the risk scenario.
            category:      RiskCategory classification.
            source:        AI system component or process generating this risk.
            recorded_at:   Optional ISO8601 UTC timestamp (defaults to now).

        Returns:
            IdentifiedRisk record persisted to the store.
        """
        if recorded_at is None:
            recorded_at = datetime.now(timezone.utc).isoformat()
        risk = IdentifiedRisk(
            risk_id=risk_id,
            title=title,
            description=description,
            category=category,
            source=source,
            identified_at=recorded_at,
        )
        self._store.add_risk(risk)
        return risk

    def assess_risk_level(
        self,
        assessment_id: str,
        risk_id: str,
        likelihood: int,
        impact: int,
        rationale: str,
        assessed_by: str,
        recorded_at: Optional[str] = None,
    ) -> RiskAssessment:
        """
        Assess an identified risk per ISO 42001 Clause 6.1.3.

        Evaluates likelihood and impact to determine overall risk level
        using the ISO 42001 risk matrix.

        Args:
            assessment_id: Unique identifier (format: ASSESS-XXX).
            risk_id:       Reference to the IdentifiedRisk being assessed.
            likelihood:    Likelihood score (1-5, where 5 is most likely).
            impact:        Impact score (1-5, where 5 is most severe).
            rationale:     Written justification for the scores assigned.
            assessed_by:   Identifier of the assessor.
            recorded_at:   Optional ISO8601 UTC timestamp (defaults to now).

        Returns:
            RiskAssessment record persisted to the store.

        Raises:
            ValueError: If likelihood or impact is outside valid range (1-5).
        """
        if recorded_at is None:
            recorded_at = datetime.now(timezone.utc).isoformat()

        # Validate likelihood and impact before creating assessment (WQ-UNI-176)
        if not 1 <= likelihood <= 5:
            self._write_control_violation(
                rule_id="iso42001-risk-invalid-likelihood",
                actor_id=assessed_by,
                violation_reason=f"likelihood must be 1-5, got {likelihood}",
            )
            raise ValueError(f"likelihood must be 1-5, got {likelihood}")
        if not 1 <= impact <= 5:
            self._write_control_violation(
                rule_id="iso42001-risk-invalid-impact",
                actor_id=assessed_by,
                violation_reason=f"impact must be 1-5, got {impact}",
            )
            raise ValueError(f"impact must be 1-5, got {impact}")

        risk_level = compute_risk_level(likelihood, impact)
        assessment = RiskAssessment(
            assessment_id=assessment_id,
            risk_id=risk_id,
            likelihood=likelihood,
            impact=impact,
            risk_level=risk_level,
            rationale=rationale,
            assessed_at=recorded_at,
            assessed_by=assessed_by,
        )
        self._store.add_assessment(assessment)
        return assessment

    def define_treatment(
        self,
        treatment_id: str,
        assessment_id: str,
        treatment_type: RiskTreatmentType,
        description: str,
        ucl_control_ids: Tuple[str, ...],
        residual_risk_level: RiskLevel,
        justification: str,
        defined_at: Optional[str] = None,
    ) -> RiskTreatment:
        """
        Define a risk treatment per ISO 42001 Clause 6.1.4.

        Specifies the treatment approach and links to UCL controls that
        implement the treatment.

        Args:
            treatment_id:         Unique identifier (format: TREAT-XXX).
            assessment_id:        Reference to the RiskAssessment being treated.
            treatment_type:       RiskTreatmentType (avoid/mitigate/transfer/accept).
            description:          Detailed description of the treatment approach.
            ucl_control_ids:      Tuple of UCL control IDs (WQ-UNI-002).
            residual_risk_level:  Expected RiskLevel after treatment.
            justification:        Rationale for selecting this treatment.
            defined_at:           Optional ISO8601 UTC timestamp (defaults to now).

        Returns:
            RiskTreatment record persisted to the store.
        """
        if defined_at is None:
            defined_at = datetime.now(timezone.utc).isoformat()
        treatment = RiskTreatment(
            treatment_id=treatment_id,
            assessment_id=assessment_id,
            treatment_type=treatment_type,
            description=description,
            ucl_control_ids=ucl_control_ids,
            residual_risk_level=residual_risk_level,
            justification=justification,
            defined_at=defined_at,
        )
        self._store.add_treatment(treatment)
        return treatment

    def link_ucl_control(
        self,
        treatment_id: str,
        ucl_control_id: str,
    ) -> Optional[RiskTreatment]:
        """
        Link a UCL control to an existing risk treatment.

        Note: Since RiskTreatment is frozen, this returns a new treatment
        record with the additional UCL control ID appended.

        Args:
            treatment_id:   The treatment to update.
            ucl_control_id: UCL control ID to link (WQ-UNI-002).

        Returns:
            Updated RiskTreatment record, or None if treatment not found.
        """
        treatment = self._store.get_treatment(treatment_id)
        if treatment is None:
            return None
        updated_control_ids = tuple(
            list(treatment.ucl_control_ids) + [ucl_control_id]
        )
        updated = RiskTreatment(
            treatment_id=treatment.treatment_id,
            assessment_id=treatment.assessment_id,
            treatment_type=treatment.treatment_type,
            description=treatment.description,
            ucl_control_ids=updated_control_ids,
            residual_risk_level=treatment.residual_risk_level,
            justification=treatment.justification,
            defined_at=treatment.defined_at,
        )
        self._store.add_treatment(updated)
        return updated

    def create_treatment_plan(
        self,
        plan_id: str,
        assessment_id: str,
        treatment_ids: Tuple[str, ...],
        owner: str,
        priority: int,
        target_date: str,
        status: str = "draft",
        recorded_at: Optional[str] = None,
    ) -> TreatmentPlan:
        """
        Create a treatment plan per ISO 42001 Clause 6.1.5.

        Aggregates treatments into a documented plan with responsibilities
        and timelines.

        Args:
            plan_id:         Unique identifier (format: PLAN-XXX).
            assessment_id:   Reference to the RiskAssessment this plan addresses.
            treatment_ids:   Tuple of treatment IDs to include in the plan.
            owner:           Identifier of the plan owner.
            priority:        Priority level (1=highest, 5=lowest).
            target_date:     Target implementation date (ISO8601 YYYY-MM-DD).
            status:          Plan status (draft/approved/in_progress/completed).
            recorded_at:     Optional ISO8601 UTC timestamp (defaults to now).

        Returns:
            TreatmentPlan record persisted to the store.

        Raises:
            ValueError: If priority is outside valid range (1-5) or status invalid.
        """
        if recorded_at is None:
            recorded_at = datetime.now(timezone.utc).isoformat()
        treatments = []
        for tid in treatment_ids:
            treatment = self._store.get_treatment(tid)
            if treatment is None:
                raise ValueError(f"treatment not found: {tid}")
            treatments.append(treatment)
        plan = TreatmentPlan(
            plan_id=plan_id,
            assessment_id=assessment_id,
            treatments=tuple(treatments),
            owner=owner,
            priority=priority,
            target_date=target_date,
            status=status,
            created_at=recorded_at,
        )
        self._store.add_plan(plan)
        return plan

    def get_risk_with_assessment(
        self, risk_id: str
    ) -> Optional[Dict]:
        """
        Retrieve a risk with all its assessments and treatments.

        Args:
            risk_id: The risk identifier to look up.

        Returns:
            Dictionary with risk, assessments, and treatments, or None if not found.
        """
        risk = self._store.get_risk(risk_id)
        if risk is None:
            return None
        assessments = self._store.get_assessments_by_risk(risk_id)
        result = {
            "risk": risk.to_dict(),
            "assessments": [a.to_dict() for a in assessments],
            "treatments": [],
        }
        for assessment in assessments:
            treatments = self._store.get_treatments_by_assessment(
                assessment.assessment_id
            )
            result["treatments"].extend([t.to_dict() for t in treatments])
        return result

    # ------------------------------------------------------------------
    # Organizational risk / opportunity (WQ-UNI-3527)
    # ------------------------------------------------------------------

    def identify_organizational_risk(
        self,
        title: str,
        description: str,
        priority: int,
        identified_by: str,
        linked_objective_id: Optional[str] = None,
        linked_risk_id: Optional[str] = None,
        recorded_at: Optional[str] = None,
    ) -> OrgRiskAndOpportunity:
        """Identify an organizational risk to the AIMS per ISO 42001 6.1."""
        if recorded_at is None:
            recorded_at = datetime.now(timezone.utc).isoformat()
        org_item_id = f"ORG-{uuid.uuid4().hex[:8].upper()}"
        item = OrgRiskAndOpportunity(
            org_item_id=org_item_id,
            title=title,
            description=description,
            category=OrgItemType.risk,
            priority=priority,
            linked_objective_id=linked_objective_id,
            linked_risk_id=linked_risk_id,
            identified_at=recorded_at,
            identified_by=identified_by,
        )
        self._store.add_org_item(item)
        return item

    def identify_opportunity(
        self,
        title: str,
        description: str,
        priority: int,
        identified_by: str,
        linked_objective_id: Optional[str] = None,
        recorded_at: Optional[str] = None,
    ) -> OrgRiskAndOpportunity:
        """Identify an opportunity to improve the AIMS per ISO 42001 6.1."""
        if recorded_at is None:
            recorded_at = datetime.now(timezone.utc).isoformat()
        org_item_id = f"OPP-{uuid.uuid4().hex[:8].upper()}"
        item = OrgRiskAndOpportunity(
            org_item_id=org_item_id,
            title=title,
            description=description,
            category=OrgItemType.opportunity,
            priority=priority,
            linked_objective_id=linked_objective_id,
            linked_risk_id=None,
            identified_at=recorded_at,
            identified_by=identified_by,
        )
        self._store.add_org_item(item)
        return item

    def define_acceptance_criteria(
        self,
        risk_level: RiskLevel,
        max_retention_days: int,
        requires_management_signoff: bool,
        justification_required: bool,
        defined_by: str,
        recorded_at: Optional[str] = None,
    ) -> RiskAcceptanceCriteria:
        """Define risk acceptance criteria per ISO 42001 6.1."""
        if recorded_at is None:
            recorded_at = datetime.now(timezone.utc).isoformat()
        criteria_id = f"RAC-{uuid.uuid4().hex[:8].upper()}"
        criteria = RiskAcceptanceCriteria(
            criteria_id=criteria_id,
            risk_level=risk_level,
            max_retention_days=max_retention_days,
            requires_management_signoff=requires_management_signoff,
            justification_required=justification_required,
            defined_at=recorded_at,
            defined_by=defined_by,
        )
        self._store.add_acceptance_criteria(criteria)
        return criteria

    def check_acceptance_criteria(self, risk_level: RiskLevel) -> Optional[RiskAcceptanceCriteria]:
        """Return acceptance criteria for a risk level, or None if not defined."""
        return self._store.get_acceptance_criteria_by_level(risk_level)

    def list_org_risks(self) -> List[OrgRiskAndOpportunity]:
        """List all organizational risks."""
        return self._store.list_org_items_by_type(OrgItemType.risk)

    def list_opportunities(self) -> List[OrgRiskAndOpportunity]:
        """List all opportunities."""
        return self._store.list_org_items_by_type(OrgItemType.opportunity)

    def _write_control_violation(
        self,
        rule_id: str,
        actor_id: str,
        violation_reason: str,
    ) -> None:
        """
        Write a ControlViolationRecord for ISO 42001 risk assessment violations (WQ-UNI-176).

        Args:
            rule_id: Identifier for the rule that was violated.
            actor_id: Identity of the actor who triggered the violation.
            violation_reason: Human-readable description of the violation.
        """
        if not _CONTROL_VIOLATION_AVAILABLE or self._control_writer is None:
            return

        record = ControlViolationRecord(
            control_id="UCL-013",
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="iso42001_risk_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ISO 42001 risk engine emission",
        )

        trace_id = f"iso42001-risk-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)


# ---------------------------------------------------------------------------
# Predefined Risk Catalogue (ISO 42001 AI System Risks)
# ---------------------------------------------------------------------------

class AIRiskCatalogue:
    """
    Predefined catalogue of common AI system risks per ISO 42001.

    Provides standard risk definitions that can be instantiated via
    RiskAssessmentEngine.identify_risks().
    """

    @staticmethod
    def model_bias_risk(risk_id: str = "RISK-001") -> IdentifiedRisk:
        """
        Model bias and fairness risk.

        Risk: AI model produces discriminatory outputs affecting protected groups.
        """
        return IdentifiedRisk(
            risk_id=risk_id,
            title="Model Bias and Fairness",
            description=(
                "AI model may produce discriminatory or biased outputs that "
                "adversely affect protected groups, leading to unfair treatment "
                "and potential regulatory violations."
            ),
            category=RiskCategory.fairness,
            source="ML model training data and algorithm design",
            identified_at=datetime.now(timezone.utc).isoformat(),
        )

    @staticmethod
    def data_poisoning_risk(risk_id: str = "RISK-002") -> IdentifiedRisk:
        """
        Data poisoning attack risk.

        Risk: Adversarial manipulation of training data compromises model integrity.
        """
        return IdentifiedRisk(
            risk_id=risk_id,
            title="Data Poisoning Attack",
            description=(
                "Adversarial actors may manipulate training data to compromise "
                "model integrity, causing incorrect or malicious outputs."
            ),
            category=RiskCategory.security,
            source="Training data pipeline and external data sources",
            identified_at=datetime.now(timezone.utc).isoformat(),
        )

    @staticmethod
    def model_drift_risk(risk_id: str = "RISK-003") -> IdentifiedRisk:
        """
        Model drift and degradation risk.

        Risk: Model performance degrades over time due to changing data patterns.
        """
        return IdentifiedRisk(
            risk_id=risk_id,
            title="Model Drift and Degradation",
            description=(
                "Model performance may degrade over time as input data distributions "
                "shift, leading to reduced accuracy and reliability in production."
            ),
            category=RiskCategory.reliability,
            source="Production model inference pipeline",
            identified_at=datetime.now(timezone.utc).isoformat(),
        )

    @staticmethod
    def privacy_leakage_risk(risk_id: str = "RISK-004") -> IdentifiedRisk:
        """
        Privacy leakage and data exposure risk.

        Risk: AI system inadvertently exposes or leaks sensitive personal data.
        """
        return IdentifiedRisk(
            risk_id=risk_id,
            title="Privacy Leakage and Data Exposure",
            description=(
                "AI system may inadvertently expose sensitive personal data through "
                "model outputs, memorization, or inference attacks, violating "
                "privacy regulations and individual rights."
            ),
            category=RiskCategory.privacy,
            source="Model inference and output generation",
            identified_at=datetime.now(timezone.utc).isoformat(),
        )

    @staticmethod
    def lack_of_explainability_risk(risk_id: str = "RISK-005") -> IdentifiedRisk:
        """
        Lack of explainability and transparency risk.

        Risk: AI system decisions cannot be explained or understood by stakeholders.
        """
        return IdentifiedRisk(
            risk_id=risk_id,
            title="Lack of Explainability and Transparency",
            description=(
                "AI system operates as a 'black box' without sufficient "
                "explainability, preventing stakeholders from understanding "
                "decision rationale and undermining trust and accountability."
            ),
            category=RiskCategory.transparency,
            source="Complex ML models (deep learning, ensemble methods)",
            identified_at=datetime.now(timezone.utc).isoformat(),
        )


# ---------------------------------------------------------------------------
# WQ-UNI-3527 -- Organizational Risk & Opportunity + Risk Acceptance Criteria
# ---------------------------------------------------------------------------

class OrgItemType(str, enum.Enum):
    """Classification for organizational items affecting AIMS effectiveness."""
    risk = "risk"
    opportunity = "opportunity"


@dataclass(frozen=True)
class OrgRiskAndOpportunity:
    """An organizational risk or opportunity affecting the AIMS per ISO 42001 6.1.

    Extends AI-specific risk assessment with organizational factors:
    regulatory changes, resource constraints, stakeholder conflicts (risks)
    and process improvements, new tooling, framework alignment (opportunities).
    """
    org_item_id: str
    title: str
    description: str
    category: OrgItemType
    priority: int
    linked_objective_id: Optional[str]
    linked_risk_id: Optional[str]
    identified_at: str
    identified_by: str

    def __post_init__(self) -> None:
        if not 1 <= self.priority <= 5:
            raise ValueError(f"priority must be 1-5, got {self.priority}")

    def to_dict(self) -> dict:
        return {
            "org_item_id": self.org_item_id,
            "title": self.title,
            "description": self.description,
            "category": self.category.value,
            "priority": self.priority,
            "linked_objective_id": self.linked_objective_id,
            "linked_risk_id": self.linked_risk_id,
            "identified_at": self.identified_at,
            "identified_by": self.identified_by,
        }


@dataclass(frozen=True)
class RiskAcceptanceCriteria:
    """Criteria for accepting residual risk per ISO 42001 6.1.

    Defines thresholds for when risk may be accepted rather than treated,
    including management signoff requirements and retention periods.
    """
    criteria_id: str
    risk_level: RiskLevel
    max_retention_days: int
    requires_management_signoff: bool
    justification_required: bool
    defined_at: str
    defined_by: str

    def to_dict(self) -> dict:
        return {
            "criteria_id": self.criteria_id,
            "risk_level": self.risk_level.value,
            "max_retention_days": self.max_retention_days,
            "requires_management_signoff": self.requires_management_signoff,
            "justification_required": self.justification_required,
            "defined_at": self.defined_at,
            "defined_by": self.defined_by,
        }
