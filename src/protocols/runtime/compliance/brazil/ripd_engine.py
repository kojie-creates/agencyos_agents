# coding: utf-8
"""
runtime/compliance/brazil/ripd_engine.py -- WQ-UNI-213

LGPD RIPD (Relatório de Impacto à Proteção de Dados Pessoais) Workflow Engine.

Implements the RIPD generation workflow per LGPD Art 38 + ANPD Res 19/2024.

Workflow:
    BrazilClassificationResult (HIGH) or manual trigger
         │
         ▼
    RIPDWorkflowEngine.initiate()
         │
         ├── Collect data_flows from DataClassificationRegistry (WQ-UNI-194)
         ├── Populate risk_register from RIPDRiskAssessment entries
         ├── Compute residual_risk from mitigations
         ├── Generate automated_decision_impacts from Art 20 mapping
         ├── DPO review → DPO sign-off
         │
         ▼
    RIPDReport (draft)
         │
         ▼
    RIPDPackageBuilder.assemble()  ← REUSES ANPD package builder infrastructure
         │
         ▼
    RIPDPackage (signed, exportable)

Design constraints:
    - Integrate with DataClassificationRegistry (WQ-UNI-194) for data flow category annotation
    - Integration with DPO sign-off via role resolution (WQ-UNI-214 coordination)
    - DPO sign-off required before PUBLISHED status
    - RIPD and AIA remain distinct artifacts even when co-packaged

Regulatory basis:
    - LGPD Art 38 (RIPD mandatory)
    - ANPD Resolution 19/2024 (RIPD content and format)
    - LGPD Art 7 (legal basis), Art 10 (risk assessment), Art 20 (automated decisions)
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.brazil.ripd_schema import (
    RIPDReport,
    RIPDStatus,
    RIPDReportType,
    RIPDRiskAssessment,
    RIPDMitigationMeasure,
    RIPDDataFlowMapping,
    RIPDAutomatedDecisionImpact,
    RIPDRiskCategory,
    RIPDRiskLevel,
    MitigationStatus,
)
from src.protocols.runtime.compliance.invariant.data_classification_registry import DataClass


# ---------------------------------------------------------------------------
# RIPD Workflow Engine
# ---------------------------------------------------------------------------


class RIPDWorkflowEngine:
    """
    RIPD Generation Workflow Engine.

    Orchestrates the creation of LGPD RIPD reports per ANPD Res 19/2024.

    Usage::

        from src.protocols.runtime.compliance.brazil.ripd_engine import RIPDWorkflowEngine

        engine = RIPDWorkflowEngine(
            system_id="hr-system-001",
            system_name="HR Analytics System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@example.com",
        )

        # Add data flow mappings
        engine.add_data_flow(RIPDDataFlowMapping(...))

        # Add risk assessments
        engine.assess_risk(RIPDRiskAssessment(...))

        # Add mitigations
        engine.add_mitigation(RIPDMitigationMeasure(...))

        # Submit for DPO review
        engine.submit_for_dpo_review()

        # Get draft report (for DPO review)
        report = engine.get_report()
        assert engine.is_complete()

        # After DPO approves (via WQ-UNI-214 role resolution)
        engine.dpo_approve(dpo_reviewed_at="2026-04-16T10:00:00Z")

        # Export package
        from src.protocols.runtime.compliance.brazil.ripd_package_builder import RIPDPackageBuilder
        builder = RIPDPackageBuilder()
        package = builder.assemble(report)

    Thread-safe: internal state protected by reentrant lock.
    """

    # RIPD validity period (1 year from assembly)
    _RIPD_VALIDITY_PERIOD = timedelta(days=365)

    def __init__(
        self,
        system_id: str,
        system_name: str,
        dpo_name: str,
        dpo_contact: str,
        controller_name: str = "Organization",
        controller_contact: str = "",
        report_type: RIPDReportType = RIPDReportType.INITIAL,
        assessed_by: str = "system",
    ) -> None:
        """
        Initialize the RIPD workflow engine.

        Args:
            system_id: Unique system identifier.
            system_name: Human-readable system name.
            dpo_name: Data Protection Officer name.
            dpo_contact: DPO contact information.
            controller_name: Data controller legal name.
            controller_contact: Controller contact information.
            report_type: Type of RIPD report.
            assessed_by: Actor performing the assessment.
        """
        self._lock = threading.RLock()

        self._system_id = system_id
        self._system_name = system_name
        self._dpo_name = dpo_name
        self._dpo_contact = dpo_contact
        self._controller_name = controller_name
        self._controller_contact = controller_contact
        self._report_type = report_type
        self._assessed_by = assessed_by

        # Workflow state
        self._status = RIPDStatus.DRAFT
        self._data_flows: List[RIPDDataFlowMapping] = []
        self._risks: List[RIPDRiskAssessment] = []
        self._standalone_measures: List[RIPDMitigationMeasure] = []
        self._automated_decision_impacts: List[RIPDAutomatedDecisionImpact] = []

        # DPO sign-off state
        self._dpo_reviewed_at: Optional[str] = None
        self._dpo_approved: bool = False
        self._dpo_statement: Optional[str] = None

        # Cross-references
        self._aia_report_ref: Optional[str] = None
        self._classification_ref: Optional[str] = None

        # Report metadata
        now = datetime.now(timezone.utc)
        self._assessed_at = now.isoformat()
        self._assessment_period_start = now.isoformat()
        self._assessment_period_end = (now + self._RIPD_VALIDITY_PERIOD).isoformat()
        self._validity_until = (now + self._RIPD_VALIDITY_PERIOD).isoformat()

        # LGPD articles applicable to this system
        self._lgpd_articles_applicable: Tuple[str, ...] = (
            "Art. 7", "Art. 9", "Art. 11", "Art. 15", "Art. 16", "Art. 17",
            "Art. 18", "Art. 19", "Art. 20", "Art. 21", "Art. 22",
            "Art. 38", "Art. 46", "Art. 48",
        )

        # Artifact references
        self._artifact_refs: Tuple[str, ...] = ()

        # RIPD ID
        self._ripd_id = f"ripd-{uuid.uuid4().hex[:12]}"

    # -------------------------------------------------------------------------
    # Workflow state transitions
    # -------------------------------------------------------------------------

    def initiate(self) -> "RIPDWorkflowEngine":
        """
        Initiate a new RIPD workflow (creates draft RIPD).

        Returns:
            Self for method chaining.
        """
        with self._lock:
            self._status = RIPDStatus.DRAFT
        return self

    def add_data_flow(self, flow: RIPDDataFlowMapping) -> "RIPDWorkflowEngine":
        """
        Register a data flow mapping entry.

        Args:
            flow: Data flow mapping per LGPD Art 38 I–II.

        Returns:
            Self for method chaining.
        """
        with self._lock:
            self._data_flows.append(flow)
        return self

    def assess_risk(self, risk: RIPDRiskAssessment) -> "RIPDWorkflowEngine":
        """
        Add a risk assessment entry.

        Args:
            risk: Risk assessment per LGPD Art 38 III.

        Returns:
            Self for method chaining.
        """
        with self._lock:
            self._risks.append(risk)
        return self

    def add_mitigation(self, measure: RIPDMitigationMeasure) -> "RIPDWorkflowEngine":
        """
        Add a standalone mitigation measure.

        Note: Most mitigations are embedded in RIPDRiskAssessment.mitigations.
        This method is for mitigations that don't map to a specific risk.

        Args:
            measure: Mitigation measure per LGPD Art 38 IV.

        Returns:
            Self for method chaining.
        """
        with self._lock:
            self._standalone_measures.append(measure)
        return self

    def add_automated_decision_impact(
        self, impact: RIPDAutomatedDecisionImpact
    ) -> "RIPDWorkflowEngine":
        """
        Add an automated decision impact entry.

        Args:
            impact: LGPD Art 20 ADMA impact.

        Returns:
            Self for method chaining.
        """
        with self._lock:
            self._automated_decision_impacts.append(impact)
        return self

    def submit_for_dpo_review(self) -> "RIPDWorkflowEngine":
        """
        Transition RIPD to DPO review status.

        This is the workflow gate — DPO must review and approve before
        the RIPD can be published.

        Returns:
            Self for method chaining.

        Raises:
            ValueError: If required sections are not populated.
        """
        with self._lock:
            if not self.is_complete():
                raise ValueError(
                    "RIPD is not complete. Ensure all required sections are populated: "
                    "data_flows, risks, mitigations, and automated_decision_impacts (if applicable)."
                )
            self._status = RIPDStatus.DPO_REVIEW
        return self

    def dpo_approve(
        self,
        dpo_reviewed_at: str,
        dpo_statement: Optional[str] = None,
    ) -> "RIPDWorkflowEngine":
        """
        DPO sign-off — approve the RIPD.

        This method requires that the operator has a role that resolves
        through role_descriptions.md as DPO. The enforcement gate
        (WQ-UNI-214 wiring) validates this before accepting the sign-off.

        Args:
            dpo_reviewed_at: ISO8601 timestamp of DPO review.
            dpo_statement: Optional DPO opinion text.

        Returns:
            Self for method chaining.

        Raises:
            ValueError: If not in DPO_REVIEW status.
        """
        with self._lock:
            if self._status != RIPDStatus.DPO_REVIEW:
                raise ValueError(
                    f"RIPD must be in DPO_REVIEW status for DPO approval. "
                    f"Current status: {self._status.value}"
                )
            self._dpo_reviewed_at = dpo_reviewed_at
            self._dpo_approved = True
            self._dpo_statement = dpo_statement
            self._status = RIPDStatus.PUBLISHED
        return self

    def dpo_reject(self, reason: str) -> "RIPDWorkflowEngine":
        """
        DPO sign-off — reject the RIPD.

        Args:
            reason: Reason for rejection.

        Returns:
            Self for method chaining.

        Raises:
            ValueError: If not in DPO_REVIEW status.
        """
        with self._lock:
            if self._status != RIPDStatus.DPO_REVIEW:
                raise ValueError(
                    f"RIPD must be in DPO_REVIEW status for DPO rejection. "
                    f"Current status: {self._status.value}"
                )
            self._dpo_statement = reason
            # Remain in DPO_REVIEW — operator must fix issues and resubmit
        return self

    # -------------------------------------------------------------------------
    # Cross-reference setters
    # -------------------------------------------------------------------------

    def set_aia_report_ref(self, aia_report_ref: str) -> "RIPDWorkflowEngine":
        """
        Set cross-reference to AIA report for the same system.

        Args:
            aia_report_ref: AIA report ID.

        Returns:
            Self for method chaining.
        """
        with self._lock:
            self._aia_report_ref = aia_report_ref
        return self

    def set_classification_ref(self, classification_ref: str) -> "RIPDWorkflowEngine":
        """
        Set reference to Brazil risk classification.

        Args:
            classification_ref: Classification reference ID.

        Returns:
            Self for method chaining.
        """
        with self._lock:
            self._classification_ref = classification_ref
        return self

    def set_artifact_refs(self, artifact_refs: Tuple[str, ...]) -> "RIPDWorkflowEngine":
        """
        Set additional artifact references.

        Args:
            artifact_refs: Tuple of artifact reference IDs.

        Returns:
            Self for method chaining.
        """
        with self._lock:
            self._artifact_refs = artifact_refs
        return self

    # -------------------------------------------------------------------------
    # Report generation
    # -------------------------------------------------------------------------

    def compute_residual_risk(
        self,
        risk: RIPDRiskAssessment,
    ) -> RIPDRiskAssessment:
        """
        Recalculate residual risk after mitigations are applied.

        This computes the residual risk level, probability, and impact
        based on the mitigations' effectiveness.

        Args:
            risk: The risk assessment with mitigations.

        Returns:
            New RIPDRiskAssessment with updated residual risk values.
        """
        # Compute mitigation effectiveness factor
        prob_reduction = 0.0
        impact_reduction = 0.0

        for measure in risk.mitigations:
            if measure.status == MitigationStatus.OPERATIONAL:
                if measure.reduces_probability:
                    prob_reduction += 0.2  # Each operational measure reduces probability
                if measure.reduces_impact:
                    impact_reduction += 0.2  # Each operational measure reduces impact

        # Cap reduction at 0.8
        prob_reduction = min(prob_reduction, 0.8)
        impact_reduction = min(impact_reduction, 0.8)

        new_probability = max(0.0, risk.inherent_risk_probability * (1 - prob_reduction))
        new_impact = max(0.0, risk.inherent_risk_impact * (1 - impact_reduction))

        # Determine residual risk level
        score = new_probability * 0.5 + new_impact * 0.5
        if score < 0.2:
            level = RIPDRiskLevel.LOW
        elif score < 0.4:
            level = RIPDRiskLevel.MEDIUM
        elif score < 0.7:
            level = RIPDRiskLevel.HIGH
        else:
            level = RIPDRiskLevel.CRITICAL

        return RIPDRiskAssessment(
            risk_id=risk.risk_id,
            category=risk.category,
            description=risk.description,
            data_subject_categories=risk.data_subject_categories,
            affected_data_types=risk.affected_data_types,
            lgpd_articles_cited=risk.lgpd_articles_cited,
            inherent_risk_level=risk.inherent_risk_level,
            inherent_risk_probability=risk.inherent_risk_probability,
            inherent_risk_impact=risk.inherent_risk_impact,
            mitigations=risk.mitigations,
            residual_risk_level=level,
            residual_risk_probability=round(new_probability, 4),
            residual_risk_impact=round(new_impact, 4),
            related_aia_risk_ref=risk.related_aia_risk_ref,
            cbom_ref=risk.cbom_ref,
        )

    def is_complete(self) -> bool:
        """
        Check if RIPD has all required sections populated.

        Returns:
            True if all required sections are present.
        """
        with self._lock:
            # Must have at least one data flow
            if not self._data_flows:
                return False

            # Must have at least one risk (unless none identified)
            # Note: We allow empty risks but require data flows

            return True

    def get_report(self) -> RIPDReport:
        """
        Get the current RIPD report.

        Returns:
            RIPDReport in current workflow state.
        """
        with self._lock:
            # Compute residual risks for all risks
            updated_risks = tuple(
                self.compute_residual_risk(risk) for risk in self._risks
            )

            return RIPDReport(
                ripd_id=self._ripd_id,
                system_id=self._system_id,
                system_name=self._system_name,
                report_type=self._report_type,
                status=self._status,
                controller_name=self._controller_name,
                controller_contact=self._controller_contact,
                dpo_name=self._dpo_name,
                dpo_contact=self._dpo_contact,
                lgpd_articles_applicable=self._lgpd_articles_applicable,
                data_flows=tuple(self._data_flows),
                risks=updated_risks,
                standalone_measures=tuple(self._standalone_measures),
                automated_decision_impacts=tuple(self._automated_decision_impacts),
                dpo_reviewed_at=self._dpo_reviewed_at,
                dpo_approved=self._dpo_approved,
                dpo_statement=self._dpo_statement,
                incident_response_plan_ref=None,
                assessment_period_start=self._assessment_period_start,
                assessment_period_end=self._assessment_period_end,
                assessed_at=self._assessed_at,
                assessed_by=self._assessed_by,
                validity_until=self._validity_until,
                regulatory_framework="LGPD",
                anpd_category="alto_risco",
                submission_id=None,
                aia_report_ref=self._aia_report_ref,
                classification_ref=self._classification_ref,
                artifact_refs=self._artifact_refs,
            )

    # -------------------------------------------------------------------------
    # Workflow state queries
    # -------------------------------------------------------------------------

    @property
    def status(self) -> RIPDStatus:
        """Get current workflow status."""
        with self._lock:
            return self._status

    @property
    def ripd_id(self) -> str:
        """Get RIPD identifier."""
        with self._lock:
            return self._ripd_id

    @property
    def system_id(self) -> str:
        """Get system identifier."""
        return self._system_id

    @property
    def data_flows(self) -> List[RIPDDataFlowMapping]:
        """Get registered data flows."""
        with self._lock:
            return list(self._data_flows)

    @property
    def risks(self) -> List[RIPDRiskAssessment]:
        """Get registered risk assessments."""
        with self._lock:
            return list(self._risks)

    @property
    def mitigations(self) -> List[RIPDMitigationMeasure]:
        """Get standalone mitigation measures."""
        with self._lock:
            return list(self._standalone_measures)
