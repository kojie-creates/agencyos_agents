"""
WQ-UNI-3081 — ISO/IEC 27001:2022 Schema Definitions.

Defines frozen dataclasses and enums for the ISO 27001 cross-reference
framework representing Annex A ISMS controls, assessment results, and
framework identification.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class ISO27001Framework(str, enum.Enum):
    """ISO/IEC 27001:2022 Information Security Management System framework."""

    ISO_27001_2022 = "ISO_27001_2022"


class ISMSDomain(str, enum.Enum):
    """Annex A control domains in ISO/IEC 27001:2022."""

    ORGANIZATIONAL = "organizational"
    PEOPLE = "people"
    PHYSICAL = "physical"
    TECHNOLOGICAL = "technological"


class ISMSControlStatus(str, enum.Enum):
    """Assessment status of an individual ISMS control."""

    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    PARTIAL = "partial"
    NOT_APPLICABLE = "not_applicable"
    NOT_ASSESSED = "not_assessed"


class ISO27001Clause(str, enum.Enum):
    """Annex A clause categories in ISO/IEC 27001:2022."""

    # Organizational controls (Clauses 5.1-5.37)
    A5_1 = "A.5"
    # People controls (Clauses 6.1-6.8)
    A6_1 = "A.6"
    # Physical controls (Clauses 7.1-7.14)
    A7_1 = "A.7"
    # Technological controls (Clauses 8.1-8.34)
    A8_1 = "A.8"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ISMSControl:
    """
    Represents a single ISO/IEC 27001:2022 Annex A control.

    Fields:
        domain:      The ISMS domain (organizational, people, physical, technological).
        control_id:  Short camelCase identifier (e.g. "informationSecurityPolicy").
        clause_ref:  Full Annex A clause reference (e.g. "A.5.1").
        objective:   The control objective as described in the standard.
        description: Human-readable description of the control purpose.
        category:    The clause category within the domain (e.g. "5.1" for
                     Information Security Policies within Organizational).
    """

    domain: ISMSDomain
    control_id: str
    clause_ref: str
    objective: str
    description: str
    category: str = ""

    def to_dict(self) -> dict:
        return {
            "domain": self.domain.value,
            "control_id": self.control_id,
            "clause_ref": self.clause_ref,
            "objective": self.objective,
            "description": self.description,
            "category": self.category,
        }


@dataclass(frozen=True)
class CrossReference:
    """
    A single cross-reference from an ISO 27001 control to another framework.

    Fields:
        target_framework: The target framework name (e.g. "SOC_2", "NIST_CSF").
        target_ref:       The specific control reference in the target framework
                          (e.g. "CC6.1", "PR.AC-1").
        mapping_notes:    Optional notes on how the mapping applies.
    """

    target_framework: str
    target_ref: str
    mapping_notes: str = ""


@dataclass(frozen=True)
class ISMSAssessmentResult:
    """
    Assessment result for an ISO 27001 Annex A control.

    Fields:
        control:          The ISMSControl being assessed.
        status:           Current compliance status.
        gaps:             List of gap descriptions if non-compliant or partial.
        cross_references: List of CrossReference entries mapping to other
                          frameworks (SOC 2, NIST CSF, etc.).
        assessed_at:      ISO8601 UTC timestamp of assessment (optional).
        notes:            Free-text assessment notes.
    """

    control: ISMSControl
    status: ISMSControlStatus
    gaps: List[str] = field(default_factory=list)
    cross_references: List[CrossReference] = field(default_factory=list)
    assessed_at: Optional[str] = None
    notes: str = ""

    def to_dict(self) -> Dict:
        return {
            "control": self.control.to_dict(),
            "status": self.status.value,
            "gaps": list(self.gaps),
            "cross_references": [
                {
                    "target_framework": xr.target_framework,
                    "target_ref": xr.target_ref,
                    "mapping_notes": xr.mapping_notes,
                }
                for xr in self.cross_references
            ],
            "assessed_at": self.assessed_at or "",
            "notes": self.notes,
        }
