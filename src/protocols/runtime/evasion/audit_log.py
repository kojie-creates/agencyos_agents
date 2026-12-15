"""
Hash-chained tamper-evident audit log for evasion events (WQ-UNI-3541).

Each record carries a prior_chain_hash (SHA-256 of the previous record's
canonical bytes). Genesis hash = "0"*64. Follows runtime/witness/evf_emitter.py
pattern.
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from src.protocols.runtime.evasion.detector import EvasionEvent

EVASION_GENESIS_HASH: str = "0" * 64


# ---------------------------------------------------------------------------
# Data records
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EvasionAuditRecord:
    """Immutable audit record with hash-chain link."""

    log_id: str
    event_id: str
    actor_id: str
    pattern: str
    anomaly_score: float
    severity: str
    details: str
    logged_at: str
    prior_chain_hash: str


@dataclass(frozen=True)
class ChainIntegrityReport:
    """Result of a chain verification pass."""

    report_id: str
    generated_at: str
    total_records: int
    intact: bool
    first_break_index: int | None
    break_detail: str | None


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _record_to_dict(record: EvasionAuditRecord) -> dict:
    return {
        "log_id": record.log_id,
        "event_id": record.event_id,
        "actor_id": record.actor_id,
        "pattern": record.pattern,
        "anomaly_score": record.anomaly_score,
        "severity": record.severity,
        "details": record.details,
        "logged_at": record.logged_at,
        "prior_chain_hash": record.prior_chain_hash,
    }


class EvasionAuditLog:
    """Hash-chained tamper-evident audit log for evasion events.

    Writes hash-chained records to a JSONL file. Each record's
    prior_chain_hash is the SHA-256 of the previous record's
    canonical bytes. The first record uses EVASION_GENESIS_HASH.
    """

    def __init__(
        self,
        audit_path: str = "runtime_state/evasion_audit_chain.jsonl",
    ) -> None:
        self._audit_path = Path(audit_path)
        self._lock = threading.Lock()

    def append(self, event: EvasionEvent) -> EvasionAuditRecord:
        """Append hash-chained record. Thread-safe."""
        prior_hash = EVASION_GENESIS_HASH
        with self._lock:
            if self._audit_path.exists():
                try:
                    tail = self._read_tail()
                    if tail is not None:
                        prior_hash = self.chain_hash(tail)
                except Exception:  # pragma: no cover — defensive catch-all for I/O errors
                    pass

            record = EvasionAuditRecord(
                log_id=str(uuid.uuid4()),
                event_id=f"{event.actor_id}_{event.timestamp}",
                actor_id=event.actor_id,
                pattern=event.pattern,
                anomaly_score=event.anomaly_score,
                severity=event.severity if hasattr(event, "severity") else "",
                details=event.details,
                logged_at=_now_iso(),
                prior_chain_hash=prior_hash,
            )

            self._audit_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._audit_path, "a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        _record_to_dict(record),
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        return record

    def verify_chain(self) -> ChainIntegrityReport:
        """Recompute hashes for all records and verify chain integrity."""
        report_id = str(uuid.uuid4())
        generated_at = _now_iso()

        if not self._audit_path.exists():
            return ChainIntegrityReport(
                report_id=report_id,
                generated_at=generated_at,
                total_records=0,
                intact=True,
                first_break_index=None,
                break_detail=None,
            )

        records: list[EvasionAuditRecord] = []
        with open(self._audit_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                records.append(
                    EvasionAuditRecord(
                        log_id=data.get("log_id", ""),
                        event_id=data.get("event_id", ""),
                        actor_id=data.get("actor_id", ""),
                        pattern=data.get("pattern", ""),
                        anomaly_score=float(data.get("anomaly_score", 0.0)),
                        severity=data.get("severity", ""),
                        details=data.get("details", ""),
                        logged_at=data.get("logged_at", ""),
                        prior_chain_hash=data.get("prior_chain_hash", ""),
                    )
                )

        if not records:
            return ChainIntegrityReport(
                report_id=report_id,
                generated_at=generated_at,
                total_records=0,
                intact=True,
                first_break_index=None,
                break_detail=None,
            )

        expected_prior = EVASION_GENESIS_HASH
        for idx, rec in enumerate(records):
            if rec.prior_chain_hash != expected_prior:
                return ChainIntegrityReport(
                    report_id=report_id,
                    generated_at=generated_at,
                    total_records=len(records),
                    intact=False,
                    first_break_index=idx,
                    break_detail=f"hash_mismatch at record {idx}: expected {expected_prior[:16]}..., got {rec.prior_chain_hash[:16]}...",
                )
            expected_prior = self.chain_hash(rec)

        return ChainIntegrityReport(
            report_id=report_id,
            generated_at=generated_at,
            total_records=len(records),
            intact=True,
            first_break_index=None,
            break_detail=None,
        )

    def _read_tail(self) -> EvasionAuditRecord | None:
        """Read the last record from the audit file."""
        last_line = None
        with open(self._audit_path, "r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if stripped:
                    last_line = stripped
        if last_line is None:
            return None
        try:
            data = json.loads(last_line)
        except json.JSONDecodeError:
            return None
        return EvasionAuditRecord(
            log_id=data.get("log_id", ""),
            event_id=data.get("event_id", ""),
            actor_id=data.get("actor_id", ""),
            pattern=data.get("pattern", ""),
            anomaly_score=float(data.get("anomaly_score", 0.0)),
            severity=data.get("severity", ""),
            details=data.get("details", ""),
            logged_at=data.get("logged_at", ""),
            prior_chain_hash=data.get("prior_chain_hash", ""),
        )

    @staticmethod
    def canonical_bytes(record: EvasionAuditRecord) -> bytes:
        """Deterministic JSON encoding for hashing (sorted keys, no whitespace)."""
        d = _record_to_dict(record)
        return json.dumps(
            d, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")

    @staticmethod
    def chain_hash(record: EvasionAuditRecord) -> str:
        """SHA-256 hex digest of canonical_bytes(record)."""
        return hashlib.sha256(EvasionAuditLog.canonical_bytes(record)).hexdigest()
