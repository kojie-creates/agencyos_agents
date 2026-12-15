# coding: utf-8
# WQ-UNI-3082
"""
runtime/compliance/pci_dss/ -- PCI DSS v4.0 cross-reference framework.

Provides the PCIDSSEngine for assessing compliance with PCI DSS v4.0,
cross-referencing against SOC 2 and NIST CSF controls, detecting gaps,
and emitting control violations.

Exports:
    PCIDSSEngine             — Cross-reference and assessment engine
    PCIAssessmentResult      — Assessment result dataclass
    PCIRequirement           — Single PCI DSS requirement dataclass
    PCIRequirementStatus     — Enum of compliance statuses
    PCIRequirementGap        — Gap detection result
    CDEScope                 — CDE scoping record
    CDEScopeStatus           — Enum of CDE scoping classifications
    ControlObjective         — PCI DSS control objectives
    FrameworkCrossReference  — Cross-reference to external control
    PCI_DSS_REQUIREMENTS     — All 12 PCI DSS v4.0 requirements
    get_requirement          — Lookup helper
"""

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
from src.protocols.runtime.compliance.pci_dss.mapper import PCIDSSEngine

__all__ = [
    "PCIDSSEngine",
    "PCIAssessmentResult",
    "PCIRequirement",
    "PCIRequirementStatus",
    "PCIRequirementGap",
    "CDEScope",
    "CDEScopeStatus",
    "ControlObjective",
    "FrameworkCrossReference",
    "PCI_DSS_REQUIREMENTS",
    "get_requirement",
]
