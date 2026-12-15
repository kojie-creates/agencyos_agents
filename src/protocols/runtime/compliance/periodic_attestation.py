"""
WQ-UNI-3539 — Continuous Compliance Attestation.

Produces signed, verifiable attestations for compliance windows.
SHA-256 content hash + signature provides tamper evidence.

Design:
    - AttestationAssertion / AttestationRecord: Frozen dataclasses.
    - PeriodicAttestation: generate → sign → verify → export.
    - Stateless: each attestation is a snapshot of a time window.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class AttestationAssertion:
    assertion_id: str
    framework: str
    claim: str
    evidence_count: int
    verified: bool

    def to_dict(self) -> dict:
        return {
            "assertion_id": self.assertion_id,
            "framework": self.framework,
            "claim": self.claim,
            "evidence_count": self.evidence_count,
            "verified": self.verified,
        }


@dataclass(frozen=True)
class AttestationRecord:
    attestation_id: str
    window_start: str
    window_end: str
    generated_at: str
    status: str
    violation_count: int
    decision_artifact_ids: tuple[str, ...]
    framework_ids: tuple[str, ...]
    assertions: tuple[AttestationAssertion, ...]
    content_hash: str
    signature: str

    def __post_init__(self):
        allowed_statuses = {"compliant", "non_compliant", "unknown"}
        if self.status not in allowed_statuses:
            raise ValueError(
                f"status must be one of {allowed_statuses}, got {self.status!r}"
            )

    def to_dict(self, include_signature: bool = True) -> dict:
        d: dict = {
            "attestation_id": self.attestation_id,
            "window_start": self.window_start,
            "window_end": self.window_end,
            "generated_at": self.generated_at,
            "status": self.status,
            "violation_count": self.violation_count,
            "decision_artifact_ids": list(self.decision_artifact_ids),
            "framework_ids": list(self.framework_ids),
            "assertions": [a.to_dict() for a in self.assertions],
            "content_hash": self.content_hash,
        }
        if include_signature:
            d["signature"] = self.signature
        return d


class PeriodicAttestation:
    """Generate, sign, and verify periodic compliance attestations."""

    def __init__(self, signing_key: str):
        if not signing_key:
            raise ValueError("signing_key must not be empty")
        self._signing_key = signing_key

    @staticmethod
    def compute_content_hash(record_dict: dict) -> str:
        canonical = json.dumps(record_dict, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def compute_signature(content_hash: str, signing_key: str) -> str:
        combined = content_hash + signing_key
        return hashlib.sha256(combined.encode("utf-8")).hexdigest()

    def generate_attestation(
        self,
        window_start: str,
        window_end: str,
        violations: list[dict] | None = None,
        decision_artifact_ids: list[str] | None = None,
        framework_ids: list[str] | None = None,
    ) -> AttestationRecord:
        violations = violations or []
        decision_artifact_ids = decision_artifact_ids or []
        framework_ids = framework_ids or []

        generated_at = datetime.now(timezone.utc).isoformat()
        attestation_id = str(uuid.uuid4())
        violation_count = len(violations)

        if violation_count == 0 and framework_ids:
            status = "compliant"
        elif violation_count > 0 and framework_ids:
            status = "non_compliant"
        else:
            status = "unknown"

        assertions: list[AttestationAssertion] = []
        for fid in framework_ids:
            framework_violations = [v for v in violations if v.get("framework") == fid]
            f_count = len(framework_violations)
            assertions.append(AttestationAssertion(
                assertion_id=str(uuid.uuid4()),
                framework=fid,
                claim=f"No violations detected for {fid}" if f_count == 0
                      else f"{f_count} violation(s) detected for {fid}",
                evidence_count=f_count,
                verified=f_count == 0,
            ))

        content_dict = {
            "attestation_id": attestation_id,
            "window_start": window_start,
            "window_end": window_end,
            "generated_at": generated_at,
            "status": status,
            "violation_count": violation_count,
            "decision_artifact_ids": sorted(decision_artifact_ids),
            "framework_ids": sorted(framework_ids),
            "assertions": [a.to_dict() for a in assertions],
        }

        content_hash = self.compute_content_hash(content_dict)
        signature = self.compute_signature(content_hash, self._signing_key)

        return AttestationRecord(
            attestation_id=attestation_id,
            window_start=window_start,
            window_end=window_end,
            generated_at=generated_at,
            status=status,
            violation_count=violation_count,
            decision_artifact_ids=tuple(sorted(decision_artifact_ids)),
            framework_ids=tuple(sorted(framework_ids)),
            assertions=tuple(assertions),
            content_hash=content_hash,
            signature=signature,
        )

    def verify_attestation(self, record: AttestationRecord) -> bool:
        content_dict = {
            "attestation_id": record.attestation_id,
            "window_start": record.window_start,
            "window_end": record.window_end,
            "generated_at": record.generated_at,
            "status": record.status,
            "violation_count": record.violation_count,
            "decision_artifact_ids": sorted(record.decision_artifact_ids),
            "framework_ids": sorted(record.framework_ids),
            "assertions": [a.to_dict() for a in record.assertions],
        }
        expected_hash = self.compute_content_hash(content_dict)
        if expected_hash != record.content_hash:
            return False

        expected_signature = self.compute_signature(record.content_hash, self._signing_key)
        return expected_signature == record.signature

    def export_attestation(self, record: AttestationRecord) -> str:
        d = record.to_dict(include_signature=True)
        return json.dumps(d, sort_keys=True, ensure_ascii=False, indent=2)
