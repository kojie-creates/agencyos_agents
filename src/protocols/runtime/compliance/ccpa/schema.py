"""
WQ-UNI-3084 -- CCPA Schema.

Defines enums and frozen dataclasses for the CCPA compliance module.

CCPA consumer rights per California Civil Code 1798.100 - 1798.199.100.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Dict, Optional, Tuple


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class CCPARight(str, enum.Enum):
    """The six CCPA consumer rights."""

    RIGHT_TO_KNOW               = "right_to_know"
    RIGHT_TO_DELETE             = "right_to_delete"
    RIGHT_TO_OPT_OUT            = "right_to_opt_out"
    RIGHT_TO_CORRECT            = "right_to_correct"
    RIGHT_TO_LIMIT_USE          = "right_to_limit_use"
    RIGHT_TO_NON_DISCRIMINATION = "right_to_non_discrimination"


class CCPAComplianceStatus(str, enum.Enum):
    """Compliance status for a CCPA right assessment."""

    compliant      = "compliant"
    non_compliant  = "non_compliant"
    partial        = "partial"
    not_applicable = "not_applicable"


class CCPAVerificationMethod(str, enum.Enum):
    """How a consumer request was verified."""

    ACCOUNT_VERIFIED        = "account_verified"
    TWO_FACTOR_AUTH         = "two_factor_auth"
    DOCUMENT_VERIFICATION   = "document_verification"
    COMMERCIAL_RELATIONSHIP = "commercial_relationship"
    NOT_VERIFIED            = "not_verified"


class SensitivePICategory(str, enum.Enum):
    """Sensitive PI categories per 1798.140(ae)."""

    SSN              = "ssn"
    DRIVERS_LICENSE  = "drivers_license"
    FINANCIAL_ACCOUNT = "financial_account"
    GEOLOCATION      = "geolocation"
    RACE_ETHNICITY   = "race_ethnicity"
    HEALTH           = "health"
    SEX_LIFE         = "sex_life"
    GENETIC_DATA     = "genetic_data"
    BIOMETRIC_DATA   = "biometric_data"


# ---------------------------------------------------------------------------
# Frozen Dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CCPARequest:
    """
    A consumer request under CCPA.

    Fields:
        request_id:           Unique request identifier
        right:                The CCPARight being exercised
        consumer_id:          Pseudonymized consumer identifier
        verification_method:  How identity was verified
        requested_at:         ISO8601 UTC timestamp
        sla_deadline:         ISO8601 UTC deadline (45 days default, 90 day extension)
        extension_applied:    Whether the 45-day extension was invoked
        status:               One of: received, verified, in_progress, completed, denied, expired
        denial_reason:        If denied, the exception ground
    """

    request_id: str
    right: CCPARight
    consumer_id: str
    verification_method: CCPAVerificationMethod
    requested_at: str
    sla_deadline: str
    extension_applied: bool = False
    status: str = "received"
    denial_reason: Optional[str] = None


@dataclass(frozen=True)
class CCPAComplianceRecord:
    """
    Compliance record for a CCPA right.

    Fields:
        entity_id:         Entity under assessment
        right:             The CCPARight
        status:            CCPAComplianceStatus
        evidence_ref:      Reference to supporting evidence
        assessed_at:       ISO8601 UTC timestamp
        gdpr_cross_ref:    Optional reference to analogous GDPR article
        sensitive_categories: Tuple of SensitivePICategory if right=right_to_limit_use
    """

    entity_id: str
    right: CCPARight
    status: CCPAComplianceStatus
    evidence_ref: str
    assessed_at: str
    gdpr_cross_ref: Optional[str] = None
    sensitive_categories: Tuple[SensitivePICategory, ...] = ()


@dataclass(frozen=True)
class CCPAOptOutSignal:
    """
    Record of an opt-out preference signal (GPC, browser, or API).

    Fields:
        signal_type:   "global_privacy_control" | "browser_setting" | "api_request"
        consumer_id:   Pseudonymized consumer identifier
        received_at:   ISO8601 UTC timestamp
        signal_source: User agent string or API origin
        honored:       True if the opt-out was applied
        opt_out_date:  ISO8601 UTC date opt-out took effect
    """

    signal_type: str
    consumer_id: str
    received_at: str
    signal_source: str
    honored: bool = False
    opt_out_date: Optional[str] = None


@dataclass(frozen=True)
class CCPAAssessmentResult:
    """
    Aggregate CCPA compliance assessment result.

    Fields:
        entity_id:          Entity under assessment
        rights:             Tuple of CCPAComplianceRecord, one per assessed right
        overall_status:     "compliant" | "non_compliant" | "partial"
        assessed_at:        ISO8601 UTC timestamp
        gdpr_overlap_summary: Dict[str, str] mapping right names to GDPR cross-refs
    """

    entity_id: str
    rights: Tuple[CCPAComplianceRecord, ...]
    overall_status: str
    assessed_at: str
    gdpr_overlap_summary: Dict[str, str]


# ---------------------------------------------------------------------------
# Failure Mode Strings
# ---------------------------------------------------------------------------

CCPA_FAILURE_TYPES: Tuple[str, ...] = (
    "CCPA_RIGHT_TO_KNOW_VIOLATION",
    "CCPA_RIGHT_TO_DELETE_VIOLATION",
    "CCPA_RIGHT_TO_OPT_OUT_VIOLATION",
    "CCPA_RIGHT_TO_CORRECT_VIOLATION",
    "CCPA_RIGHT_TO_LIMIT_USE_VIOLATION",
    "CCPA_RIGHT_TO_NON_DISCRIMINATION_VIOLATION",
    "CCPA_VERIFICATION_FAILURE",
    "CCPA_SLA_MISSED",
)


# ---------------------------------------------------------------------------
# GDPR Cross-Reference Static Map
# ---------------------------------------------------------------------------

GDPR_CROSS_REFERENCE_MAP: Dict[CCPARight, Optional[str]] = {
    CCPARight.RIGHT_TO_KNOW: "GDPR Art 15 (Right of Access)",
    CCPARight.RIGHT_TO_DELETE: "GDPR Art 17 (Right to Erasure)",
    CCPARight.RIGHT_TO_OPT_OUT: None,  # No direct GDPR equivalent
    CCPARight.RIGHT_TO_CORRECT: "GDPR Art 16 (Right to Rectification)",
    CCPARight.RIGHT_TO_LIMIT_USE: "GDPR Art 9 (Special Categories) / Art 18 (Restriction)",
    CCPARight.RIGHT_TO_NON_DISCRIMINATION: "GDPR Art 22 (Automated Decisions) — partial overlap",
}


def get_gdpr_cross_reference(right: CCPARight) -> Optional[str]:
    """
    Return the GDPR cross-reference string for a CCPA right.

    Args:
        right: The CCPARight to look up.

    Returns:
        GDPR article reference string, or None if no direct analog.
    """
    return GDPR_CROSS_REFERENCE_MAP.get(right)
