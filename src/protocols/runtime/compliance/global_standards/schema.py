# WQ-UNI-014
"""
Global Standards Mapping — schema types.

Defines the enumerations and frozen dataclasses used throughout the
global standards mapping subsystem.

Admissibility rules:
  1. All outputs strictly derived from validated inputs — no inference.
  2. All dataclasses are frozen for determinism guarantee.
  3. generated_at carries an ISO8601 UTC timestamp.
  4. ControlStatus values are exhaustive — no implicit/unknown states.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import List


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class GlobalStandard(str, enum.Enum):
    """
    Supported global compliance standards.

    Values:
        ISO_27001   — ISO/IEC 27001 Information Security Management
        SOC_2       — AICPA SOC 2 Trust Services Criteria
        HITRUST_CSF — HITRUST Common Security Framework
        ISO_42001   — ISO/IEC 42001 AI Management System
    """
    ISO_27001   = "ISO_27001"
    SOC_2       = "SOC_2"
    HITRUST_CSF = "HITRUST_CSF"
    ISO_42001   = "ISO_42001"


class ControlStatus(str, enum.Enum):
    """
    Compliance status of a control mapping.

    Values:
        compliant       — Control is fully satisfied.
        non_compliant   — Control is not satisfied.
        partial         — Control is partially satisfied.
        not_applicable  — Control does not apply in this context.
    """
    compliant      = "compliant"
    non_compliant  = "non_compliant"
    partial        = "partial"
    not_applicable = "not_applicable"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StandardControlMapping:
    """
    Immutable mapping of an internal control to a specific clause within a
    global compliance standard.

    Fields:
        control_id  — Internal control identifier (e.g. "change_management").
        standard    — The GlobalStandard this mapping targets.
        clause_ref  — Standard clause reference (e.g. "A.12.1.1").
        description — Human-readable description of the control/clause.
        status      — Current ControlStatus for this mapping.
    """
    control_id:  str
    standard:    GlobalStandard
    clause_ref:  str
    description: str
    status:      ControlStatus

    def to_dict(self) -> dict:
        return {
            "control_id":  self.control_id,
            "standard":    self.standard.value,
            "clause_ref":  self.clause_ref,
            "description": self.description,
            "status":      self.status.value,
        }


@dataclass(frozen=True)
class GlobalStandardsReport:
    """
    Immutable report containing all control mappings for a requested set of
    global standards.

    Fields:
        mappings     — List of StandardControlMapping records.
        generated_at — ISO8601 UTC timestamp of report generation.
    """
    mappings:     tuple[StandardControlMapping, ...]
    generated_at: str

    def to_dict(self) -> dict:
        return {
            "mappings":     [m.to_dict() for m in self.mappings],
            "generated_at": self.generated_at,
        }
