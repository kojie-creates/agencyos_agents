# WQ-UNI-013
"""
WQ-UNI-013 — US Financial Compliance Schema.

Defines frozen dataclasses and enumerations used throughout the US financial
compliance mapping layer (CFPB, FINRA, SEC Reg SCI, SR 11-7).

Admissibility rules enforced:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. FinancialComplianceReport carries an ISO8601 generated_at timestamp.
  4. overall_status is a plain string computed by the mapper, not inferred here.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import List


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class USFinancialFramework(str, enum.Enum):
    """
    Enumeration of supported US financial regulatory frameworks.

    Values:
        CFPB        — Consumer Financial Protection Bureau rules.
        FINRA       — Financial Industry Regulatory Authority rules.
        SEC_REG_SCI — SEC Regulation Systems Compliance and Integrity.
        SR_11_7     — Federal Reserve SR 11-7 Model Risk Management guidance.
    """
    CFPB = "CFPB"
    FINRA = "FINRA"
    SEC_REG_SCI = "SEC_REG_SCI"
    SR_11_7 = "SR_11_7"


class ControlStatus(str, enum.Enum):
    """
    Compliance status for an individual control mapping.

    Values:
        compliant       — Control fully satisfies the requirement.
        non_compliant   — Control does not satisfy the requirement.
        partial         — Control partially satisfies the requirement.
    """
    compliant = "compliant"
    non_compliant = "non_compliant"
    partial = "partial"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FinancialControlMapping:
    """
    Immutable mapping of an internal control to a regulatory requirement.

    Fields:
        control_id:      Internal identifier for the control (e.g. "fair_lending_disclosure").
        framework:       The USFinancialFramework this mapping belongs to.
        requirement_ref: Regulatory citation (e.g. "12 CFR 1002", "FINRA Rule 4511").
        description:     Human-readable description of the requirement.
        status:          Current ControlStatus for this mapping.
    """
    control_id: str
    framework: USFinancialFramework
    requirement_ref: str
    description: str
    status: ControlStatus

    def to_dict(self) -> dict:
        return {
            "control_id": self.control_id,
            "framework": self.framework.value,
            "requirement_ref": self.requirement_ref,
            "description": self.description,
            "status": self.status.value,
        }


@dataclass(frozen=True)
class FinancialComplianceReport:
    """
    Immutable report aggregating all FinancialControlMappings for a run.

    Fields:
        mappings:        Tuple of FinancialControlMapping records included in the report.
        generated_at:    ISO8601 UTC timestamp when the report was generated.
        overall_status:  Aggregate status string derived from the mappings
                         ("compliant", "non_compliant", or "partial").
    """
    mappings: tuple[FinancialControlMapping, ...]
    generated_at: str
    overall_status: str

    def to_dict(self) -> dict:
        return {
            "mappings": [m.to_dict() for m in self.mappings],
            "generated_at": self.generated_at,
            "overall_status": self.overall_status,
        }
