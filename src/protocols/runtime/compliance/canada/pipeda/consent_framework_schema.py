# WQ-UNI-390
"""
runtime/compliance/canada/pipeda/consent_framework_schema.py -- WQ-UNI-390

PIPEDA Consent Framework — Schema Definitions.

PIPEDA Schedule 1(3) consent principles: consent is required for collection,
use, and disclosure of personal information. Consent must be meaningful and
appropriate to the sensitivity of the information.

Immutability rule: PIPEDA consent records are immutable. Withdrawals create
new records — existing consent records are never mutated.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)
    - Consent records are immutable — withdrawals create new records

Regulatory basis:
    - PIPEDA (Personal Information Protection and Electronic Documents Act)
    - Schedule 1(3): Consent
    - In force since 2000, amended 2015
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Consent Form
# ---------------------------------------------------------------------------

class PIPEDAConsentForm(str, Enum):
    """
    PIPEDA consent form types.

    Values:
        EXPLICIT   — Express, opt-in consent
        IMPLICIT   — Implied consent (e.g., by using a service)
        WITHDRAWN  — Consent has been withdrawn (new record, not mutation)
    """
    EXPLICIT = "explicit"
    IMPLICIT = "implicit"
    WITHDRAWN = "withdrawn"


# ---------------------------------------------------------------------------
# Consent Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PIPEDAConsentRecord:
    """
    Immutable PIPEDA consent record.

    PIPEDA consent records are IMMUTABLE. When consent is withdrawn,
    a new record is created with consent_form=WITHDRAWN. The original
    record is preserved unchanged.

    Fields:
        consent_id:           Unique identifier for this consent record.
        data_subject_id:       Identifier of the data subject.
        purposes:             Tuple of stated purposes for data processing.
        consent_given_at:     ISO8601 UTC timestamp when consent was given.
        consent_withdrawn_at: ISO8601 UTC timestamp when consent was withdrawn,
                              or None if consent is still active.
        consent_form:         PIPEDAConsentForm: explicit, implicit, or withdrawn.
        basis:                Regulatory basis for consent (PIPEDA Schedule 1(1)).

    Admissibility rules:
        - consent_id is required and unique
        - consent_given_at must be ISO8601 UTC
        - consent_withdrawn_at is None for active consent records
        - consent_withdrawn_at is not None for withdrawn records
        - consent_withdrawn_at > consent_given_at (withdrawal must be after giving)
    """
    consent_id: str
    data_subject_id: str
    purposes: tuple[str, ...]
    consent_given_at: str
    consent_withdrawn_at: Optional[str]
    consent_form: PIPEDAConsentForm
    basis: str = "PIPEDA Schedule 1(3)"

    def __post_init__(self) -> None:
        if self.consent_withdrawn_at is not None:
            if self.consent_withdrawn_at <= self.consent_given_at:
                raise ValueError(
                    "consent_withdrawn_at must be after consent_given_at"
                )
            if self.consent_form != PIPEDAConsentForm.WITHDRAWN:
                raise ValueError(
                    "consent_form must be WITHDRAWN when consent_withdrawn_at is set"
                )

    @property
    def is_active(self) -> bool:
        """True if consent is currently active (not withdrawn)."""
        return self.consent_withdrawn_at is None

    def to_dict(self) -> dict:
        return {
            "consent_id": self.consent_id,
            "data_subject_id": self.data_subject_id,
            "purposes": list(self.purposes),
            "consent_given_at": self.consent_given_at,
            "consent_withdrawn_at": self.consent_withdrawn_at,
            "consent_form": self.consent_form.value,
            "basis": self.basis,
            "is_active": self.is_active,
        }


# ---------------------------------------------------------------------------
# Consent Confirmation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PIPEDAConsentConfirmation:
    """
    Immutable record of a consent confirmation.

    Fields:
        consent_id:     The consent_id from the recorded consent.
        confirmed:      True if consent was successfully recorded.
        recorded_at:     ISO8601 UTC timestamp of recording.
        consent_record: The PIPEDAConsentRecord that was recorded.

    Admissibility rules:
        - recorded_at must be ISO8601 UTC
        - confirmed=True implies consent_record is not None
    """
    consent_id: str
    confirmed: bool
    recorded_at: str
    consent_record: Optional[PIPEDAConsentRecord]

    def to_dict(self) -> dict:
        return {
            "consent_id": self.consent_id,
            "confirmed": self.confirmed,
            "recorded_at": self.recorded_at,
            "consent_record": (
                self.consent_record.to_dict() if self.consent_record else None
            ),
        }


# ---------------------------------------------------------------------------
# Consent Withdrawal
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PIPEDAConsentWithdrawal:
    """
    Immutable record of a consent withdrawal.

    Note: PIPEDA consent records are immutable. Withdrawal creates a NEW
    record with consent_form=WITHDRAWN. The original record is preserved.

    Fields:
        original_consent_id:  The consent_id of the original active consent.
        withdrawal_id:        Unique identifier for this withdrawal event.
        withdrawn_at:         ISO8601 UTC timestamp of withdrawal.
        new_record:          The new PIPEDAConsentRecord with WITHDRAWN status.

    Admissibility rules:
        - withdrawn_at must be ISO8601 UTC
        - new_record.consent_form must be WITHDRAWN
        - withdrawal creates a new record — original is preserved unchanged
    """
    original_consent_id: str
    withdrawal_id: str
    withdrawn_at: str
    new_record: PIPEDAConsentRecord

    def to_dict(self) -> dict:
        return {
            "original_consent_id": self.original_consent_id,
            "withdrawal_id": self.withdrawal_id,
            "withdrawn_at": self.withdrawn_at,
            "new_record": self.new_record.to_dict(),
        }
