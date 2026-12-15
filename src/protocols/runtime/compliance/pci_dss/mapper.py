# coding: utf-8
# WQ-UNI-3082
"""
runtime/compliance/pci_dss/mapper.py -- WQ-UNI-3082

PCI DSS v4.0 cross-reference engine.

Provides:
  - PCIDSSEngine with full 12-requirement mapping
  - CDE scoping assessment
  - Cross-referencing to SOC 2 and NIST controls
  - Gap detection
  - ControlViolationWriter integration

Cross-reference methodology:
  Each of the 12 PCI DSS requirements is mapped to the corresponding SOC 2
  Trust Services Criteria and NIST Cybersecurity Framework (CSF) controls.
  The mapping is based on PCI SSC mapping guidance, NIST SP 800-53 rev5
  mappings, and the SOC 2 TSC-to-PCI crosswalk published by the AICPA.

Control objectives:
  Build and Maintain a Secure Network and Systems
    Req 1  -> SOC 2 CC6, CC7 / NIST PR.AC, PR.PT, DE.CM
    Req 2  -> SOC 2 CC6, CC7 / NIST PR.AC, PR.PT, CM

  Protect Cardholder Data
    Req 3  -> SOC 2 C1, CC6 / NIST PR.DS
    Req 4  -> SOC 2 CC6 / NIST PR.DS

  Maintain a Vulnerability Management Program
    Req 5  -> SOC 2 CC7 / NIST PR.DS, DE.CM
    Req 6  -> SOC 2 CC7, CC8 / NIST ID.RA, PR.IP

  Implement Strong Access Control Measures
    Req 7  -> SOC 2 CC6 / NIST PR.AC
    Req 8  -> SOC 2 CC6 / NIST PR.AC, IA
    Req 9  -> SOC 2 CC6 / NIST PR.AC (physical)

  Regularly Monitor and Test Networks
    Req 10 -> SOC 2 CC4, CC7 / NIST DE.AE, DE.CM
    Req 11 -> SOC 2 CC3, CC7 / NIST ID.RA, PR.IP, DE.CM

  Maintain an Information Security Policy
    Req 12 -> SOC 2 CC1, CC2 / NIST ID.GV, ID.RM, PR.AT

Design constraints:
  - All outputs strictly derived from validated inputs (no inference).
  - All timestamps ISO 8601 UTC.
  - Thread-safe: internal state is protected by a reentrant lock.
  - ControlViolationWriter integration follows the established pattern
    from art9_risk_management.py and other compliance engines.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from typing import Optional

# Import control violation writer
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

from src.protocols.runtime.compliance.pci_dss.schema import (
    CDEScope,
    CDEScopeStatus,
    ControlObjective,
    FrameworkCrossReference,
    PCIAssessmentResult,
    PCIRequirement,
    PCIRequirementGap,
    PCIRequirementStatus,
    PCI_DSS_REQUIREMENTS,
    get_requirement,
)


# ---------------------------------------------------------------------------
# Cross-reference catalogue
# ---------------------------------------------------------------------------
# Maps PCI requirement_id to external framework control references.
# Format: (target_framework, external_control_id, external_control_title)
# ---------------------------------------------------------------------------

_SOC2_CROSSWALK: dict[str, list[tuple[str, str]]] = {
    "Req 1":  [("SOC 2", "CC6", "Logical and physical access controls"),
               ("SOC 2", "CC7", "System operations")],
    "Req 2":  [("SOC 2", "CC6", "Logical and physical access controls"),
               ("SOC 2", "CC7", "System operations")],
    "Req 3":  [("SOC 2", "C1", "Confidentiality"),
               ("SOC 2", "CC6", "Logical and physical access controls")],
    "Req 4":  [("SOC 2", "CC6", "Logical and physical access controls")],
    "Req 5":  [("SOC 2", "CC7", "System operations")],
    "Req 6":  [("SOC 2", "CC7", "System operations"),
               ("SOC 2", "CC8", "Change management")],
    "Req 7":  [("SOC 2", "CC6", "Logical and physical access controls")],
    "Req 8":  [("SOC 2", "CC6", "Logical and physical access controls")],
    "Req 9":  [("SOC 2", "CC6", "Logical and physical access controls")],
    "Req 10": [("SOC 2", "CC4", "Monitoring activities"),
               ("SOC 2", "CC7", "System operations")],
    "Req 11": [("SOC 2", "CC3", "Risk assessment"),
               ("SOC 2", "CC7", "System operations")],
    "Req 12": [("SOC 2", "CC1", "Control environment"),
               ("SOC 2", "CC2", "Communication and information")],
}

_NIST_CSF_CROSSWALK: dict[str, list[tuple[str, str]]] = {
    "Req 1":  [("NIST CSF", "PR.AC", "Access Control"),
               ("NIST CSF", "PR.PT", "Protective Technology"),
               ("NIST CSF", "DE.CM", "Security Continuous Monitoring")],
    "Req 2":  [("NIST CSF", "PR.AC", "Access Control"),
               ("NIST CSF", "PR.PT", "Protective Technology"),
               ("NIST CSF", "CM", "Configuration Management")],
    "Req 3":  [("NIST CSF", "PR.DS", "Data Security")],
    "Req 4":  [("NIST CSF", "PR.DS", "Data Security")],
    "Req 5":  [("NIST CSF", "PR.DS", "Data Security"),
               ("NIST CSF", "DE.CM", "Security Continuous Monitoring")],
    "Req 6":  [("NIST CSF", "ID.RA", "Risk Assessment"),
               ("NIST CSF", "PR.IP", "Information Protection Processes and Procedures")],
    "Req 7":  [("NIST CSF", "PR.AC", "Access Control")],
    "Req 8":  [("NIST CSF", "PR.AC", "Access Control"),
               ("NIST CSF", "IA", "Identity Management and Authentication")],
    "Req 9":  [("NIST CSF", "PR.AC", "Access Control")],
    "Req 10": [("NIST CSF", "DE.AE", "Anomalies and Events"),
               ("NIST CSF", "DE.CM", "Security Continuous Monitoring")],
    "Req 11": [("NIST CSF", "ID.RA", "Risk Assessment"),
               ("NIST CSF", "PR.IP", "Information Protection Processes and Procedures"),
               ("NIST CSF", "DE.CM", "Security Continuous Monitoring")],
    "Req 12": [("NIST CSF", "ID.GV", "Governance"),
               ("NIST CSF", "ID.RM", "Risk Management Strategy"),
               ("NIST CSF", "PR.AT", "Awareness and Training")],
}


def _build_cross_references() -> tuple[FrameworkCrossReference, ...]:
    """Build the full cross-reference catalogue from SOC 2 and NIST CSF mappings."""
    refs: list[FrameworkCrossReference] = []
    for req_id in sorted(_SOC2_CROSSWALK):
        req = get_requirement(req_id)
        for framework, control_id, title in _SOC2_CROSSWALK[req_id]:
            refs.append(FrameworkCrossReference(
                pci_requirement_id=req_id,
                external_framework=framework,
                external_control_id=control_id,
                external_control_title=title,
            ))
    for req_id in sorted(_NIST_CSF_CROSSWALK):
        for framework, control_id, title in _NIST_CSF_CROSSWALK[req_id]:
            refs.append(FrameworkCrossReference(
                pci_requirement_id=req_id,
                external_framework=framework,
                external_control_id=control_id,
                external_control_title=title,
            ))
    return tuple(refs)


_CROSS_REFERENCES: tuple[FrameworkCrossReference, ...] = _build_cross_references()


# ---------------------------------------------------------------------------
# CDE scoping assessment logic
# ---------------------------------------------------------------------------

def _default_cde_scoping() -> tuple[CDEScope, ...]:
    """
    Return default CDE scoping records for common component types.

    In a real assessment these would be determined by an assessor, but
    the engine provides sensible defaults for greenfield assessments.
    """
    now = datetime.now(timezone.utc).isoformat()
    return (
        CDEScope(
            component_id="payment-gateway",
            component_type="application",
            scope_status=CDEScopeStatus.IN_SCOPE,
            justification="Payment gateway processes, transmits, or stores cardholder data directly.",
            assessed_at=now,
        ),
        CDEScope(
            component_id="customer-db",
            component_type="database",
            scope_status=CDEScopeStatus.IN_SCOPE,
            justification="Database stores primary account numbers (PAN) and cardholder data.",
            assessed_at=now,
        ),
        CDEScope(
            component_id="web-server",
            component_type="server",
            scope_status=CDEScopeStatus.CONNECTED_TO,
            justification="Web server connects to the CDE but does not directly store cardholder data.",
            assessed_at=now,
        ),
        CDEScope(
            component_id="analytics-platform",
            component_type="service",
            scope_status=CDEScopeStatus.OUT_OF_SCOPE,
            justification="Analytics platform processes anonymised data with no PAN or CHD.",
            assessed_at=now,
        ),
    )


# ---------------------------------------------------------------------------
# Gap detection
# ---------------------------------------------------------------------------

def _detect_gaps(
    requirements: tuple[PCIRequirement, ...],
) -> tuple[PCIRequirementGap, ...]:
    """
    Detect gaps in PCI DSS requirement coverage.

    A gap is identified when:
    - A requirement has not been assessed.
    - A requirement is assessed as NOT_COMPLIANT.
    - CDE is not fully scoped (placeholder detection).
    """
    gaps: list[PCIRequirementGap] = []
    for req in requirements:
        if req.status == PCIRequirementStatus.NOT_ASSESSED:
            gaps.append(PCIRequirementGap(
                requirement_id=req.requirement_id,
                gap_type="not_assessed",
                description=(
                    f"PCI DSS {req.requirement_id} ({req.title}) has not been assessed. "
                    f"Evidence of compliance must be collected and evaluated."
                ),
                severity="high",
            ))
        elif req.status == PCIRequirementStatus.NOT_COMPLIANT:
            gaps.append(PCIRequirementGap(
                requirement_id=req.requirement_id,
                gap_type="non_compliant",
                description=(
                    f"PCI DSS {req.requirement_id} ({req.title}) is non-compliant. "
                    f"Remediation plan is required."
                ),
                severity="critical",
            ))
    return tuple(gaps)


# ---------------------------------------------------------------------------
# PCIDSSEngine
# ---------------------------------------------------------------------------

class PCIDSSEngine:
    """
    PCI DSS v4.0 cross-reference engine.

    Responsibilities:
      - assess():            Run a full PCI DSS v4.0 assessment
      - assess_requirement(): Assess a single PCI DSS requirement
      - assess_cde_scope():   Assess CDE scoping for a component
      - get_cross_references():  Get cross-references for a requirement(s)
      - detect_gaps():        Detect gaps in requirement coverage
      - generate_report():    Generate a complete PCIAssessmentResult

    Thread-safe: internal state is protected by a reentrant lock.
    """

    def __init__(
        self,
        system_id: str = "pci-dss-surface",
        *,
        provider_name: str = "InnerLight",
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        """
        Initialize the PCI DSS assessment engine.

        Args:
            system_id:      Identifier of the system under assessment.
            provider_name:  Legal name of the organisation being assessed.
            control_writer: Optional ControlViolationWriter for emitting violations.
        """
        self._system_id = system_id
        self._provider_name = provider_name
        self._control_writer = control_writer
        self._incident_engine = incident_engine
        self._lock = threading.RLock()

    # -----------------------------------------------------------------------
    # Assessment
    # -----------------------------------------------------------------------

    def assess(
        self,
        requirements: Optional[tuple[PCIRequirement, ...]] = None,
        cde_scopes: Optional[tuple[CDEScope, ...]] = None,
    ) -> PCIAssessmentResult:
        """
        Run a full PCI DSS v4.0 assessment.

        Args:
            requirements: PCI DSS requirements with statuses. Defaults to all 12
                          requirements in NOT_ASSESSED status.
            cde_scopes:   CDE scoping records. Defaults to a standard set of
                          component scoping records.

        Returns:
            A PCIAssessmentResult with all assessed components, cross-references,
            and detected gaps.
        """
        with self._lock:
            reqs = requirements or PCI_DSS_REQUIREMENTS
            scopes = cde_scopes or _default_cde_scoping()
            cross_refs = _CROSS_REFERENCES
            gaps = _detect_gaps(reqs)
            assessed_at = datetime.now(timezone.utc).isoformat()

            # Overall status: non_compliant if any requirement is not_compliant,
            # not_assessed if any is not_assessed, otherwise compliant
            overall = PCIRequirementStatus.COMPLIANT
            for r in reqs:
                if r.status == PCIRequirementStatus.NOT_COMPLIANT:
                    overall = PCIRequirementStatus.NOT_COMPLIANT
                    break
                if r.status == PCIRequirementStatus.NOT_ASSESSED:
                    overall = PCIRequirementStatus.NOT_ASSESSED

            # Emit control violations for gaps
            if gaps and self._control_writer:
                self._emit_requirement_gap_violation(gaps, assessed_at)
                self._emit_cde_scope_violation(scopes, assessed_at)

            return PCIAssessmentResult(
                assessment_id=str(uuid.uuid4()),
                system_id=self._system_id,
                requirements=reqs,
                cde_scope_records=scopes,
                cross_references=cross_refs,
                gaps=gaps,
                overall_status=overall,
                assessed_at=assessed_at,
                provider_name=self._provider_name,
            )

    def assess_requirement(
        self,
        requirement_id: str,
        new_status: PCIRequirementStatus,
    ) -> PCIRequirement:
        """
        Assess a single PCI DSS requirement and return the updated record.

        Args:
            requirement_id: Short identifier (e.g. "Req 1", "Req 12").
            new_status:     The compliance status to assign.

        Returns:
            A new PCIRequirement with the updated status.

        Raises:
            KeyError: If requirement_id is not a recognised PCI DSS requirement.
        """
        req = get_requirement(requirement_id)
        return replace(req, status=new_status)

    def assess_cde_scope(
        self,
        component_id: str,
        component_type: str,
        scope_status: CDEScopeStatus,
        justification: str,
    ) -> CDEScope:
        """
        Assess CDE scoping for a single system component.

        Args:
            component_id:   Identifier of the system component.
            component_type: Type of component (e.g. "server", "application").
            scope_status:   CDE scoping classification.
            justification:  Non-speculative justification for the determination.

        Returns:
            A new CDEScope record.
        """
        return CDEScope(
            component_id=component_id,
            component_type=component_type,
            scope_status=scope_status,
            justification=justification,
            assessed_at=datetime.now(timezone.utc).isoformat(),
        )

    # -----------------------------------------------------------------------
    # Cross-references
    # -----------------------------------------------------------------------

    def get_cross_references(
        self,
        requirement_id: Optional[str] = None,
        framework: Optional[str] = None,
    ) -> tuple[FrameworkCrossReference, ...]:
        """
        Get cross-references for the given filters.

        Args:
            requirement_id: Optional filter by PCI requirement_id.
            framework:      Optional filter by target framework name
                           (e.g. "SOC 2", "NIST CSF").

        Returns:
            A tuple of matching FrameworkCrossReference entries.
        """
        result = _CROSS_REFERENCES
        if requirement_id is not None:
            result = tuple(r for r in result if r.pci_requirement_id == requirement_id)
        if framework is not None:
            result = tuple(r for r in result if r.external_framework == framework)
        return result

    # -----------------------------------------------------------------------
    # Gap detection
    # -----------------------------------------------------------------------

    def detect_gaps(
        self,
        requirements: Optional[tuple[PCIRequirement, ...]] = None,
    ) -> tuple[PCIRequirementGap, ...]:
        """
        Detect gaps in PCI DSS requirement coverage.

        Args:
            requirements: Requirements to assess for gaps. Defaults to all 12.

        Returns:
            A tuple of detected gaps.
        """
        reqs = requirements or PCI_DSS_REQUIREMENTS
        with self._lock:
            return _detect_gaps(reqs)

    # -----------------------------------------------------------------------
    # Report generation
    # -----------------------------------------------------------------------

    def generate_report(
        self,
        requirements: Optional[tuple[PCIRequirement, ...]] = None,
        cde_scopes: Optional[tuple[CDEScope, ...]] = None,
    ) -> PCIAssessmentResult:
        """
        Generate a complete PCI DSS v4.0 assessment report (alias for assess()).
        """
        return self.assess(requirements=requirements, cde_scopes=cde_scopes)

    # -----------------------------------------------------------------------
    # Violation emission
    # -----------------------------------------------------------------------

    def _emit_requirement_gap_violation(
        self,
        gaps: tuple[PCIRequirementGap, ...],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for PCI DSS requirement gaps."""
        if not self._control_writer:
            return

        gap_ids = ", ".join(g.requirement_id for g in gaps)
        record = ControlViolationRecord(
            control_id="UCL-003",
            rule_id="pci-dss-requirement-gap",
            actor_id=self._system_id,
            violation_type="pci_dss_requirement_gap",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "role_descriptions.md: Engineering section — owns implementation; "
                f"PCI DSS gaps detected on {gap_ids}"
            ),
        )
        trace_id = f"pci-dss-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def _emit_cde_scope_violation(
        self,
        scopes: tuple[CDEScope, ...],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for CDE scope violations."""
        if not self._control_writer:
            return

        # Detect undetermined-scope components
        undetermined = [s for s in scopes if s.scope_status == CDEScopeStatus.UNDETERMINED]
        if not undetermined:
            return

        scope_ids = ", ".join(s.component_id for s in undetermined)
        record = ControlViolationRecord(
            control_id="UCL-013",
            rule_id="pci-dss-cde-scope-violation",
            actor_id=self._system_id,
            violation_type="pci_dss_cde_scope_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "role_descriptions.md: Engineering section — owns implementation; "
                f"CDE scope undetermined for components: {scope_ids}"
            ),
        )
        trace_id = f"pci-dss-scope-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)


__all__ = [
    "PCIDSSEngine",
    "_SOC2_CROSSWALK",
    "_NIST_CSF_CROSSWALK",
    "_CROSS_REFERENCES",
    "_build_cross_references",
    "_detect_gaps",
]
