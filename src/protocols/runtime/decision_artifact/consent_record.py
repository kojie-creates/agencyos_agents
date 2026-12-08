"""
Decision consent record companion.

Frozen consent posture record associated with a governance decision. This is a
product-level normalization layer over framework-specific consent models.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class ConsentStatus(str, Enum):
    """Consent or lawful-basis posture for a governed action."""

    valid = "valid"
    withdrawn = "withdrawn"
    expired = "expired"
    missing = "missing"
    not_required = "not_required"
    unknown = "unknown"


class ConsentForm(str, Enum):
    """Normalized consent form."""

    explicit = "explicit"
    implicit = "implicit"
    withdrawn = "withdrawn"
    lawful_basis = "lawful_basis"
    not_required = "not_required"
    unknown = "unknown"


@dataclass(frozen=True)
class ConsentRecord:
    """Consent posture bound to one decision_id."""

    decision_id: str
    consent_id: str
    subject_id_hash: str
    scope: str
    consent_status: ConsentStatus
    consent_form: ConsentForm
    framework: str
    authority_basis: str
    evidence_hash: str
    granted_at: str
    withdrawn_at: Optional[str]
    created_at: str
    updated_at: str
    lawful_basis: Optional[str] = None
    notes: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.decision_id:
            raise ValueError("decision_id must be non-empty")
        if not self.consent_id:
            raise ValueError("consent_id must be non-empty")
        if not self.scope:
            raise ValueError("scope must be non-empty")
        if self.consent_status == ConsentStatus.valid and not self.evidence_hash:
            raise ValueError("valid consent records require evidence_hash")
        if self.consent_status == ConsentStatus.withdrawn and not self.withdrawn_at:
            raise ValueError("withdrawn consent records require withdrawn_at")

    def to_dict(self) -> dict:
        return {
            "decision_id": self.decision_id,
            "consent_id": self.consent_id,
            "subject_id_hash": self.subject_id_hash,
            "scope": self.scope,
            "consent_status": self.consent_status.value,
            "consent_form": self.consent_form.value,
            "framework": self.framework,
            "authority_basis": self.authority_basis,
            "evidence_hash": self.evidence_hash,
            "granted_at": self.granted_at,
            "withdrawn_at": self.withdrawn_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "lawful_basis": self.lawful_basis,
            "notes": self.notes,
        }

    def for_export(self) -> dict:
        d = self.to_dict()
        d["consent_content_hash"] = compute_consent_content_hash(self.to_dict())
        return d


def generate_consent_record(
    decision_id: str,
    consent_id: str,
    subject_id_hash: str,
    scope: str,
    consent_status: ConsentStatus,
    consent_form: ConsentForm,
    framework: str,
    authority_basis: str,
    evidence_hash: str,
    granted_at: str,
    withdrawn_at: Optional[str] = None,
    lawful_basis: Optional[str] = None,
    notes: Optional[str] = None,
) -> ConsentRecord:
    now = datetime.now(timezone.utc).isoformat()
    return ConsentRecord(
        decision_id=decision_id,
        consent_id=consent_id,
        subject_id_hash=subject_id_hash,
        scope=scope,
        consent_status=consent_status,
        consent_form=consent_form,
        framework=framework,
        authority_basis=authority_basis,
        evidence_hash=evidence_hash,
        granted_at=granted_at,
        withdrawn_at=withdrawn_at,
        created_at=now,
        updated_at=now,
        lawful_basis=lawful_basis,
        notes=notes,
    )


def compute_consent_content_hash(record_dict: dict) -> str:
    canonical = json.dumps(record_dict, sort_keys=True, ensure_ascii=True).encode(
        "utf-8"
    )
    return hashlib.sha256(canonical).hexdigest()
