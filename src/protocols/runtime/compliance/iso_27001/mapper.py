"""
WQ-UNI-3081 — ISO/IEC 27001:2022 Cross-Reference Mapper.

Provides ISO27001Mapper with a representative subset of Annex A controls
across all 4 domains, cross-references to SOC 2 and NIST CSF, gap detection,
and ControlViolationWriter integration.

Full mapping approach:
    ISO/IEC 27001:2022 Annex A contains 93 controls distributed as:
    - Organizational (Clauses A.5.1-A.5.37):  37 controls
    - People        (Clauses A.6.1-A.6.8):      8 controls
    - Physical      (Clauses A.7.1-A.7.14):    14 controls
    - Technological (Clauses A.8.1-A.8.34):    34 controls

    This module defines representative controls per domain (4-8 each).
    To expand to the full 93-control catalogue, add entries to
    ISO27001_CONTROLS_CATALOGUE following the same structure.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
from src.protocols.runtime.compliance.iso_27001.schema import (
    CrossReference,
    ISMSAssessmentResult,
    ISMSControl,
    ISMSControlStatus,
    ISMSDomain,
    ISO27001Framework,
)

# Attempt to import ControlViolationWriter for integration.
# Graceful degradation if the dependency path is unavailable (e.g. in tests).
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationRecord,
        ControlViolationWriter,
        canonical_incident_emit,
    )
    _WRITER_AVAILABLE = True
except ImportError:
    _WRITER_AVAILABLE = False


# ---------------------------------------------------------------------------
# Representative Annex A control catalogue
# ---------------------------------------------------------------------------
#
# The full ISO 27001:2022 Annex A has 93 controls across 4 domains.
# Below is a representative subset (per the task spec) covering key controls
# in each domain. Each entry documents the control_id, objective, and
# cross-references to SOC 2 and NIST CSF.
#
# To expand: add (control_id, ISMSControl) entries to _CORE_CATALOGUE and
# matching cross-reference tuples to _CROSS_REFERENCES.
# ---------------------------------------------------------------------------

_ISO27001_CONTROLS: Dict[str, ISMSControl] = {
    # =========================================================================
    # ORGANIZATIONAL DOMAIN (Clauses A.5.1-A.5.37) — 37 controls total
    # =========================================================================
    "informationSecurityPolicy": ISMSControl(
        domain=ISMSDomain.ORGANIZATIONAL,
        control_id="informationSecurityPolicy",
        clause_ref="A.5.1",
        category="5.1",
        objective="Information security policy and topic-specific policies defined, approved, published, communicated, and reviewed.",
        description="Policies for information security shall be defined, approved by management, published, communicated to relevant parties, and reviewed at planned intervals.",
    ),
    "informationSecurityRoles": ISMSControl(
        domain=ISMSDomain.ORGANIZATIONAL,
        control_id="informationSecurityRoles",
        clause_ref="A.5.2",
        category="5.2",
        objective="Information security roles and responsibilities assigned and coordinated.",
        description="Information security roles and responsibilities shall be assigned and coordinated with internal and external parties.",
    ),
    "informationSecurityRiskAssessment": ISMSControl(
        domain=ISMSDomain.ORGANIZATIONAL,
        control_id="informationSecurityRiskAssessment",
        clause_ref="A.5.7",
        category="5.7",
        objective="Threat intelligence gathered and analysed to inform risk management.",
        description="Information relating to information security threats shall be collected and analysed to produce threat intelligence.",
    ),
    "informationSecurityRiskTreatment": ISMSControl(
        domain=ISMSDomain.ORGANIZATIONAL,
        control_id="informationSecurityRiskTreatment",
        clause_ref="A.5.8",
        category="5.8",
        objective="Risk treatment plans defined and implemented.",
        description="Risk treatment plans shall be defined and implemented to address the risks identified in the risk assessment.",
    ),
    "supplierSecurity": ISMSControl(
        domain=ISMSDomain.ORGANIZATIONAL,
        control_id="supplierSecurity",
        clause_ref="A.5.19",
        category="5.19",
        objective="Information security requirements agreed with suppliers.",
        description="Information security requirements for mitigating risks associated with suppliers' access to the organisation's assets shall be agreed and documented.",
    ),
    "incidentManagementProcess": ISMSControl(
        domain=ISMSDomain.ORGANIZATIONAL,
        control_id="incidentManagementProcess",
        clause_ref="A.5.24",
        category="5.24",
        objective="Incident management process established and maintained.",
        description="The organisation shall define and communicate its incident management process.",
    ),
    "businessContinuity": ISMSControl(
        domain=ISMSDomain.ORGANIZATIONAL,
        control_id="businessContinuity",
        clause_ref="A.5.29",
        category="5.29",
        objective="Business continuity during adverse conditions.",
        description="The organisation shall determine its business continuity requirements and plan for information security continuity during adverse conditions.",
    ),
    "regulatoryCompliance": ISMSControl(
        domain=ISMSDomain.ORGANIZATIONAL,
        control_id="regulatoryCompliance",
        clause_ref="A.5.31",
        category="5.31",
        objective="Legal, statutory, regulatory and contractual requirements identified and documented.",
        description="Legal, statutory, regulatory and contractual requirements relevant to information security shall be identified, documented and kept up to date.",
    ),

    # =========================================================================
    # PEOPLE DOMAIN (Clauses A.6.1-A.6.8) — 8 controls total
    # =========================================================================
    "screening": ISMSControl(
        domain=ISMSDomain.PEOPLE,
        control_id="screening",
        clause_ref="A.6.1",
        category="6.1",
        objective="Background checks conducted prior to employment.",
        description="Background verification checks on all candidates for employment shall be carried out in accordance with relevant laws, regulations and ethics.",
    ),
    "termsAndConditions": ISMSControl(
        domain=ISMSDomain.PEOPLE,
        control_id="termsAndConditions",
        clause_ref="A.6.2",
        category="6.2",
        objective="Terms and conditions of employment define information security responsibilities.",
        description="The employment agreement shall state the employee's and the organisation's responsibilities for information security.",
    ),
    "informationSecurityAwareness": ISMSControl(
        domain=ISMSDomain.PEOPLE,
        control_id="informationSecurityAwareness",
        clause_ref="A.6.3",
        category="6.3",
        objective="Personnel informed and aware of information security responsibilities.",
        description="Personnel of the organisation and relevant external parties shall receive appropriate information security awareness education and training.",
    ),
    "disciplinaryProcess": ISMSControl(
        domain=ISMSDomain.PEOPLE,
        control_id="disciplinaryProcess",
        clause_ref="A.6.4",
        category="6.4",
        objective="Disciplinary process for security breaches defined and communicated.",
        description="A disciplinary process shall be defined and communicated to personnel who have committed an information security breach.",
    ),
    "postEmploymentResponsibility": ISMSControl(
        domain=ISMSDomain.PEOPLE,
        control_id="postEmploymentResponsibility",
        clause_ref="A.6.5",
        category="6.5",
        objective="Information security responsibilities continue post-employment.",
        description="Information security responsibilities and duties that remain valid after termination or change of employment shall be defined, communicated and enforced.",
    ),
    "confidentialityAgreements": ISMSControl(
        domain=ISMSDomain.PEOPLE,
        control_id="confidentialityAgreements",
        clause_ref="A.6.6",
        category="6.6",
        objective="Confidentiality agreements in place.",
        description="Confidentiality or non-disclosure agreements reflecting the organisation's needs for the protection of information shall be identified, documented, and reviewed.",
    ),
    "remoteWorking": ISMSControl(
        domain=ISMSDomain.PEOPLE,
        control_id="remoteWorking",
        clause_ref="A.6.7",
        category="6.7",
        objective="Security measures in place for remote working.",
        description="Security measures shall be implemented when personnel are working remotely.",
    ),
    "informationSecurityEventReporting": ISMSControl(
        domain=ISMSDomain.PEOPLE,
        control_id="informationSecurityEventReporting",
        clause_ref="A.6.8",
        category="6.8",
        objective="Information security events reported promptly.",
        description="The organisation shall provide a mechanism for personnel to report observed or suspected information security events promptly.",
    ),

    # =========================================================================
    # PHYSICAL DOMAIN (Clauses A.7.1-A.7.14) — 14 controls total
    # =========================================================================
    "physicalSecurityPerimeter": ISMSControl(
        domain=ISMSDomain.PHYSICAL,
        control_id="physicalSecurityPerimeter",
        clause_ref="A.7.1",
        category="7.1",
        objective="Physical security perimeters defined and used.",
        description="Security perimeters shall be defined and used to protect areas that contain information and other associated assets.",
    ),
    "physicalEntryControls": ISMSControl(
        domain=ISMSDomain.PHYSICAL,
        control_id="physicalEntryControls",
        clause_ref="A.7.2",
        category="7.2",
        objective="Secure areas protected by appropriate entry controls.",
        description="Secure areas shall be protected by appropriate entry controls to ensure only authorised personnel are allowed access.",
    ),
    "physicalSecurityEquipment": ISMSControl(
        domain=ISMSDomain.PHYSICAL,
        control_id="physicalSecurityEquipment",
        clause_ref="A.7.9",
        category="7.9",
        objective="Equipment protected from physical and environmental threats.",
        description="Equipment shall be sited and protected to reduce risks from environmental threats, hazards, and unauthorised access.",
    ),
    "clearDeskClearScreen": ISMSControl(
        domain=ISMSDomain.PHYSICAL,
        control_id="clearDeskClearScreen",
        clause_ref="A.7.7",
        category="7.7",
        objective="Clear desk and clear screen policy defined and enforced.",
        description="A clear desk policy for papers and removable storage media and a clear screen policy for information processing facilities shall be defined and enforced.",
    ),
    "mediaDisposal": ISMSControl(
        domain=ISMSDomain.PHYSICAL,
        control_id="mediaDisposal",
        clause_ref="A.7.10",
        category="7.10",
        objective="Media securely disposed of when no longer required.",
        description="Media shall be disposed of securely when no longer required, using formal procedures.",
    ),

    # =========================================================================
    # TECHNOLOGICAL DOMAIN (Clauses A.8.1-A.8.34) — 34 controls total
    # =========================================================================
    "endpointProtection": ISMSControl(
        domain=ISMSDomain.TECHNOLOGICAL,
        control_id="endpointProtection",
        clause_ref="A.8.1",
        category="8.1",
        objective="Endpoint devices protected against threats.",
        description="Information on endpoint devices shall be protected.",
    ),
    "privilegedAccessRights": ISMSControl(
        domain=ISMSDomain.TECHNOLOGICAL,
        control_id="privilegedAccessRights",
        clause_ref="A.8.2",
        category="8.2",
        objective="Privileged access rights assigned and managed.",
        description="The allocation and use of privileged access rights shall be restricted and managed.",
    ),
    "informationAccessRestriction": ISMSControl(
        domain=ISMSDomain.TECHNOLOGICAL,
        control_id="informationAccessRestriction",
        clause_ref="A.8.3",
        category="8.3",
        objective="Access to information and assets restricted.",
        description="Access to information and other associated assets shall be restricted in accordance with the established policy on access control.",
    ),
    "multifactorAuthentication": ISMSControl(
        domain=ISMSDomain.TECHNOLOGICAL,
        control_id="multifactorAuthentication",
        clause_ref="A.8.5",
        category="8.5",
        objective="Secure authentication methods implemented.",
        description="Authentication methods shall be implemented to support access restrictions based on the information classification and risk assessment.",
    ),
    "eventLogging": ISMSControl(
        domain=ISMSDomain.TECHNOLOGICAL,
        control_id="eventLogging",
        clause_ref="A.8.15",
        category="8.15",
        objective="Event logs recorded and retained.",
        description="Event logs recording user activities, exceptions, faults and information security events shall be produced, kept and regularly reviewed.",
    ),
    "networkSecurityControls": ISMSControl(
        domain=ISMSDomain.TECHNOLOGICAL,
        control_id="networkSecurityControls",
        clause_ref="A.8.20",
        category="8.20",
        objective="Network secured and monitored.",
        description="Networks shall be managed and controlled to protect information in systems and applications.",
    ),
    "vulnerabilityManagement": ISMSControl(
        domain=ISMSDomain.TECHNOLOGICAL,
        control_id="vulnerabilityManagement",
        clause_ref="A.8.8",
        category="8.8",
        objective="Technical vulnerabilities managed.",
        description="Information about technical vulnerabilities of information systems being used shall be obtained and evaluated, and appropriate measures taken.",
    ),
    "cryptographicControls": ISMSControl(
        domain=ISMSDomain.TECHNOLOGICAL,
        control_id="cryptographicControls",
        clause_ref="A.8.24",
        category="8.24",
        objective="Cryptographic controls used to protect information.",
        description="Rules for the effective use of cryptography to protect information shall be defined and implemented.",
    ),
    "backupManagement": ISMSControl(
        domain=ISMSDomain.TECHNOLOGICAL,
        control_id="backupManagement",
        clause_ref="A.8.13",
        category="8.13",
        objective="Backups maintained and tested.",
        description="Backup copies of information, software and system images shall be maintained and regularly tested in accordance with the agreed backup policy.",
    ),
}


# ---------------------------------------------------------------------------
# Cross-Reference catalogue: ISO 27001 -> SOC 2 / NIST CSF
# ---------------------------------------------------------------------------
#
# Each key is an ISO 27001 control_id from _ISO27001_CONTROLS.
# Each value is a list of (target_framework, target_ref, mapping_notes).
# ---------------------------------------------------------------------------

_CROSS_REFERENCES: Dict[str, List[CrossReference]] = {
    "informationSecurityPolicy": [
        CrossReference("SOC_2", "CC1.1", "SOC 2 CC1.1 requires documented security policies."),
        CrossReference("NIST_CSF", "ID.GV-1", "NIST CSF ID.GV-1: organizational cybersecurity policy."),
    ],
    "informationSecurityRoles": [
        CrossReference("SOC_2", "CC1.2", "SOC 2 CC1.2: board/management oversight of security."),
        CrossReference("NIST_CSF", "ID.GV-2", "NIST CSF ID.GV-2: roles and responsibilities."),
    ],
    "informationSecurityRiskAssessment": [
        CrossReference("SOC_2", "CC3.1", "SOC 2 CC3.1: risk assessment criteria."),
        CrossReference("NIST_CSF", "ID.RA-1", "NIST CSF ID.RA-1: risk assessment processes."),
    ],
    "informationSecurityRiskTreatment": [
        CrossReference("SOC_2", "CC3.2", "SOC 2 CC3.2: risk mitigation activities."),
        CrossReference("NIST_CSF", "ID.RA-6", "NIST CSF ID.RA-6: risk response strategies."),
    ],
    "supplierSecurity": [
        CrossReference("SOC_2", "CC5.1", "SOC 2 CC5.1: third-party vendor oversight."),
        CrossReference("NIST_CSF", "ID.SC-3", "NIST CSF ID.SC-3: supply chain risk management."),
    ],
    "incidentManagementProcess": [
        CrossReference("SOC_2", "CC7.3", "SOC 2 CC7.3: incident response process."),
        CrossReference("NIST_CSF", "RS.RP-1", "NIST CSF RS.RP-1: incident response plan."),
    ],
    "businessContinuity": [
        CrossReference("SOC_2", "A1.1", "SOC 2 A1.1: availability and continuity."),
        CrossReference("NIST_CSF", "RC.RP-1", "NIST CSF RC.RP-1: recovery planning."),
    ],
    "regulatoryCompliance": [
        CrossReference("SOC_2", "CC1.3", "SOC 2 CC1.3: compliance with laws and regulations."),
        CrossReference("NIST_CSF", "ID.GV-3", "NIST CSF ID.GV-3: legal and regulatory requirements."),
    ],
    "informationSecurityAwareness": [
        CrossReference("SOC_2", "CC1.4", "SOC 2 CC1.4: personnel training."),
        CrossReference("NIST_CSF", "PR.AT-1", "NIST CSF PR.AT-1: awareness and training."),
    ],
    "remoteWorking": [
        CrossReference("SOC_2", "CC6.6", "SOC 2 CC6.6: remote access security."),
        CrossReference("NIST_CSF", "PR.AC-3", "NIST CSF PR.AC-3: remote access management."),
    ],
    "physicalEntryControls": [
        CrossReference("SOC_2", "CC6.4", "SOC 2 CC6.4: physical access controls."),
        CrossReference("NIST_CSF", "PR.AC-2", "NIST CSF PR.AC-2: physical access to assets."),
    ],
    "mediaDisposal": [
        CrossReference("SOC_2", "CC6.5", "SOC 2 CC6.5: media disposal."),
        CrossReference("NIST_CSF", "PR.DS-3", "NIST CSF PR.DS-3: media disposal controls."),
    ],
    "privilegedAccessRights": [
        CrossReference("SOC_2", "CC6.3", "SOC 2 CC6.3: privileged access management."),
        CrossReference("NIST_CSF", "PR.AC-4", "NIST CSF PR.AC-4: access permissions."),
    ],
    "eventLogging": [
        CrossReference("SOC_2", "CC7.2", "SOC 2 CC7.2: event log monitoring."),
        CrossReference("NIST_CSF", "PR.PT-1", "NIST CSF PR.PT-1: audit/log records."),
    ],
    "vulnerabilityManagement": [
        CrossReference("SOC_2", "CC7.1", "SOC 2 CC7.1: vulnerability management."),
        CrossReference("NIST_CSF", "ID.RA-1", "NIST CSF ID.RA-1: vulnerability assessment."),
    ],
    "cryptographicControls": [
        CrossReference("SOC_2", "CC6.1", "SOC 2 CC6.1: cryptographic controls."),
        CrossReference("NIST_CSF", "PR.DS-1", "NIST CSF PR.DS-1: data-at-rest protection."),
    ],
    "backupManagement": [
        CrossReference("SOC_2", "A1.2", "SOC 2 A1.2: backup and recovery."),
        CrossReference("NIST_CSF", "PR.IP-4", "NIST CSF PR.IP-4: backups and recovery."),
    ],
    "networkSecurityControls": [
        CrossReference("SOC_2", "CC6.1", "SOC 2 CC6.1: network security controls."),
        CrossReference("NIST_CSF", "PR.AC-5", "NIST CSF PR.AC-5: network integrity."),
    ],
    "informationAccessRestriction": [
        CrossReference("SOC_2", "CC6.1", "SOC 2 CC6.1: logical access controls."),
        CrossReference("NIST_CSF", "PR.AC-1", "NIST CSF PR.AC-1: identity and access."),
    ],
    "multifactorAuthentication": [
        CrossReference("SOC_2", "CC6.1", "SOC 2 CC6.1: MFA for privileged access."),
        CrossReference("NIST_CSF", "PR.AC-7", "NIST CSF PR.AC-7: multi-factor authentication."),
    ],
    "informationSecurityEventReporting": [
        CrossReference("SOC_2", "CC7.3", "SOC 2 CC7.3: reporting security events."),
        CrossReference("NIST_CSF", "DE.AE-1", "NIST CSF DE.AE-1: event detection."),
    ],
    "postEmploymentResponsibility": [
        CrossReference("SOC_2", "CC1.5", "SOC 2 CC1.5: termination procedures."),
        CrossReference("NIST_CSF", "PR.AC-1", "NIST CSF PR.AC-1: identity management."),
    ],
    "confidentialityAgreements": [
        CrossReference("SOC_2", "CC1.1", "SOC 2 CC1.1: confidentiality policies."),
        CrossReference("NIST_CSF", "PR.IP-1", "NIST CSF PR.IP-1: data handling."),
    ],
    "clearDeskClearScreen": [
        CrossReference("SOC_2", "CC6.4", "SOC 2 CC6.4: physical protection."),
        CrossReference("NIST_CSF", "PR.AC-2", "NIST CSF PR.AC-2: physical access."),
    ],
    "physicalSecurityPerimeter": [
        CrossReference("SOC_2", "CC6.4", "SOC 2 CC6.4: physical security perimeters."),
        CrossReference("NIST_CSF", "PR.AC-2", "NIST CSF PR.AC-2: physical security."),
    ],
    "physicalSecurityEquipment": [
        CrossReference("SOC_2", "CC6.4", "SOC 2 CC6.4: equipment protection."),
        CrossReference("NIST_CSF", "PR.IP-6", "NIST CSF PR.IP-6: equipment protection."),
    ],
    "endpointProtection": [
        CrossReference("SOC_2", "CC6.2", "SOC 2 CC6.2: endpoint security controls."),
        CrossReference("NIST_CSF", "PR.PT-3", "NIST CSF PR.PT-3: endpoint protection."),
    ],
    "screening": [
        CrossReference("SOC_2", "CC1.4", "SOC 2 CC1.4: background checks."),
        CrossReference("NIST_CSF", "PR.AT-1", "NIST CSF PR.AT-1: personnel screening."),
    ],
    "termsAndConditions": [
        CrossReference("SOC_2", "CC1.1", "SOC 2 CC1.1: personnel policies."),
        CrossReference("NIST_CSF", "PR.IP-1", "NIST CSF PR.IP-1: security responsibilities."),
    ],
    "disciplinaryProcess": [
        CrossReference("SOC_2", "CC1.1", "SOC 2 CC1.1: disciplinary procedures."),
        CrossReference("NIST_CSF", "PR.IP-1", "NIST CSF PR.IP-1: policy enforcement."),
    ],
}


# ---------------------------------------------------------------------------
# ISO27001Mapper
# ---------------------------------------------------------------------------


class ISO27001Mapper:
    """
    Cross-reference engine for ISO/IEC 27001:2022 Annex A controls.

    Provides:
      - Control lookup by control_id or clause_ref
      - Cross-reference mapping to SOC 2 / NIST CSF
      - Gap detection against a set of assessed controls
      - ControlViolationWriter integration for violation events
      - Report generation for the full control catalogue

    Usage::

        mapper = ISO27001Mapper()
        control = mapper.get_control("eventLogging")
        refs = mapper.get_cross_references("eventLogging")
        gaps = mapper.detect_gaps(assessed_control_ids=["eventLogging"])
        result = mapper.assess_control("eventLogging", status="compliant")

    Full catalogue expansion:
        The 93-control catalogue is represented by a manageable subset
        (27 controls across all 4 domains). To expand to the full set,
        add ISMSControl entries to ISO27001Mapper.append_control() or
        directly to _ISO27001_CONTROLS.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        """
        Initialize the mapper.

        Args:
            control_writer: Optional ControlViolationWriter for emitting
                            violation events when control gaps are detected.
        """
        self._controls: Dict[str, ISMSControl] = dict(_ISO27001_CONTROLS)
        self._cross_refs: Dict[str, List[CrossReference]] = {
            k: list(v) for k, v in _CROSS_REFERENCES.items()
        }
        self._writer = control_writer
        self._incident_engine = IncidentResponseEngine()

    # ------------------------------------------------------------------
    # Control lookup
    # ------------------------------------------------------------------

    def get_control(self, control_id: str) -> ISMSControl:
        """
        Look up a single ISMSControl by its control_id.

        Args:
            control_id: Short camelCase identifier (e.g. "eventLogging").

        Returns:
            The matching ISMSControl.

        Raises:
            KeyError: If control_id is not in the catalogue.
        """
        if control_id not in self._controls:
            raise KeyError(
                f"No ISO 27001 control found for control_id={control_id!r}. "
                f"Known controls: {sorted(self._controls.keys())}"
            )
        return self._controls[control_id]

    def find_by_clause_ref(self, clause_ref: str) -> ISMSControl:
        """
        Look up a control by its Annex A clause reference.

        Args:
            clause_ref: Clause reference (e.g. "A.8.15").

        Returns:
            The matching ISMSControl.

        Raises:
            KeyError: If no control has the given clause_ref.
        """
        for control in self._controls.values():
            if control.clause_ref == clause_ref:
                return control
        raise KeyError(
            f"No ISO 27001 control found for clause_ref={clause_ref!r}"
        )

    def list_controls(
        self,
        domain: Optional[ISMSDomain] = None,
    ) -> List[ISMSControl]:
        """
        List all controls, optionally filtered by domain.

        Args:
            domain: If provided, only controls in this domain are returned.

        Returns:
            List of ISMSControl entries.
        """
        if domain is not None:
            return [
                c for c in self._controls.values() if c.domain == domain
            ]
        return list(self._controls.values())

    def append_control(
        self,
        control: ISMSControl,
        cross_references: Optional[List[CrossReference]] = None,
    ) -> None:
        """
        Append a new control to the catalogue (for expansion).

        Args:
            control:          The ISMSControl to add.
            cross_references: Optional list of CrossReference entries.

        Raises:
            ValueError: If control.control_id already exists in the catalogue.
        """
        if control.control_id in self._controls:
            raise ValueError(
                f"Control control_id={control.control_id!r} already exists "
                f"in the catalogue. Use update to modify existing entries."
            )
        self._controls[control.control_id] = control
        if cross_references:
            self._cross_refs[control.control_id] = cross_references

    # ------------------------------------------------------------------
    # Cross-reference lookup
    # ------------------------------------------------------------------

    def get_cross_references(self, control_id: str) -> List[CrossReference]:
        """
        Get SOC 2 / NIST CSF cross-references for a control.

        Args:
            control_id: Short camelCase identifier.

        Returns:
            List of CrossReference entries (empty if none registered).

        Raises:
            KeyError: If control_id is not in the catalogue.
        """
        if control_id not in self._controls:
            raise KeyError(
                f"No ISO 27001 control found for control_id={control_id!r}"
            )
        return list(self._cross_refs.get(control_id, []))

    def find_controls_by_target(
        self,
        target_framework: str,
        target_ref: str,
    ) -> List[str]:
        """
        Find all ISO 27001 control_ids that cross-reference a specific
        SOC 2 or NIST CSF control.

        Args:
            target_framework: Target framework name (e.g. "SOC_2").
            target_ref:       Target control reference (e.g. "CC6.1").

        Returns:
            List of ISO 27001 control_ids.
        """
        results: List[str] = []
        for ctrl_id, refs in self._cross_refs.items():
            for xr in refs:
                if (
                    xr.target_framework == target_framework
                    and xr.target_ref == target_ref
                ):
                    if ctrl_id in self._controls:
                        results.append(ctrl_id)
        return results

    # ------------------------------------------------------------------
    # Gap detection
    # ------------------------------------------------------------------

    def detect_gaps(
        self,
        assessed_control_ids: List[str],
    ) -> List[ISMSControl]:
        """
        Detect unassessed controls — controls in the catalogue not present
        in the assessed list.

        Args:
            assessed_control_ids: List of control_ids that have been assessed.

        Returns:
            List of ISMSControl entries that are missing from the assessment.
        """
        assessed_set = set(assessed_control_ids)
        return [
            control
            for control in self._controls.values()
            if control.control_id not in assessed_set
        ]

    def detect_domain_gaps(
        self,
        assessed_control_ids: List[str],
        domain: ISMSDomain,
    ) -> List[ISMSControl]:
        """
        Detect unassessed controls within a specific domain.

        Args:
            assessed_control_ids: List of control_ids that have been assessed.
            domain:               The ISMS domain to check.

        Returns:
            List of ISMSControl entries missing from the assessment in
            the given domain.
        """
        assessed_set = set(assessed_control_ids)
        return [
            control
            for control in self._controls.values()
            if control.domain == domain
            and control.control_id not in assessed_set
        ]

    # ------------------------------------------------------------------
    # Assessment
    # ------------------------------------------------------------------

    def assess_control(
        self,
        control_id: str,
        status: ISMSControlStatus = ISMSControlStatus.NOT_ASSESSED,
        gaps: Optional[List[str]] = None,
        assessed_at: Optional[str] = None,
        notes: str = "",
    ) -> ISMSAssessmentResult:
        """
        Produce an ISMSAssessmentResult for a single control.

        Args:
            control_id:  Short camelCase identifier.
            status:      Assessment status.
            gaps:        Gap descriptions, if any.
            assessed_at: ISO8601 UTC timestamp (defaults to now if None).
            notes:       Free-text notes.

        Returns:
            An ISMSAssessmentResult with cross-references attached.

        Raises:
            KeyError: If control_id is not in the catalogue.
        """
        control = self.get_control(control_id)
        cross_refs = self._cross_refs.get(control_id, [])
        if assessed_at is None:
            assessed_at = datetime.now(timezone.utc).isoformat()
        return ISMSAssessmentResult(
            control=control,
            status=status,
            gaps=gaps or [],
            cross_references=list(cross_refs),
            assessed_at=assessed_at,
            notes=notes,
        )

    def generate_report(
        self,
        domain: Optional[ISMSDomain] = None,
    ) -> dict:
        """
        Generate a summary report of the control catalogue.

        Args:
            domain: If provided, limit to a single domain.

        Returns:
            A dict with catalogue summary, control count per domain,
            and an ISO8601 UTC generated_at timestamp.
        """
        controls = self.list_controls(domain)
        generated_at = datetime.now(timezone.utc).isoformat()

        # Count per domain
        domain_counts: Dict[str, int] = {}
        for c in self._controls.values():
            domain_counts[c.domain.value] = (
                domain_counts.get(c.domain.value, 0) + 1
            )

        # Cross-reference coverage
        covered = len(self._cross_refs)
        total = len(self._controls)

        return {
            "framework": ISO27001Framework.ISO_27001_2022.value,
            "generated_at": generated_at,
            "total_controls": total,
            "controls_in_report": len(controls),
            "domain_counts": domain_counts,
            "cross_reference_coverage": {
                "controls_with_refs": covered,
                "total_controls": total,
                "coverage_ratio": round(covered / total, 2) if total > 0 else 0.0,
            },
            "controls": [c.to_dict() for c in controls],
        }

    # ------------------------------------------------------------------
    # ControlViolationWriter integration
    # ------------------------------------------------------------------

    def emit_control_gap_violation(
        self,
        control_id: str,
        trace_id: str,
        turn_number: int = 0,
        sequence: int = 0,
        actor_id: str = "iso-27001-mapper",
        rule_id: str = "iso-27001-control-gap",
        blocked: bool = True,
        consequence_owner: str = "engineering",
        accountable_role: str = "product steward",
        ownership_basis: str = (
            "role_descriptions.md: engineering owns control gap remediation; "
            "product steward holds policy authority over ISMS compliance. "
            "ISO 27001 Annex A control gap detected by ISO27001Mapper."
        ),
    ) -> Optional[str]:
        """
        Emit a control violation for a detected ISMS control gap.

        Writes a ``iso_27001_control_gap_violation`` event to the
        ControlViolationWriter's ImmutableEventLog.

        Args:
            control_id:        The ISO 27001 control_id with a gap.
            trace_id:          Causal trace identifier.
            turn_number:       Turn number for the trace context.
            sequence:          Sequence number within the trace.
            actor_id:          Actor identifier.
            rule_id:           Rule identifier (default: "iso-27001-control-gap").
            blocked:           Whether the action is blocked.
            consequence_owner: Role that owns the downstream effect.
            accountable_role:  Role with policy authority.
            ownership_basis:   Non-speculative grounding string.

        Returns:
            The event_id if the writer was available and wrote the event,
            or None if no writer is configured.
        """
        if not _WRITER_AVAILABLE or self._writer is None:
            return None

        # Resolve control for richer payload context
        try:
            control = self.get_control(control_id)
            detail = (
                f"ISO 27001 control_id={control_id} "
                f"clause_ref={control.clause_ref} "
                f"objective={control.objective}"
            )
        except KeyError:
            detail = f"ISO 27001 control_id={control_id} (unknown control)"

        record = ControlViolationRecord(
            control_id=control_id,
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="iso_27001_control_gap_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=blocked,
            consequence_owner=consequence_owner,
            accountable_role=accountable_role,
            ownership_basis=(
                f"{ownership_basis}. {detail}"
            ),
        )
        result = self._writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )
        canonical_incident_emit(record, engine=self._incident_engine)
        return result

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def list_domains(self) -> List[str]:
        """Return list of domain names present in the catalogue."""
        seen: List[str] = []
        for c in self._controls.values():
            if c.domain.value not in seen:
                seen.append(c.domain.value)
        return seen

    def count_by_domain(self) -> Dict[str, int]:
        """Return count of controls per domain."""
        counts: Dict[str, int] = {}
        for c in self._controls.values():
            key = c.domain.value
            counts[key] = counts.get(key, 0) + 1
        return counts
