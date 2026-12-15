"""
WQ-UNI-3083 — FedRAMP NIST SP 800-53 Cross-Reference Engine.

Provides cross-reference data mapping NIST SP 800-53 rev5 controls (used by
FedRAMP) to external frameworks: SOC 2, ISO 27001, and NIST CSF.

The cross-reference model expresses three relationship layers:
  Layer 1: FedRAMP baseline --> NIST SP 800-53 controls (handled by controls.py)
  Layer 2: FedRAMP+ overlay --> NIST 800-53 control enhancements (handled by controls.py)
  Layer 3: NIST 800-53 control <--> SOC 2 / ISO 27001 / NIST CSF (handled here)

Cross-reference resolution follows the ISO27001Mapper pattern from
iso_27001/mapper.py — lookup by control_id, optional framework filter,
and get_all_references grouped by target framework.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.fedramp.schema import FedRAMPCrossReference

# ---------------------------------------------------------------------------
# Cross-reference catalogue: NIST 800-53 control -> SOC 2 / ISO 27001 / NIST CSF
# ---------------------------------------------------------------------------
# Each key is an 800-53 control_id.
# Each value is a tuple of (target_framework, target_control_id, mapping_notes).
# ---------------------------------------------------------------------------

_FEDRAMP_CROSS_REFERENCES: Dict[str, Tuple[FedRAMPCrossReference, ...]] = {
    "AC-1": (
        FedRAMPCrossReference("AC-1", "SOC_2", "CC1.1",
                              "Access control policy maps to SOC 2 control environment."),
        FedRAMPCrossReference("AC-1", "ISO_27001", "A.5.1",
                              "Information security policy and topic-specific policies."),
        FedRAMPCrossReference("AC-1", "NIST_CSF", "ID.GV-1",
                              "Organizational cybersecurity policy."),
    ),
    "AC-2": (
        FedRAMPCrossReference("AC-2", "SOC_2", "CC6.1",
                              "Account management maps to logical access controls."),
        FedRAMPCrossReference("AC-2", "ISO_27001", "A.9.1.1",
                              "Access control policy for account management."),
        FedRAMPCrossReference("AC-2", "NIST_CSF", "PR.AC-1",
                              "Identities and credentials for authorized users."),
    ),
    "AC-6": (
        FedRAMPCrossReference("AC-6", "SOC_2", "CC6.3",
                              "Least privilege maps to privileged access management."),
        FedRAMPCrossReference("AC-6", "ISO_27001", "A.8.2",
                              "Privileged access rights assignment and management."),
        FedRAMPCrossReference("AC-6", "NIST_CSF", "PR.AC-4",
                              "Access permissions and least privilege."),
    ),
    "AT-1": (
        FedRAMPCrossReference("AT-1", "SOC_2", "CC1.4",
                              "Training policy maps to SOC 2 personnel training."),
        FedRAMPCrossReference("AT-1", "ISO_27001", "A.6.3",
                              "Information security awareness and training."),
        FedRAMPCrossReference("AT-1", "NIST_CSF", "PR.AT-1",
                              "Awareness and training policy."),
    ),
    "AU-1": (
        FedRAMPCrossReference("AU-1", "SOC_2", "CC7.2",
                              "Audit policy maps to monitoring activities."),
        FedRAMPCrossReference("AU-1", "ISO_27001", "A.8.15",
                              "Event logging policy and procedures."),
        FedRAMPCrossReference("AU-1", "NIST_CSF", "PR.PT-1",
                              "Audit/log records policy."),
    ),
    "AU-2": (
        FedRAMPCrossReference("AU-2", "SOC_2", "CC7.2",
                              "Audit events map to system monitoring."),
        FedRAMPCrossReference("AU-2", "ISO_27001", "A.8.15",
                              "Event logging for user activities and exceptions."),
        FedRAMPCrossReference("AU-2", "NIST_CSF", "DE.AE-1",
                              "Event types to be collected for detection."),
    ),
    "CA-2": (
        FedRAMPCrossReference("CA-2", "SOC_2", "CC3.1",
                              "Control assessments map to risk assessment criteria."),
        FedRAMPCrossReference("CA-2", "ISO_27001", "A.5.7",
                              "Threat intelligence and risk assessment."),
        FedRAMPCrossReference("CA-2", "NIST_CSF", "ID.RA-1",
                              "Risk assessment processes."),
    ),
    "CM-1": (
        FedRAMPCrossReference("CM-1", "SOC_2", "CC8.1",
                              "CM policy maps to change management."),
        FedRAMPCrossReference("CM-1", "ISO_27001", "A.5.1",
                              "Configuration management policy."),
        FedRAMPCrossReference("CM-1", "NIST_CSF", "ID.GV-1",
                              "Cybersecurity policy for configuration."),
    ),
    "CM-2": (
        FedRAMPCrossReference("CM-2", "SOC_2", "CC8.1",
                              "Baseline config maps to change management."),
        FedRAMPCrossReference("CM-2", "ISO_27001", "A.8.1",
                              "Endpoint device baseline configuration."),
        FedRAMPCrossReference("CM-2", "NIST_CSF", "PR.IP-1",
                              "Baseline configuration of systems."),
    ),
    "CM-7": (
        FedRAMPCrossReference("CM-7", "SOC_2", "CC6.1",
                              "Least functionality maps to logical access."),
        FedRAMPCrossReference("CM-7", "ISO_27001", "A.8.1",
                              "Endpoint protection and least functionality."),
        FedRAMPCrossReference("CM-7", "NIST_CSF", "PR.PT-3",
                              "Least functionality principle."),
    ),
    "CP-1": (
        FedRAMPCrossReference("CP-1", "SOC_2", "A1.1",
                              "Contingency policy maps to availability."),
        FedRAMPCrossReference("CP-1", "ISO_27001", "A.5.29",
                              "Business continuity during adverse conditions."),
        FedRAMPCrossReference("CP-1", "NIST_CSF", "RC.RP-1",
                              "Recovery planning policy."),
    ),
    "IA-1": (
        FedRAMPCrossReference("IA-1", "SOC_2", "CC6.1",
                              "Identification policy maps to logical access."),
        FedRAMPCrossReference("IA-1", "ISO_27001", "A.8.3",
                              "Information access restriction policy."),
        FedRAMPCrossReference("IA-1", "NIST_CSF", "PR.AC-1",
                              "Identity and access management policy."),
    ),
    "IA-2": (
        FedRAMPCrossReference("IA-2", "SOC_2", "CC6.1",
                              "User authentication maps to logical access controls."),
        FedRAMPCrossReference("IA-2", "ISO_27001", "A.8.5",
                              "Secure authentication methods."),
        FedRAMPCrossReference("IA-2", "NIST_CSF", "PR.AC-7",
                              "User identification and authentication."),
    ),
    "IR-1": (
        FedRAMPCrossReference("IR-1", "SOC_2", "CC7.3",
                              "IR policy maps to incident response."),
        FedRAMPCrossReference("IR-1", "ISO_27001", "A.5.24",
                              "Incident management process."),
        FedRAMPCrossReference("IR-1", "NIST_CSF", "RS.RP-1",
                              "Incident response plan."),
    ),
    "MA-1": (
        FedRAMPCrossReference("MA-1", "SOC_2", "CC6.4",
                              "Maintenance policy maps to physical access."),
        FedRAMPCrossReference("MA-1", "ISO_27001", "A.7.9",
                              "Equipment protection and maintenance."),
        FedRAMPCrossReference("MA-1", "NIST_CSF", "PR.IP-6",
                              "Equipment maintenance policy."),
    ),
    "MP-1": (
        FedRAMPCrossReference("MP-1", "SOC_2", "CC6.5",
                              "Media protection maps to media disposal."),
        FedRAMPCrossReference("MP-1", "ISO_27001", "A.7.10",
                              "Media disposal procedures."),
        FedRAMPCrossReference("MP-1", "NIST_CSF", "PR.DS-3",
                              "Media disposal controls."),
    ),
    "PE-1": (
        FedRAMPCrossReference("PE-1", "SOC_2", "CC6.4",
                              "Physical security maps to physical access controls."),
        FedRAMPCrossReference("PE-1", "ISO_27001", "A.7.1",
                              "Physical security perimeter."),
        FedRAMPCrossReference("PE-1", "NIST_CSF", "PR.AC-2",
                              "Physical access to assets."),
    ),
    "PL-1": (
        FedRAMPCrossReference("PL-1", "SOC_2", "CC1.1",
                              "Planning policy maps to control environment."),
        FedRAMPCrossReference("PL-1", "ISO_27001", "A.5.1",
                              "Information security planning."),
        FedRAMPCrossReference("PL-1", "NIST_CSF", "ID.GV-1",
                              "Cybersecurity planning policy."),
    ),
    "PM-1": (
        FedRAMPCrossReference("PM-1", "SOC_2", "CC1.1",
                              "InfoSec program maps to control environment."),
        FedRAMPCrossReference("PM-1", "ISO_27001", "A.5.1",
                              "Information security program plan."),
        FedRAMPCrossReference("PM-1", "NIST_CSF", "ID.GV-2",
                              "Cybersecurity program governance."),
    ),
    "PS-1": (
        FedRAMPCrossReference("PS-1", "SOC_2", "CC1.4",
                              "Personnel security maps to HR practices."),
        FedRAMPCrossReference("PS-1", "ISO_27001", "A.6.1",
                              "Background screening before employment."),
        FedRAMPCrossReference("PS-1", "NIST_CSF", "PR.AT-1",
                              "Personnel security awareness."),
    ),
    "PT-1": (
        FedRAMPCrossReference("PT-1", "SOC_2", "C1.1",
                              "PII processing maps to privacy criteria."),
        FedRAMPCrossReference("PT-1", "ISO_27001", "A.5.31",
                              "Regulatory compliance for PII."),
        FedRAMPCrossReference("PT-1", "NIST_CSF", "ID.GV-3",
                              "Legal and regulatory requirements."),
    ),
    "RA-1": (
        FedRAMPCrossReference("RA-1", "SOC_2", "CC3.1",
                              "Risk assessment policy maps to risk assessment criteria."),
        FedRAMPCrossReference("RA-1", "ISO_27001", "A.5.7",
                              "Threat intelligence and risk assessment."),
        FedRAMPCrossReference("RA-1", "NIST_CSF", "ID.RA-1",
                              "Risk assessment policy."),
    ),
    "SA-1": (
        FedRAMPCrossReference("SA-1", "SOC_2", "CC5.1",
                              "Acquisition policy maps to vendor oversight."),
        FedRAMPCrossReference("SA-1", "ISO_27001", "A.5.19",
                              "Supplier security requirements."),
        FedRAMPCrossReference("SA-1", "NIST_CSF", "ID.SC-3",
                              "Supply chain risk management."),
    ),
    "SC-1": (
        FedRAMPCrossReference("SC-1", "SOC_2", "CC6.1",
                              "Comm protection policy maps to logical access."),
        FedRAMPCrossReference("SC-1", "ISO_27001", "A.8.20",
                              "Network security controls."),
        FedRAMPCrossReference("SC-1", "NIST_CSF", "PR.AC-5",
                              "Network integrity policy."),
    ),
    "SC-8": (
        FedRAMPCrossReference("SC-8", "SOC_2", "CC6.1",
                              "Transmission security maps to cryptographic controls."),
        FedRAMPCrossReference("SC-8", "ISO_27001", "A.8.24",
                              "Cryptographic controls for data in transit."),
        FedRAMPCrossReference("SC-8", "NIST_CSF", "PR.DS-2",
                              "Data-in-transit protection."),
    ),
    "SI-1": (
        FedRAMPCrossReference("SI-1", "SOC_2", "CC7.1",
                              "Integrity policy maps to vulnerability management."),
        FedRAMPCrossReference("SI-1", "ISO_27001", "A.8.8",
                              "Technical vulnerability management."),
        FedRAMPCrossReference("SI-1", "NIST_CSF", "PR.IP-1",
                              "Information protection processes."),
    ),
    "SI-2": (
        FedRAMPCrossReference("SI-2", "SOC_2", "CC7.1",
                              "Flaw remediation maps to vulnerability management."),
        FedRAMPCrossReference("SI-2", "ISO_27001", "A.8.8",
                              "Technical vulnerability remediation."),
        FedRAMPCrossReference("SI-2", "NIST_CSF", "ID.RA-1",
                              "Vulnerability assessment and remediation."),
    ),
    "SR-1": (
        FedRAMPCrossReference("SR-1", "SOC_2", "CC5.1",
                              "Supply chain policy maps to vendor oversight."),
        FedRAMPCrossReference("SR-1", "ISO_27001", "A.5.19",
                              "Supply chain security policy."),
        FedRAMPCrossReference("SR-1", "NIST_CSF", "ID.SC-1",
                              "Supply chain risk management policy."),
    ),
}


def _build_flat_catalogue() -> Tuple[FedRAMPCrossReference, ...]:
    """Build a flat tuple of all cross-references for iteration."""
    all_refs: List[FedRAMPCrossReference] = []
    for refs in _FEDRAMP_CROSS_REFERENCES.values():
        all_refs.extend(refs)
    return tuple(all_refs)


ALL_CROSS_REFERENCES: Tuple[FedRAMPCrossReference, ...] = _build_flat_catalogue()


# ---------------------------------------------------------------------------
# FedRAMPCrossReferenceEngine
# ---------------------------------------------------------------------------


class FedRAMPCrossReferenceEngine:
    """
    Resolves cross-references between FedRAMP/NIST controls and external
    frameworks (SOC 2, ISO 27001, NIST CSF).

    lookup(control_id, target_framework) returns matching FedRAMPCrossReference(s).
    get_all_references(control_id) returns references grouped by framework.
    """

    def __init__(self) -> None:
        self._cross_refs: Dict[str, Tuple[FedRAMPCrossReference, ...]] = {
            k: tuple(v) for k, v in _FEDRAMP_CROSS_REFERENCES.items()
        }

    def lookup(
        self,
        control_id: str,
        target_framework: Optional[str] = None,
    ) -> Tuple[FedRAMPCrossReference, ...]:
        """
        Look up cross-references for a given FedRAMP/NIST control.

        Args:
            control_id:        NIST SP 800-53 control identifier.
            target_framework:  Optional filter by framework name
                               (e.g. "SOC_2", "ISO_27001", "NIST_CSF").

        Returns:
            Tuple of matching FedRAMPCrossReference entries.
            Returns empty tuple if control_id is unknown or has no matches.
        """
        refs = self._cross_refs.get(control_id, ())
        if target_framework is not None:
            refs = tuple(r for r in refs if r.target_framework == target_framework)
        return refs

    def get_all_references(
        self,
        control_id: str,
    ) -> Dict[str, List[FedRAMPCrossReference]]:
        """
        Return all cross-references for a control_id grouped by target_framework.

        Args:
            control_id: NIST SP 800-53 control identifier.

        Returns:
            Dict mapping target_framework -> list of FedRAMPCrossReference.
            Returns empty dict if control_id is unknown.
        """
        result: Dict[str, List[FedRAMPCrossReference]] = {}
        refs = self._cross_refs.get(control_id, ())
        for ref in refs:
            if ref.target_framework not in result:
                result[ref.target_framework] = []
            result[ref.target_framework].append(ref)
        return result

    def list_controls_with_refs(self) -> Tuple[str, ...]:
        """Return all control_ids that have cross-references defined."""
        return tuple(sorted(self._cross_refs.keys()))


__all__ = [
    "FedRAMPCrossReferenceEngine",
    "ALL_CROSS_REFERENCES",
    "FEDRAMP_ENHANCEMENTS",
]
