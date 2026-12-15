"""
Decision truth record companion.

Frozen companion record for evidence truth posture associated with a governance
decision. This module intentionally does not modify CanonicalDecisionArtifact.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class TruthStatus(str, Enum):
    """Truth posture for a decision-facing evidence set."""

    verified = "verified"
    unverified = "unverified"
    conflicting = "conflicting"
    missing = "missing"
    unknown = "unknown"


class EvidenceStatus(str, Enum):
    """Evidence completeness and validity state."""

    present = "present"
    partial = "partial"
    stale = "stale"
    invalid = "invalid"
    missing = "missing"
    unknown = "unknown"


@dataclass(frozen=True)
class TruthRecord:
    """
    Truth posture bound to one decision_id.

    source_refs and evidence_hashes are tuples to keep the record immutable and
    stable for export hashing.
    """

    decision_id: str
    truth_status: TruthStatus
    evidence_status: EvidenceStatus
    verification_status: str
    contradiction_status: str
    source_refs: tuple[str, ...]
    evidence_hashes: tuple[str, ...]
    created_at: str
    updated_at: str
    notes: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.decision_id:
            raise ValueError("decision_id must be non-empty")
        if self.truth_status == TruthStatus.verified and not self.evidence_hashes:
            raise ValueError("verified truth records require evidence_hashes")

    def to_dict(self) -> dict:
        return {
            "decision_id": self.decision_id,
            "truth_status": self.truth_status.value,
            "evidence_status": self.evidence_status.value,
            "verification_status": self.verification_status,
            "contradiction_status": self.contradiction_status,
            "source_refs": list(self.source_refs),
            "evidence_hashes": list(self.evidence_hashes),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "notes": self.notes,
        }

    def for_export(self) -> dict:
        d = self.to_dict()
        d["truth_content_hash"] = compute_truth_content_hash(self.to_dict())
        return d


def generate_truth_record(
    decision_id: str,
    truth_status: TruthStatus,
    evidence_status: EvidenceStatus,
    verification_status: str = "not_checked",
    contradiction_status: str = "unknown",
    source_refs: tuple[str, ...] = (),
    evidence_hashes: tuple[str, ...] = (),
    notes: Optional[str] = None,
) -> TruthRecord:
    now = datetime.now(timezone.utc).isoformat()
    return TruthRecord(
        decision_id=decision_id,
        truth_status=truth_status,
        evidence_status=evidence_status,
        verification_status=verification_status,
        contradiction_status=contradiction_status,
        source_refs=source_refs,
        evidence_hashes=evidence_hashes,
        created_at=now,
        updated_at=now,
        notes=notes,
    )


def compute_truth_content_hash(record_dict: dict) -> str:
    canonical = json.dumps(record_dict, sort_keys=True, ensure_ascii=True).encode(
        "utf-8"
    )
    return hashlib.sha256(canonical).hexdigest()
