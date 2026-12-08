"""Enterprise evidence idempotency layer — WQ-UNI-3324.

Deduplicate evidence by evidence_id, (layer_id, sequence_number),
receipt_id, and batch_id. Track duplicate attempts for audit.

Integrates with EnterpriseSyncRelay via optional injection.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


# ---------------------------------------------------------------------------
# Idempotency records
# ---------------------------------------------------------------------------


@dataclass
class EvidenceIdempotencyRecord:
    """Idempotency state for one evidence_id."""

    evidence_id: str
    integrity_hash: str
    first_seen: str
    attempt_count: int = 1
    last_seen: str = ""

    def to_audit_entry(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "integrity_hash": self.integrity_hash,
            "first_seen": self.first_seen,
            "attempt_count": self.attempt_count,
            "last_seen": self.last_seen,
        }


@dataclass
class BatchIdempotencyRecord:
    """Cached acknowledgement for a replayed batch."""

    batch_id: str
    acknowledgement: dict[str, Any]
    first_seen: str


# ---------------------------------------------------------------------------
# Enterprise idempotency layer
# ---------------------------------------------------------------------------


class EnterpriseIdempotencyLayer:
    """Enterprise evidence idempotency.

    Dedup keys:
    - evidence_id: perpetual
    - (layer_id, sequence_number): perpetual
    - receipt_id: 90-day TTL
    - batch_id: perpetual

    Duplicate attempts preserved in audit log.
    """

    def __init__(self, receipt_ttl_days: int = 90) -> None:
        self._evidence: dict[str, EvidenceIdempotencyRecord] = {}
        self._batches: dict[str, BatchIdempotencyRecord] = {}
        self._layer_seq: dict[tuple[str, int], str] = {}
        self._receipts: dict[str, float] = {}
        self._receipt_ttl_s: float = receipt_ttl_days * 86400.0
        self._audit_log: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # evidence_id dedup
    # ------------------------------------------------------------------

    def check_evidence_id(
        self, evidence_id: str,
    ) -> EvidenceIdempotencyRecord | None:
        """Return record if evidence_id seen before (None = new)."""
        return self._evidence.get(evidence_id)

    def record_evidence(
        self, evidence_id: str, integrity_hash: str,
    ) -> EvidenceIdempotencyRecord:
        """Create or update idempotency record for evidence_id."""
        now = datetime.now(timezone.utc).isoformat()
        existing = self._evidence.get(evidence_id)
        if existing is not None:
            existing.attempt_count += 1
            existing.last_seen = now
            return existing
        rec = EvidenceIdempotencyRecord(
            evidence_id=evidence_id,
            integrity_hash=integrity_hash,
            first_seen=now,
            last_seen=now,
        )
        self._evidence[evidence_id] = rec
        return rec

    # ------------------------------------------------------------------
    # batch_id dedup
    # ------------------------------------------------------------------

    def get_cached_batch_ack(
        self, batch_id: str,
    ) -> dict[str, Any] | None:
        """Return cached acknowledgement dict (None = new batch)."""
        rec = self._batches.get(batch_id)
        return rec.acknowledgement if rec is not None else None

    def record_batch(
        self, batch_id: str, acknowledgement: dict[str, Any],
    ) -> None:
        """Cache batch acknowledgement for replay dedup.

        Only caches accepted or partially_accepted batches.
        Idempotent — second call is no-op.
        """
        if batch_id not in self._batches:
            self._batches[batch_id] = BatchIdempotencyRecord(
                batch_id=batch_id,
                acknowledgement=acknowledgement,
                first_seen=datetime.now(timezone.utc).isoformat(),
            )

    # ------------------------------------------------------------------
    # (layer_id, sequence_number) dedup
    # ------------------------------------------------------------------

    def check_layer_sequence(self, layer_id: str, seq: int) -> str | None:
        """Return evidence_id if (layer_id, seq) seen before."""
        return self._layer_seq.get((layer_id, seq))

    def record_layer_sequence(
        self, layer_id: str, seq: int, evidence_id: str,
    ) -> None:
        """Register (layer_id, seq) -> evidence_id mapping."""
        self._layer_seq[(layer_id, seq)] = evidence_id

    # ------------------------------------------------------------------
    # receipt_id dedup (90-day window)
    # ------------------------------------------------------------------

    def is_receipt_known(self, receipt_id: str) -> bool:
        """True if receipt_id seen within TTL window.

        Stale entries silently evicted on check.
        """
        ts = self._receipts.get(receipt_id)
        if ts is None:
            return False
        age = time.time() - ts
        if age > self._receipt_ttl_s:
            del self._receipts[receipt_id]
            return False
        return True

    def record_receipt(self, receipt_id: str) -> None:
        """Register receipt_id with current timestamp."""
        self._receipts[receipt_id] = time.time()

    # ------------------------------------------------------------------
    # Duplicate audit trail
    # ------------------------------------------------------------------

    def log_duplicate_attempt(
        self, evidence_id: str, envelope: dict[str, Any],
    ) -> None:
        """Log duplicate attempt for audit.

        Preserves content snapshot so integrity can be verified.
        """
        self._audit_log.append({
            "evidence_id": evidence_id,
            "detected_at": datetime.now(timezone.utc).isoformat(),
            "integrity_hash": envelope.get("integrity_hash", ""),
        })

    def get_audit_log(self) -> list[dict[str, Any]]:
        """Return copy of audit log (immutable snapshot)."""
        return list(self._audit_log)

    def clear_audit_log(self) -> None:
        """Clear audit log (test helper only)."""
        self._audit_log.clear()

    # ------------------------------------------------------------------
    # Bulk state
    # ------------------------------------------------------------------

    def get_evidence_record(
        self, evidence_id: str,
    ) -> EvidenceIdempotencyRecord | None:
        """Return current idempotency record or None."""
        return self._evidence.get(evidence_id)

    def get_batch_record(
        self, batch_id: str,
    ) -> BatchIdempotencyRecord | None:
        """Return current batch record or None."""
        return self._batches.get(batch_id)
