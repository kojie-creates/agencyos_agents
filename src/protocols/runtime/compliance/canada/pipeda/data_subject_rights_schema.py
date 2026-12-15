# WQ-UNI-390
"""
runtime/compliance/canada/pipeda/data_subject_rights_schema.py -- WQ-UNI-390

PIPEDA Data Subject Rights — Schema Definitions.

PIPEDA Schedule 1(9) Individual Access: individuals have the right to access
their personal information and challenge its accuracy.
PIPEDA Schedule 1(10) Challenging Compliance: individuals have the right to
challenge compliance with PIPEDA.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - PIPEDA (Personal Information Protection and Electronic Documents Act)
    - Schedule 1(9): Individual Access
    - Schedule 1(10): Challenging Compliance
    - In force since 2000, amended 2015
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# DSAR Status
# ---------------------------------------------------------------------------

class PIPEDADSARStatus(str, Enum):
    """
    Status of a PIPEDA Data Subject Access Request (DSAR).

    Values:
        PENDING    — Request received, not yet fulfilled
        FULFILLED  — Request fulfilled in full
        PARTIAL    — Request partially fulfilled (some data not provided)
        DENIED     — Request denied (basis required)
    """
    PENDING = "pending"
    FULFILLED = "fulfilled"
    PARTIAL = "partial"
    DENIED = "denied"


# ---------------------------------------------------------------------------
# Data Subject Access Request
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PIPEDADataSubjectAccessRequest:
    """
    Immutable record of a PIPEDA Data Subject Access Request (DSAR).

    Fields:
        dsar_id:       Unique identifier for this DSAR.
        requestor_id:  Identifier of the data subject making the request.
        filed_at:     ISO8601 UTC timestamp when request was filed.
        fulfilled_at:  ISO8601 UTC timestamp when request was fulfilled, or None.
        scope:         Tuple of specific data categories requested.
        status:        PIPEDADSARStatus current status.
        denial_basis:  Basis for denial if status=DENIED, else None.

    Admissibility rules:
        - filed_at must be ISO8601 UTC
        - fulfilled_at is not None when status is FULFILLED or PARTIAL
        - denial_basis is required when status=DENIED
    """
    dsar_id: str
    requestor_id: str
    filed_at: str
    fulfilled_at: Optional[str]
    scope: tuple[str, ...]
    status: PIPEDADSARStatus
    denial_basis: Optional[str]

    def __post_init__(self) -> None:
        if self.status == PIPEDADSARStatus.DENIED and self.denial_basis is None:
            raise ValueError(
                "denial_basis is required when status=DENIED"
            )
        if self.status in (PIPEDADSARStatus.FULFILLED, PIPEDADSARStatus.PARTIAL):
            if self.fulfilled_at is None:
                raise ValueError(
                    "fulfilled_at is required when status is FULFILLED or PARTIAL"
                )

    def to_dict(self) -> dict:
        return {
            "dsar_id": self.dsar_id,
            "requestor_id": self.requestor_id,
            "filed_at": self.filed_at,
            "fulfilled_at": self.fulfilled_at,
            "scope": list(self.scope),
            "status": self.status.value,
            "denial_basis": self.denial_basis,
        }


# ---------------------------------------------------------------------------
# Fulfillment Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PIPEDAFulfillmentResult:
    """
    Immutable record of a DSAR fulfillment.

    Fields:
        dsar_id:        The dsar_id from the original request.
        fulfilled:      True if fulfillment was successful.
        fulfilled_at:   ISO8601 UTC timestamp of fulfillment.
        data_provided:  Tuple of data categories provided.
        partial_basis:  Basis for partial fulfillment if scope was limited.

    Admissibility rules:
        - fulfilled_at must be ISO8601 UTC
        - data_provided is non-empty when fulfilled=True
    """
    dsar_id: str
    fulfilled: bool
    fulfilled_at: str
    data_provided: tuple[str, ...]
    partial_basis: Optional[str]

    def to_dict(self) -> dict:
        return {
            "dsar_id": self.dsar_id,
            "fulfilled": self.fulfilled,
            "fulfilled_at": self.fulfilled_at,
            "data_provided": list(self.data_provided),
            "partial_basis": self.partial_basis,
        }


# ---------------------------------------------------------------------------
# Denial Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PIPEDADenialRecord:
    """
    Immutable record of a DSAR denial.

    Fields:
        dsar_id:        The dsar_id from the denied request.
        denied_at:      ISO8601 UTC timestamp of denial.
        denial_basis:   Regulatory basis for denial (PIPEDA exceptions).

    Admissibility rules:
        - denial_basis is required and must cite a valid PIPEDA exception
        - denied_at must be ISO8601 UTC
    """
    dsar_id: str
    denied_at: str
    denial_basis: str

    def to_dict(self) -> dict:
        return {
            "dsar_id": self.dsar_id,
            "denied_at": self.denial_at,
            "denial_basis": self.denial_basis,
        }
