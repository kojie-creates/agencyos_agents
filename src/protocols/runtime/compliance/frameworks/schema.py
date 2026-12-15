# WQ-UNI-351
"""
Compliance Frameworks Schema — WQ-UNI-351 Phase 1.

Defines enumerations and frozen dataclasses for the framework abstraction layer
covering ISO 27001, PCI DSS, and EU GDPR (Phase 1).

Design constraints:
  1. All outputs strictly derived from static catalogue — no inference.
  2. All dataclasses are frozen for determinism guarantee.
  3. generated_at carries an ISO8601 UTC timestamp.
  4. ComplianceStatus values are exhaustive — no implicit/unknown states.
  5. EU GDPR (Phase 1) is standalone — NOT UK GDPR (WQ-UNI-225).
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Tuple


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class ComplianceFramework(str, enum.Enum):
    """
    All supported compliance frameworks.

    Phase 1 (implemented in WQ-UNI-351 + WQ-UNI-3084 + WQ-UNI-3208):
      ISO_27001   -- ISO/IEC 27001 Information Security Management
      PCI_DSS     -- Payment Card Industry Data Security Standard
      EU_GDPR     -- EU General Data Protection Regulation (standalone)
      CCPA        -- California Consumer Privacy Act (WQ-UNI-3084)
      SOC_2       -- SOC 2 Trust Services Criteria (WQ-UNI-3208)

    Phase 2 (deferred — extension points only):
      HIPAA       -- US Health Insurance Portability and Accountability Act
      FEDRAMP     -- US Federal Risk and Authorization Management Program
      NIST_CSF    -- NIST Cybersecurity Framework
      CMMC        -- Cybersecurity Maturity Model Certification
      SOC_3       -- SOC 2 Type III (public-facing)
      CSA_STAR    -- Cloud Security Alliance STAR Certification
      NERC_CIP    -- North American Electric Reliability Corporation CIP
      NYDFS       -- New York State Department of Financial Services
    """
    ISO_27001 = "ISO_27001"
    PCI_DSS   = "PCI_DSS"
    EU_GDPR   = "EU_GDPR"
    SOC_2     = "SOC_2"
    HIPAA     = "HIPAA"
    FEDRAMP   = "FEDRAMP"
    NIST_CSF  = "NIST_CSF"
    CCPA      = "CCPA"
    CMMC      = "CMMC"
    SOC_3     = "SOC_3"
    CSA_STAR  = "CSA_STAR"
    NERC_CIP  = "NERC_CIP"
    NYDFS     = "NYDFS"


class ComplianceStatus(str, enum.Enum):
    """
    Compliance status of a control mapping.

    Values:
        compliant       — Control is fully satisfied.
        non_compliant   — Control is not satisfied.
        partial         — Control is partially satisfied.
        not_applicable  — Control does not apply in this context.
        deferred        — Phase 2 framework, not yet implemented.
    """
    compliant      = "compliant"
    non_compliant = "non_compliant"
    partial       = "partial"
    not_applicable = "not_applicable"
    deferred      = "deferred"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FrameworkControlMapping:
    """
    Maps a framework-specific control to the internal control vocabulary.

    Fields:
        framework           -- The ComplianceFramework enum value
        clause_ref          -- Framework-specific clause reference (e.g. "A.9.1.1")
        internal_control_id -- Internal control identifier (framework-agnostic)
        description         -- Human-readable description of the control
        art32_relevance     -- Whether this control maps to GDPR Art 32 (Security of processing)
        status              -- Current ComplianceStatus for this mapping
    """
    framework:           ComplianceFramework
    clause_ref:          str
    internal_control_id: str
    description:         str
    art32_relevance:     bool
    status:              ComplianceStatus

    def to_dict(self) -> dict:
        return {
            "framework":           self.framework.value,
            "clause_ref":         self.clause_ref,
            "internal_control_id": self.internal_control_id,
            "description":         self.description,
            "art32_relevance":     self.art32_relevance,
            "status":              self.status.value,
        }


@dataclass(frozen=True)
class FrameworkControlReport:
    """
    Immutable report containing all control mappings for a requested set of
    compliance frameworks.

    Fields:
        framework    -- The ComplianceFramework this report covers
        mappings     -- Tuple of FrameworkControlMapping records for this framework
        generated_at -- ISO8601 UTC timestamp of report generation
    """
    framework:    ComplianceFramework
    mappings:     Tuple[FrameworkControlMapping, ...]
    generated_at: str

    def to_dict(self) -> dict:
        return {
            "framework":    self.framework.value,
            "mappings":    [m.to_dict() for m in self.mappings],
            "generated_at": self.generated_at,
        }
