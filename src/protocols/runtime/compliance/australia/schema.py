# coding: utf-8
"""
runtime/compliance/australia/schema.py -- WQ-UNI-3066

Australia Regulatory Layer Schema Definitions.

Three regulatory instruments covered:
  1. PRIVACY_ACT — Privacy Act 1988 (Cth) incorporating:
       - 13 Australian Privacy Principles (APPs)
       - Notifiable Data Breaches (NDB) scheme (Part IIIC)
  2. AI_ETHICS — Australia's AI Ethics Principles (stub only for WQ-UNI-3071)
  3. SAFETY_STANDARD — Australia Voluntary AI Safety Standard (2024, DISR) (WQ-UNI-3086)

This module is ADDITIVE — it does NOT modify EU AI Act, UK, LGPD, or Brazil schemas.
All outputs are comparative/compliance overlay only.

Design constraints:
    - All schema types are frozen dataclasses
    - ImmutableEventLog event emission required for all state-changing operations
    - Typed failure modes follow AU_*_FAILURE suffix pattern
    - NDB scheme has a mandatory 30-day OAIC notification window
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple


# ---------------------------------------------------------------------------
# Australia Regulatory Framework Enum
# ---------------------------------------------------------------------------


class AustraliaRegulatoryFramework(str, enum.Enum):
    """
    Enumeration of Australian regulatory frameworks covered by this layer.

    Values:
        PRIVACY_ACT      — Privacy Act 1988 (Cth): APPs + NDB scheme
        AI_ETHICS        — Australia's AI Ethics Principles (WQ-UNI-3071)
        SAFETY_STANDARD  — Australia Voluntary AI Safety Standard (2024, DISR)
    """
    PRIVACY_ACT = "PRIVACY_ACT"
    AI_ETHICS = "AI_ETHICS"  # stub only for WQ-UNI-3071
    SAFETY_STANDARD = "SAFETY_STANDARD"  # WQ-UNI-3086


# ---------------------------------------------------------------------------
# Australia Regulatory Failure Types
# ---------------------------------------------------------------------------

#: Tuple of all Australia-specific failure modes following AU_*_FAILURE suffix pattern
AUSTRALIA_FAILURE_TYPES: tuple[str, ...] = (
    "AU_APP_PRINCIPLE_VIOLATION",
    "AU_NDB_NOTIFICATION_MISSING",
    "AU_NDB_NOTIFICATION_LATE",
    "AU_CROSS_BORDER_DATA_VIOLATION",
    "AU_AI_ETHICS_VIOLATION",
    "AU_SAFETY_STANDARD_VIOLATION",
)


# ---------------------------------------------------------------------------
# Valid status values for APP compliance
# ---------------------------------------------------------------------------

_VALID_APP_PRINCIPLE_STATUSES = frozenset({
    "compliant",
    "non_compliant",
    "partial",
    "not_applicable",
})

_VALID_NDB_STATUSES = frozenset({
    "assessing",
    "notification_due",
    "notified",
    "closed",
})


# ---------------------------------------------------------------------------
# APP Compliance Schema Type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class APPComplianceRecord:
    """
    Australian Privacy Principle (APP) compliance record.

    Covers all 13 APP principles under the Privacy Act 1988 (Cth).

    Fields:
        entity_id:             Entity under assessment
        app_1_status:          Open and transparent management (status)
        app_1_evidence:        Evidence reference(s) for APP 1
        app_2_status:          Anonymity and pseudonymity (status)
        app_2_evidence:        Evidence reference(s) for APP 2
        app_3_status:          Collection of solicited personal information (status)
        app_3_evidence:        Evidence reference(s) for APP 3
        app_4_status:          Dealing with unsolicited personal information (status)
        app_4_evidence:        Evidence reference(s) for APP 4
        app_5_status:          Notification of collection (status)
        app_5_evidence:        Evidence reference(s) for APP 5
        app_6_status:          Use or disclosure of personal information (status)
        app_6_evidence:        Evidence reference(s) for APP 6
        app_7_status:          Direct marketing (status)
        app_7_evidence:        Evidence reference(s) for APP 7
        app_8_status:          Cross-border disclosure of personal information (status)
        app_8_evidence:        Evidence reference(s) for APP 8
        app_8_is_cross_border: True if cross-border data flows are involved (needed for IDA NZ flows)
        app_9_status:          Adoption, use or disclosure of government related identifiers (status)
        app_9_evidence:        Evidence reference(s) for APP 9
        app_10_status:         Quality of personal information (status)
        app_10_evidence:       Evidence reference(s) for APP 10
        app_11_status:         Security of personal information (status)
        app_11_evidence:       Evidence reference(s) for APP 11
        app_12_status:         Access to personal information (status)
        app_12_evidence:       Evidence reference(s) for APP 12
        app_13_status:         Correction of personal information (status)
        app_13_evidence:       Evidence reference(s) for APP 13
        assessed_at:           ISO8601 UTC timestamp of assessment
    """
    entity_id: str
    # APP 1
    app_1_status: str = "not_applicable"
    app_1_evidence: str = ""
    # APP 2
    app_2_status: str = "not_applicable"
    app_2_evidence: str = ""
    # APP 3
    app_3_status: str = "not_applicable"
    app_3_evidence: str = ""
    # APP 4
    app_4_status: str = "not_applicable"
    app_4_evidence: str = ""
    # APP 5
    app_5_status: str = "not_applicable"
    app_5_evidence: str = ""
    # APP 6
    app_6_status: str = "not_applicable"
    app_6_evidence: str = ""
    # APP 7
    app_7_status: str = "not_applicable"
    app_7_evidence: str = ""
    # APP 8 (critical for IDA NZ data flows)
    app_8_status: str = "not_applicable"
    app_8_evidence: str = ""
    app_8_is_cross_border: bool = False
    # APP 9
    app_9_status: str = "not_applicable"
    app_9_evidence: str = ""
    # APP 10
    app_10_status: str = "not_applicable"
    app_10_evidence: str = ""
    # APP 11
    app_11_status: str = "not_applicable"
    app_11_evidence: str = ""
    # APP 12
    app_12_status: str = "not_applicable"
    app_12_evidence: str = ""
    # APP 13
    app_13_status: str = "not_applicable"
    app_13_evidence: str = ""
    # Metadata
    assessed_at: str = ""

    def __post_init__(self) -> None:
        """Validate field invariants."""
        _APP_STATUS_FIELDS = [
            "app_1_status", "app_2_status", "app_3_status", "app_4_status",
            "app_5_status", "app_6_status", "app_7_status", "app_8_status",
            "app_9_status", "app_10_status", "app_11_status", "app_12_status",
            "app_13_status",
        ]
        invalid = []
        for field in _APP_STATUS_FIELDS:
            value = getattr(self, field)
            if value not in _VALID_APP_PRINCIPLE_STATUSES:
                invalid.append(f"{field}='{value}'")
        if invalid:
            raise ValueError(
                f"APP status values must be one of {_VALID_APP_PRINCIPLE_STATUSES}; "
                f"got invalid: {', '.join(invalid)}"
            )


# ---------------------------------------------------------------------------
# NDB Notification Schema Type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NDBNotificationRecord:
    """
    Notifiable Data Breach (NDB) notification record.

    Per Part IIIC of the Privacy Act 1988 (Cth), an entity must notify
    the OAIC and affected individuals as soon as practicable after becoming
    aware of a data breach that is likely to result in serious harm.

    Fields:
        notification_id:            Unique notification identifier
        entity_id:                  Entity that experienced the breach
        breach_description:         Description of the data breach
        data_categories_affected:   Categories of personal information affected
        affected_individuals_estimate: Estimated number of affected individuals
        notification_date:          ISO8601 UTC date of notification to OAIC
        oaic_notification_ref:      OAIC notification reference (if notified)
        status:                     "assessing" | "notification_due" | "notified" | "closed"
    """
    notification_id: str
    entity_id: str
    breach_description: str
    data_categories_affected: Tuple[str, ...]
    affected_individuals_estimate: int
    notification_date: str
    oaic_notification_ref: str
    status: str

    def __post_init__(self) -> None:
        """Validate field invariants."""
        if self.status not in _VALID_NDB_STATUSES:
            raise ValueError(
                f"status must be one of {_VALID_NDB_STATUSES}, got '{self.status}'"
            )

        if self.affected_individuals_estimate < 0:
            raise ValueError(
                f"affected_individuals_estimate must be >= 0, "
                f"got {self.affected_individuals_estimate}"
            )


# ---------------------------------------------------------------------------
# Helper: 30-day OAIC Notification Window
# ---------------------------------------------------------------------------

def is_within_ndb_notification_window(notification_date_iso: str) -> bool:
    """
    Check whether a notification date is within the mandatory 30-day OAIC
    notification window from the current time.

    Per Part IIIC s. 26WH of the Privacy Act, notification must occur
    as soon as practicable.  The OAIC generally expects notification
    within 30 days of becoming aware of the breach.

    Args:
        notification_date_iso: ISO8601 UTC date of notification

    Returns:
        True if notification is within the 30-day window from now.

    Raises:
        ValueError: If notification_date_iso is not a valid ISO8601 string.
    """
    try:
        notification_dt = datetime.fromisoformat(notification_date_iso)
    except (ValueError, TypeError) as exc:
        raise ValueError(
            f"notification_date must be a valid ISO8601 string, "
            f"got '{notification_date_iso}'"
        ) from exc

    if notification_dt.tzinfo is None:
        notification_dt = notification_dt.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)
    deadline = notification_dt + timedelta(days=30)
    return now <= deadline
