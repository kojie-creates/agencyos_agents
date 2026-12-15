# coding: utf-8
# WQ-UNI-3082
"""
runtime/compliance/pci_dss/schema.py -- WQ-UNI-3082

PCI DSS v4.0 schema definitions.

Provides frozen dataclasses for:
  - PCIRequirement: One of the 12 high-level PCI DSS v4.0 requirements
  - PCIAssessmentResult: Assessment of PCI DSS compliance posture
  - CDEScope: Cardholder Data Environment (CDE) scoping record

PCI DSS v4.0 defines 12 requirements across 6 control objectives:

  Build and Maintain a Secure Network and Systems
    Req 1 — Install and maintain network security controls
    Req 2 — Apply secure configurations to all system components

  Protect Cardholder Data
    Req 3 — Protect stored account data
    Req 4 — Protect cardholder data during transmission over open, public networks

  Maintain a Vulnerability Management Program
    Req 5 — Protect all systems and networks from malicious software
    Req 6 — Develop and maintain secure systems and applications

  Implement Strong Access Control Measures
    Req 7 — Restrict access by business need-to-know
    Req 8 — Identify users and authenticate access
    Req 9 — Restrict physical access to cardholder data

  Regularly Monitor and Test Networks
    Req 10 — Log and monitor all access to system components
    Req 11 — Test security of systems and networks regularly

  Maintain an Information Security Policy
    Req 12 — Support information security with organizational policies

Design constraints:
  - All dataclasses are frozen (immutable).
  - All timestamps are ISO 8601 UTC.
  - No inference: all outputs strictly derived from validated inputs.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ControlObjective(enum.Enum):
    """PCI DSS v4.0 control objectives."""
    SECURE_NETWORK = "Build and Maintain a Secure Network and Systems"
    PROTECT_CARDHOLDER_DATA = "Protect Cardholder Data"
    VULNERABILITY_MANAGEMENT = "Maintain a Vulnerability Management Program"
    ACCESS_CONTROL = "Implement Strong Access Control Measures"
    MONITOR_TEST = "Regularly Monitor and Test Networks"
    INFO_SECURITY_POLICY = "Maintain an Information Security Policy"


class PCIRequirementStatus(enum.Enum):
    """Compliance status for a PCI DSS requirement."""
    COMPLIANT = "compliant"
    NOT_COMPLIANT = "not_compliant"
    NOT_APPLICABLE = "not_applicable"
    NOT_ASSESSED = "not_assessed"


class CDEScopeStatus(enum.Enum):
    """CDE scoping classification for a system component."""
    IN_SCOPE = "in_scope"
    OUT_OF_SCOPE = "out_of_scope"
    CONNECTED_TO = "connected_to"
    UNDETERMINED = "undetermined"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PCIRequirement:
    """
    A single PCI DSS v4.0 high-level requirement.

    Attributes:
        requirement_id:   Short identifier (e.g. "Req 1", "Req 12").
        title:            Short title of the requirement.
        objective:        The parent ControlObjective this requirement belongs to.
        description:      Concise description of what the requirement covers.
        status:           Current compliance status for this requirement.
    """
    requirement_id: str
    title: str
    objective: ControlObjective
    description: str
    status: PCIRequirementStatus = PCIRequirementStatus.NOT_ASSESSED


@dataclass(frozen=True)
class CDEScope:
    """
    Cardholder Data Environment (CDE) scoping record.

    Attributes:
        component_id:     Identifier of the system component being scoped.
        component_type:   Type of component (e.g. "server", "network_device",
                         "application", "database", "service").
        scope_status:     CDE scoping classification.
        justification:    Non-speculative justification for the scoping determination.
        assessed_at:      ISO 8601 UTC timestamp of the scoping assessment.
    """
    component_id: str
    component_type: str
    scope_status: CDEScopeStatus
    justification: str
    assessed_at: str


@dataclass(frozen=True)
class FrameworkCrossReference:
    """
    Cross-reference from a PCI DSS requirement to an external framework control.

    Attributes:
        pci_requirement_id:  The PCI DSS requirement being cross-referenced.
        external_framework:  Target framework name (e.g. "SOC 2", "NIST CSF").
        external_control_id: Control identifier within the target framework.
        external_control_title: Human-readable title of the external control.
        coverage_gap:        True if this cross-reference identifies a gap.
        gap_description:     Description of the gap, if any.
    """
    pci_requirement_id: str
    external_framework: str
    external_control_id: str
    external_control_title: str
    coverage_gap: bool = False
    gap_description: str = ""


@dataclass(frozen=True)
class PCIRequirementGap:
    """
    A detected gap in PCI DSS requirement coverage.

    Attributes:
        requirement_id:  The PCI DSS requirement with a gap.
        gap_type:        Category of gap (e.g. "missing_control", "insufficient_evidence",
                        "scope_exclusion").
        description:     Human-readable description of the gap.
        severity:        Severity rating (e.g. "critical", "high", "medium", "low").
    """
    requirement_id: str
    gap_type: str
    description: str
    severity: str


@dataclass(frozen=True)
class PCIAssessmentResult:
    """
    Complete result of a PCI DSS v4.0 assessment.

    Attributes:
        assessment_id:      Unique identifier for this assessment.
        system_id:          Identifier of the system under assessment.
        requirements:       List of all 12 PCI DSS requirements with their statuses.
        cde_scope_records:  CDE scoping records for assessed components.
        cross_references:   Cross-references to external frameworks.
        gaps:               Detected gaps in PCI DSS coverage.
        overall_status:     Overall compliance verdict.
        assessed_at:        ISO 8601 UTC timestamp of the assessment.
        provider_name:      Legal name of the organisation being assessed (optional).
    """
    assessment_id: str
    system_id: str
    requirements: tuple[PCIRequirement, ...] = field(default_factory=tuple)
    cde_scope_records: tuple[CDEScope, ...] = field(default_factory=tuple)
    cross_references: tuple[FrameworkCrossReference, ...] = field(default_factory=tuple)
    gaps: tuple[PCIRequirementGap, ...] = field(default_factory=tuple)
    overall_status: PCIRequirementStatus = PCIRequirementStatus.NOT_ASSESSED
    assessed_at: str = ""
    provider_name: str = ""


# ---------------------------------------------------------------------------
# PCI DSS v4.0 — all 12 requirements with their control objectives
# ---------------------------------------------------------------------------

PCI_DSS_REQUIREMENTS: tuple[PCIRequirement, ...] = (
    PCIRequirement(
        requirement_id="Req 1",
        title="Install and Maintain Network Security Controls",
        objective=ControlObjective.SECURE_NETWORK,
        description=(
            "Network security controls (NSCs) must be implemented and maintained "
            "to protect cardholder data and control traffic into and out of the "
            "cardholder data environment."
        ),
    ),
    PCIRequirement(
        requirement_id="Req 2",
        title="Apply Secure Configurations to All System Components",
        objective=ControlObjective.SECURE_NETWORK,
        description=(
            "System components must be configured securely. Vendor-supplied "
            "defaults must be changed or removed, including passwords, "
            "security parameters, and unnecessary services."
        ),
    ),
    PCIRequirement(
        requirement_id="Req 3",
        title="Protect Stored Account Data",
        objective=ControlObjective.PROTECT_CARDHOLDER_DATA,
        description=(
            "Protect stored account data using strong cryptography, truncation, "
            "tokenization, or hashing. Render PAN unreadable wherever stored. "
            "Minimize storage of sensitive authentication data."
        ),
    ),
    PCIRequirement(
        requirement_id="Req 4",
        title="Protect Cardholder Data During Transmission",
        objective=ControlObjective.PROTECT_CARDHOLDER_DATA,
        description=(
            "Encrypt cardholder data during transmission over open, public "
            "networks using strong cryptography and security protocols."
        ),
    ),
    PCIRequirement(
        requirement_id="Req 5",
        title="Protect All Systems and Networks from Malicious Software",
        objective=ControlObjective.VULNERABILITY_MANAGEMENT,
        description=(
            "Deploy anti-malware software on all systems commonly affected by "
            "malicious software. Ensure anti-malware mechanisms are active, "
            "current, and generate audit logs."
        ),
    ),
    PCIRequirement(
        requirement_id="Req 6",
        title="Develop and Maintain Secure Systems and Applications",
        objective=ControlObjective.VULNERABILITY_MANAGEMENT,
        description=(
            "Develop and maintain secure systems and applications by identifying "
            "and remediating security vulnerabilities, following secure coding "
            "practices, and managing patches."
        ),
    ),
    PCIRequirement(
        requirement_id="Req 7",
        title="Restrict Access by Business Need-to-Know",
        objective=ControlObjective.ACCESS_CONTROL,
        description=(
            "Restrict access to system components and cardholder data to only "
            "those individuals whose job requires such access. Implement need-to-know "
            "access control systems."
        ),
    ),
    PCIRequirement(
        requirement_id="Req 8",
        title="Identify Users and Authenticate Access",
        objective=ControlObjective.ACCESS_CONTROL,
        description=(
            "Identify and authenticate all users accessing system components. "
            "Implement multi-factor authentication for all non-console access "
            "into the CDE and for remote network access."
        ),
    ),
    PCIRequirement(
        requirement_id="Req 9",
        title="Restrict Physical Access to Cardholder Data",
        objective=ControlObjective.ACCESS_CONTROL,
        description=(
            "Restrict physical access to cardholder data and system components. "
            "Implement physical security controls including facility entry controls, "
            "visitor management, and media disposal."
        ),
    ),
    PCIRequirement(
        requirement_id="Req 10",
        title="Log and Monitor All Access to System Components",
        objective=ControlObjective.MONITOR_TEST,
        description=(
            "Implement audit logging to track all access to system components "
            "and cardholder data. Protect audit trails from modification and "
            "retain logs per PCI DSS retention requirements."
        ),
    ),
    PCIRequirement(
        requirement_id="Req 11",
        title="Test Security of Systems and Networks Regularly",
        objective=ControlObjective.MONITOR_TEST,
        description=(
            "Test security controls, systems, and networks regularly. Perform "
            "internal and external vulnerability assessments, penetration testing, "
            "and intrusion detection/ prevention monitoring."
        ),
    ),
    PCIRequirement(
        requirement_id="Req 12",
        title="Support Information Security with Organizational Policies",
        objective=ControlObjective.INFO_SECURITY_POLICY,
        description=(
            "Maintain information security policies, risk management processes, "
            "incident response plans, and security awareness programs. Assign "
            "security accountability at all levels."
        ),
    ),
)

# ---------------------------------------------------------------------------
# Lookup helper
# ---------------------------------------------------------------------------

_PCI_DSS_REQUIREMENT_MAP: dict[str, PCIRequirement] = {
    req.requirement_id: req for req in PCI_DSS_REQUIREMENTS
}


def get_requirement(requirement_id: str) -> PCIRequirement:
    """
    Look up a PCI DSS requirement by its requirement_id.

    Args:
        requirement_id: Short identifier (e.g. "Req 1", "Req 12").

    Returns:
        The matching PCIRequirement.

    Raises:
        KeyError: If requirement_id is not a recognised PCI DSS requirement.
    """
    if requirement_id not in _PCI_DSS_REQUIREMENT_MAP:
        raise KeyError(
            f"Unknown PCI DSS requirement_id: {requirement_id!r}. "
            f"Must be one of: {sorted(_PCI_DSS_REQUIREMENT_MAP.keys())}"
        )
    return _PCI_DSS_REQUIREMENT_MAP[requirement_id]


__all__ = [
    "ControlObjective",
    "PCIRequirementStatus",
    "CDEScopeStatus",
    "PCIRequirement",
    "CDEScope",
    "FrameworkCrossReference",
    "PCIRequirementGap",
    "PCIAssessmentResult",
    "PCI_DSS_REQUIREMENTS",
    "get_requirement",
]
