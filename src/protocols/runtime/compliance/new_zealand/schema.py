# coding: utf-8
"""
runtime/compliance/new_zealand/schema.py -- WQ-UNI-3079

New Zealand Privacy Act 2020 — Information Privacy Principles (IPPs 1-13) Schema.

The Privacy Act 2020 governs how agencies collect, use, hold, and disclose
personal information in New Zealand. It contains 13 Information Privacy
Principles (IPPs) that form the core of NZ privacy law.

Key differences from Australia's APPs:
  - IPP 2 (Source of personal information) — unique to NZ, no AU equivalent
  - IPP 3 (Collection from subject) — narrower than AU APP 3
  - IPP 12 (Unique identifiers) — unique to NZ government identifiers
  - IPP 13 (Information not to be used for certain purposes) — unique restriction

This module is ADDITIVE — it does NOT modify EU AI Act, UK, Australia, or other schemas.
All outputs are comparative/compliance overlay only.

Design constraints:
    - All schema types are frozen dataclasses
    - ImmutableEventLog event emission required for all state-changing operations
    - Status values follow the same pattern as AU APP compliance
    - NZ-specific failure modes use NZ_*_FAILURE suffix pattern
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Optional, Tuple


# ---------------------------------------------------------------------------
# NZ Privacy Framework Enum
# ---------------------------------------------------------------------------


class NZPrivacyFramework(str, enum.Enum):
    """
    Enumeration of New Zealand privacy frameworks covered by this layer.

    Values:
        NZ_PRIVACY_ACT — Privacy Act 2020: Information Privacy Principles (IPPs 1-13)
    """
    NZ_PRIVACY_ACT = "NZ_PRIVACY_ACT"


# ---------------------------------------------------------------------------
# NZ Regulatory Failure Types
# ---------------------------------------------------------------------------

#: Tuple of all NZ-specific failure modes following NZ_*_FAILURE suffix pattern
NZ_FAILURE_TYPES: tuple[str, ...] = (
    "NZ_IPP_PRINCIPLE_VIOLATION",
    "NZ_IPP_NOT_ASSESSED",
    "NZ_CROSS_BORDER_DATA_VIOLATION",
    "NZ_UNIQUE_IDENTIFIER_VIOLATION",
    "NZ_PURPOSE_RESTRICTION_VIOLATION",
)


# ---------------------------------------------------------------------------
# Valid status values for IPP compliance
# ---------------------------------------------------------------------------

_VALID_IPP_PRINCIPLE_STATUSES = frozenset({
    "compliant",
    "non_compliant",
    "partial",
    "not_applicable",
})


# ---------------------------------------------------------------------------
# IPP Compliance Record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IPPComplianceRecord:
    """
    Information Privacy Principle (IPP) compliance record.

    Covers all 13 IPPs under the Privacy Act 2020.

    Fields:
        entity_id:              Entity under assessment

        IPP 1 — Purpose of collection of personal information
        IPP 2 — Source of personal information
        IPP 3 — Collection of information from subject
        IPP 4 — Manner of collection of personal information
        IPP 5 — Storage and security of personal information
        IPP 6 — Access to personal information
        IPP 7 — Correction of personal information
        IPP 8 — Accuracy of personal information to be checked before use
        IPP 9 — Retention of personal information
        IPP 10 — Use of personal information
        IPP 11 — Disclosure of personal information
        IPP 12 — Unique identifiers
        IPP 13 — Information not to be used for certain purposes

        assessed_at:            ISO8601 UTC timestamp of assessment
    """
    entity_id: str
    # IPP 1 — Purpose of collection
    ipp_1_status: str = "not_applicable"
    ipp_1_evidence: str = ""
    # IPP 2 — Source of personal information
    ipp_2_status: str = "not_applicable"
    ipp_2_evidence: str = ""
    # IPP 3 — Collection from subject
    ipp_3_status: str = "not_applicable"
    ipp_3_evidence: str = ""
    # IPP 4 — Manner of collection
    ipp_4_status: str = "not_applicable"
    ipp_4_evidence: str = ""
    # IPP 5 — Storage and security
    ipp_5_status: str = "not_applicable"
    ipp_5_evidence: str = ""
    # IPP 6 — Access to personal information
    ipp_6_status: str = "not_applicable"
    ipp_6_evidence: str = ""
    # IPP 7 — Correction of personal information
    ipp_7_status: str = "not_applicable"
    ipp_7_evidence: str = ""
    # IPP 8 — Accuracy before use
    ipp_8_status: str = "not_applicable"
    ipp_8_evidence: str = ""
    # IPP 9 — Retention of personal information
    ipp_9_status: str = "not_applicable"
    ipp_9_evidence: str = ""
    # IPP 10 — Use of personal information
    ipp_10_status: str = "not_applicable"
    ipp_10_evidence: str = ""
    # IPP 11 — Disclosure of personal information
    ipp_11_status: str = "not_applicable"
    ipp_11_evidence: str = ""
    # IPP 12 — Unique identifiers
    ipp_12_status: str = "not_applicable"
    ipp_12_evidence: str = ""
    # IPP 13 — Not to be used for certain purposes
    ipp_13_status: str = "not_applicable"
    ipp_13_evidence: str = ""
    # Metadata
    assessed_at: str = ""

    def __post_init__(self) -> None:
        """Validate field invariants."""
        _IPP_STATUS_FIELDS = [
            "ipp_1_status", "ipp_2_status", "ipp_3_status", "ipp_4_status",
            "ipp_5_status", "ipp_6_status", "ipp_7_status", "ipp_8_status",
            "ipp_9_status", "ipp_10_status", "ipp_11_status", "ipp_12_status",
            "ipp_13_status",
        ]
        invalid = []
        for field in _IPP_STATUS_FIELDS:
            value = getattr(self, field)
            if value not in _VALID_IPP_PRINCIPLE_STATUSES:
                invalid.append(f"{field}='{value}'")
        if invalid:
            raise ValueError(
                f"IPP status values must be one of {_VALID_IPP_PRINCIPLE_STATUSES}; "
                f"got invalid: {', '.join(invalid)}"
            )


# ---------------------------------------------------------------------------
# IPP Assessment Result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IPPAssessmentResult:
    """
    Overall IPP assessment result for an entity.

    Aggregates per-principle assessments into a single compliance posture score.

    Fields:
        entity_id:              Entity under assessment
        ipp_compliance:         The full IPPComplianceRecord
        total_principles:       Total IPPs assessed (max 13)
        compliant_count:        Number of principles rated compliant
        non_compliant_count:    Number of principles rated non_compliant
        partial_count:          Number of principles rated partial
        not_applicable_count:   Number of principles rated not_applicable
        overall_status:         "compliant" | "non_compliant" | "partial"
        assessed_at:            ISO8601 UTC timestamp
    """
    entity_id: str
    ipp_compliance: IPPComplianceRecord
    total_principles: int
    compliant_count: int
    non_compliant_count: int
    partial_count: int
    not_applicable_count: int
    overall_status: str
    assessed_at: str

    def __post_init__(self) -> None:
        """Validate field invariants."""
        if self.total_principles < 0 or self.total_principles > 13:
            raise ValueError(
                f"total_principles must be between 0 and 13, got {self.total_principles}"
            )
        _valid_overall = frozenset({"compliant", "non_compliant", "partial"})
        if self.overall_status not in _valid_overall:
            raise ValueError(
                f"overall_status must be one of {_valid_overall}, "
                f"got '{self.overall_status}'"
            )


# ---------------------------------------------------------------------------
# IPP Principle Metadata
# ---------------------------------------------------------------------------

#: Descriptive labels for each IPP
IPP_PRINCIPLE_LABELS: dict[int, str] = {
    1: "Purpose of collection of personal information",
    2: "Source of personal information",
    3: "Collection of information from subject",
    4: "Manner of collection of personal information",
    5: "Storage and security of personal information",
    6: "Access to personal information",
    7: "Correction of personal information",
    8: "Accuracy of personal information to be checked before use",
    9: "Retention of personal information",
    10: "Use of personal information",
    11: "Disclosure of personal information",
    12: "Unique identifiers",
    13: "Information not to be used for certain purposes",
}
