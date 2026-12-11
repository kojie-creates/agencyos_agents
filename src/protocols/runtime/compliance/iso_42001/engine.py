"""ISO/IEC 42001 scoped AI management system umbrella engine."""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.compliance.iso_42001.ai_objectives import (
    AIObjectivesEngine,
    AIObjectivesStore,
)
from src.protocols.runtime.compliance.iso_42001.change_planning import (
    ChangePlanningEngine,
    ChangePlanningStore,
)
from src.protocols.runtime.compliance.iso_42001.communication import (
    CommunicationEngine,
    CommunicationStore,
)
from src.protocols.runtime.compliance.iso_42001.documented_info import (
    DocumentInfoEngine,
    DocumentInfoStore,
)
from src.protocols.runtime.compliance.iso_42001.impact_assessment import (
    ImpactAssessmentEngine,
    ImpactAssessmentStore,
)
from src.protocols.runtime.compliance.iso_42001.improvement import (
    ImprovementEngine,
    ImprovementStore,
    NonconformityStore,
)
from src.protocols.runtime.compliance.iso_42001.internal_audit import (
    InternalAuditEngine,
    InternalAuditStore,
)
from src.protocols.runtime.compliance.iso_42001.lifecycle_documentation import (
    LifecycleDocumentationEngine,
)
from src.protocols.runtime.compliance.iso_42001.management_review import (
    ManagementReviewEngine,
    ManagementReviewStore,
)
from src.protocols.runtime.compliance.iso_42001.monitoring import (
    MonitoringEngine,
    MonitoringStore,
)
from src.protocols.runtime.compliance.iso_42001.operational_controls import (
    OperationalControlsEngine,
    OperationalControlsStore,
)
from src.protocols.runtime.compliance.iso_42001.personnel_competence import (
    PersonnelCompetenceEngine,
    PersonnelCompetenceStore,
)
from src.protocols.runtime.compliance.iso_42001.requirement_matrix import (
    ApplicabilityRegister,
    register,
)
from src.protocols.runtime.compliance.iso_42001.resources import (
    ResourcesEngine,
    ResourcesStore,
)
from src.protocols.runtime.compliance.iso_42001.risk_assessment import (
    RiskAssessmentEngine,
    RiskAssessmentStore,
)

try:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter
except ImportError:  # pragma: no cover
    ControlViolationWriter = None  # type: ignore


class ISO42001Engine:
    """Scoped ISO/IEC 42001 AI management system compliance surface."""

    FRAMEWORK_ID = "ISO_42001"
    FRAMEWORK_NAME = "ISO/IEC 42001:2023"
    STATUS = "scoped_matrix"

    def __init__(
        self,
        *,
        control_writer: Optional["ControlViolationWriter"] = None,
        risk_store: Optional[RiskAssessmentStore] = None,
        personnel_store: Optional[PersonnelCompetenceStore] = None,
        lifecycle_engine: Optional[LifecycleDocumentationEngine] = None,
        requirement_register: Optional[ApplicabilityRegister] = None,
        objectives_store: Optional[AIObjectivesStore] = None,
        change_store: Optional[ChangePlanningStore] = None,
        impact_store: Optional[ImpactAssessmentStore] = None,
        resources_store: Optional[ResourcesStore] = None,
        communication_store: Optional[CommunicationStore] = None,
        doc_info_store: Optional[DocumentInfoStore] = None,
        operational_controls_store: Optional[OperationalControlsStore] = None,
        monitoring_store: Optional[MonitoringStore] = None,
        audit_store: Optional[InternalAuditStore] = None,
        management_review_store: Optional[ManagementReviewStore] = None,
        improvement_store: Optional[ImprovementStore] = None,
        nc_store: Optional[NonconformityStore] = None,
    ) -> None:
        self.risk_assessment = RiskAssessmentEngine(
            risk_store or RiskAssessmentStore(),
            control_writer=control_writer,
        )
        self.personnel_competence = PersonnelCompetenceEngine(
            personnel_store or PersonnelCompetenceStore(),
            control_writer=control_writer,
        )
        self.lifecycle_documentation = lifecycle_engine or LifecycleDocumentationEngine(
            control_writer=control_writer,
        )
        self.ai_objectives = AIObjectivesEngine(
            objectives_store or AIObjectivesStore(),
        )
        self.change_planning = ChangePlanningEngine(
            change_store or ChangePlanningStore(),
        )
        self.impact_assessment = ImpactAssessmentEngine(
            impact_store or ImpactAssessmentStore(),
        )
        self.resources = ResourcesEngine(
            resources_store or ResourcesStore(),
        )
        self.communication = CommunicationEngine(
            communication_store or CommunicationStore(),
        )
        self.documented_info = DocumentInfoEngine(
            doc_info_store or DocumentInfoStore(),
        )
        self.operational_controls = OperationalControlsEngine(
            operational_controls_store or OperationalControlsStore(),
        )
        self.monitoring = MonitoringEngine(
            monitoring_store or MonitoringStore(),
        )
        self.internal_audit = InternalAuditEngine(
            audit_store or InternalAuditStore(),
        )
        self.management_review = ManagementReviewEngine(
            management_review_store or ManagementReviewStore(),
        )
        self.improvement = ImprovementEngine(
            improvement_store=improvement_store or ImprovementStore(),
            nc_store=nc_store or NonconformityStore(),
        )
        self._register = requirement_register or register

    def coverage_summary(self) -> dict[str, object]:
        """Return the honest coverage claim from the canonical requirement matrix.

        The matrix at runtime/compliance/iso_42001/requirement_matrix.py is
        the single source of truth for all ISO 42001 coverage claims.
        """
        cr = self._register.certification_readiness()
        return {
            "framework_id": self.FRAMEWORK_ID,
            "framework_name": self.FRAMEWORK_NAME,
            "status": self.STATUS,
            "matrix_total_entries": self._register.summary["total"],
            "implemented": self._register.summary["implemented"],
            "partial": self._register.summary["partial"],
            "documented": self._register.summary["documented"],
            "runtime_wired": self._register.summary["runtime_wired"],
            "gap": self._register.summary["gap"],
            "not_applicable": self._register.summary["not_applicable"],
            "coverage_pct": self._register.coverage_pct(),
            "certification_ready": cr["certification_ready"],
            "certification_rationale": cr["rationale"],
            "evidence_modules": (
                "runtime/compliance/iso_42001/requirement_matrix.py",
                "runtime/compliance/iso_42001/risk_assessment.py",
                "runtime/compliance/iso_42001/personnel_competence.py",
                "runtime/compliance/iso_42001/lifecycle_documentation.py",
                "runtime/compliance/iso_42001/operational_controls.py",
                "runtime/compliance/iso_42001/monitoring.py",
                "runtime/compliance/iso_42001/internal_audit.py",
                "runtime/compliance/iso_42001/management_review.py",
                "runtime/compliance/iso_42001/improvement.py",
            ),
            "not_claimed": "full-standard certification coverage",
        }
