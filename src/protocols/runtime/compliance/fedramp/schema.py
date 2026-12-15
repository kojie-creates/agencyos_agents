"""
WQ-UNI-3083 — FedRAMP Cross-Reference Schema Definitions.

Defines frozen dataclasses and enums for the FedRAMP compliance module
representing NIST SP 800-53 rev5 controls within FedRAMP Low/Moderate/High
baselines, cross-references to external frameworks (SOC 2, ISO 27001,
NIST CSF), and assessment results.

Design follows iso_27001/schema.py and pci_dss/schema.py patterns.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Dict, Tuple


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class FedRAMPPackageType(str, enum.Enum):
    """FedRAMP authorization package type."""

    READINESS_ASSESSMENT = "readiness_assessment"
    PROVISIONAL_AUTHORIZATION = "provisional_authorization"
    AGENCY_AUTHORIZATION = "agency_authorization"
    CONTINUOUS_MONITORING = "continuous_monitoring"


class FedRAMPBaseline(str, enum.Enum):
    """FedRAMP impact baseline."""

    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"


class FedRAMPControlStatus(str, enum.Enum):
    """Assessment status for a single FedRAMP/NIST control."""

    SATISFIED = "satisfied"
    NOT_SATISFIED = "not_satisfied"
    PARTIALLY_SATISFIED = "partially_satisfied"
    NOT_APPLICABLE = "not_applicable"
    NOT_ASSESSED = "not_assessed"
    INHERITED = "inherited"
    PLANNED = "planned"


class FedRAMPControlFamily(str, enum.Enum):
    """NIST SP 800-53 rev5 control families relevant to FedRAMP."""

    AC = "Access Control"
    AT = "Awareness and Training"
    AU = "Audit and Accountability"
    CA = "Assessment, Authorization, and Monitoring"
    CM = "Configuration Management"
    CP = "Contingency Planning"
    IA = "Identification and Authentication"
    IR = "Incident Response"
    MA = "Maintenance"
    MP = "Media Protection"
    PE = "Physical and Environmental Protection"
    PL = "Planning"
    PM = "Program Management"
    PS = "Personnel Security"
    PT = "Personally Identifiable Information Processing and Transparency"
    RA = "Risk Assessment"
    SA = "System and Services Acquisition"
    SC = "System and Communications Protection"
    SI = "System and Information Integrity"
    SR = "Supply Chain Risk Management"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FedRAMPControl:
    """
    A single NIST SP 800-53 rev5 control within the FedRAMP baseline.

    Fields:
        control_id:          NIST SP 800-53 control identifier (e.g. "AC-1", "AC-2(1)").
        family:              Control family enum.
        title:               Short title of the control.
        description:         Control description from NIST SP 800-53.
        baseline_low:        True if included in Low baseline.
        baseline_moderate:   True if included in Moderate baseline.
        baseline_high:       True if included in High baseline.
        fedramp_enhancement: True if FedRAMP overlay adds requirements beyond NIST baseline.
        enhancement_notes:   FedRAMP-specific augmentation notes.
    """

    control_id: str
    family: FedRAMPControlFamily
    title: str
    description: str
    baseline_low: bool
    baseline_moderate: bool
    baseline_high: bool
    fedramp_enhancement: bool = False
    enhancement_notes: str = ""

    def to_dict(self) -> Dict:
        return {
            "control_id": self.control_id,
            "family": self.family.value,
            "title": self.title,
            "description": self.description,
            "baseline_low": self.baseline_low,
            "baseline_moderate": self.baseline_moderate,
            "baseline_high": self.baseline_high,
            "fedramp_enhancement": self.fedramp_enhancement,
            "enhancement_notes": self.enhancement_notes,
        }


@dataclass(frozen=True)
class FedRAMPCrossReference:
    """
    Cross-reference from a FedRAMP/NIST control to another framework control.

    Fields:
        source_control_id: FedRAMP/NIST control identifier (e.g. "AC-2").
        target_framework:  Target framework name (e.g. "SOC_2", "ISO_27001", "NIST_CSF").
        target_control_id: Control identifier in the target framework (e.g. "CC6.1").
        mapping_notes:     Optional notes on how the mapping applies.
    """

    source_control_id: str
    target_framework: str
    target_control_id: str
    mapping_notes: str = ""

    def to_dict(self) -> Dict:
        return {
            "source_control_id": self.source_control_id,
            "target_framework": self.target_framework,
            "target_control_id": self.target_control_id,
            "mapping_notes": self.mapping_notes,
        }


@dataclass(frozen=True)
class FedRAMPBaselineProfile:
    """
    Complete set of controls required for a given FedRAMP baseline.

    Fields:
        baseline:      The FedRAMP baseline (Low/Moderate/High).
        controls:      Tuple of FedRAMPControl entries in this baseline.
        control_count: Number of controls in the baseline.
    """

    baseline: FedRAMPBaseline
    controls: Tuple[FedRAMPControl, ...]
    control_count: int


@dataclass(frozen=True)
class FedRAMPAssessmentResult:
    """
    Complete result of a FedRAMP control assessment.

    Fields:
        assessment_id:      Unique identifier for this assessment.
        system_id:          Identifier of the system under assessment.
        package_type:       FedRAMP authorization package type.
        baseline:           The FedRAMP baseline assessed.
        control_assessments: Tuple of (control, status) pairs.
        cross_references:   Cross-references to external frameworks.
        overall_status:     Overall compliance verdict.
        assessed_at:        ISO 8601 UTC timestamp of the assessment.
        provider_name:      Legal name of the organisation being assessed (optional).
    """

    assessment_id: str
    system_id: str
    package_type: FedRAMPPackageType
    baseline: FedRAMPBaseline
    control_assessments: Tuple[Tuple[FedRAMPControl, FedRAMPControlStatus], ...]
    cross_references: Tuple[FedRAMPCrossReference, ...] = ()
    overall_status: str = "not_assessed"
    assessed_at: str = ""
    provider_name: str = ""


__all__ = [
    "FedRAMPPackageType",
    "FedRAMPBaseline",
    "FedRAMPControlStatus",
    "FedRAMPControlFamily",
    "FedRAMPControl",
    "FedRAMPCrossReference",
    "FedRAMPBaselineProfile",
    "FedRAMPAssessmentResult",
]
