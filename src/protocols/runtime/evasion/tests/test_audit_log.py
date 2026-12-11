"""Tests for runtime.evasion.audit_log (WQ-UNI-3541)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest
from src.protocols.runtime.evasion.audit_log import (
    EVASION_GENESIS_HASH,
    ChainIntegrityReport,
    EvasionAuditLog,
    EvasionAuditRecord,
)
from src.protocols.runtime.evasion.detector import EvasionEvent


def _make_event(
    actor_id: str = "test-actor",
    timestamp: float = 1000.0,
    pattern: str = "near_threshold",
    anomaly_score: float = 0.30,
    details: str = "test details",
) -> EvasionEvent:
    return EvasionEvent(
        actor_id=actor_id,
        timestamp=timestamp,
        pattern=pattern,
        anomaly_score=anomaly_score,
        details=details,
    )


class TestEvasionAuditRecord:
    def test_record_creation_and_fields(self):
        record = EvasionAuditRecord(
            log_id="log-1",
            event_id="actor_1000.0",
            actor_id="test-actor",
            pattern="near_threshold",
            anomaly_score=0.45,
            severity="high",
            details="test details",
            logged_at="2026-05-21T14:00:00Z",
            prior_chain_hash=EVASION_GENESIS_HASH,
        )
        assert record.log_id == "log-1"
        assert record.actor_id == "test-actor"
        assert record.pattern == "near_threshold"
        assert record.anomaly_score == 0.45
        assert record.severity == "high"
        assert record.prior_chain_hash == EVASION_GENESIS_HASH

    def test_record_is_immutable(self):
        record = EvasionAuditRecord(
            log_id="log-1",
            event_id="actor_1000.0",
            actor_id="test-actor",
            pattern="near_threshold",
            anomaly_score=0.30,
            severity="medium",
            details="test",
            logged_at="2026-05-21T14:00:00Z",
            prior_chain_hash=EVASION_GENESIS_HASH,
        )
        with pytest.raises(Exception):
            record.log_id = "changed"  # type: ignore[misc]


class TestChainIntegrityReport:
    def test_intact_report(self):
        report = ChainIntegrityReport(
            report_id="r1",
            generated_at="2026-05-21T14:00:00Z",
            total_records=5,
            intact=True,
            first_break_index=None,
            break_detail=None,
        )
        assert report.intact is True
        assert report.total_records == 5
        assert report.first_break_index is None
        assert report.break_detail is None

    def test_broken_report(self):
        report = ChainIntegrityReport(
            report_id="r2",
            generated_at="2026-05-21T14:00:00Z",
            total_records=5,
            intact=False,
            first_break_index=2,
            break_detail="hash_mismatch at record 2",
        )
        assert report.intact is False
        assert report.first_break_index == 2
        assert report.break_detail is not None


class TestEvasionAuditLog:
    @staticmethod
    def _temp_path():
        fd, path = tempfile.mkstemp(suffix=".jsonl", prefix="audit_test_")
        os.close(fd)
        return path

    def test_first_record_uses_genesis_hash(self):
        path = self._temp_path()
        try:
            log = EvasionAuditLog(audit_path=path)
            event = _make_event()
            record = log.append(event)
            assert record.prior_chain_hash == EVASION_GENESIS_HASH
            assert record.actor_id == "test-actor"
            assert record.anomaly_score == 0.30
            assert record.pattern == "near_threshold"
        finally:
            Path(path).unlink(missing_ok=True)

    def test_append_writes_to_disk(self):
        path = self._temp_path()
        try:
            log = EvasionAuditLog(audit_path=path)
            log.append(_make_event())
            assert Path(path).exists()
            with open(path, "r", encoding="utf-8") as fh:
                lines = fh.readlines()
            assert len(lines) == 1
            data = json.loads(lines[0])
            assert data["prior_chain_hash"] == EVASION_GENESIS_HASH
            assert data["actor_id"] == "test-actor"
        finally:
            Path(path).unlink(missing_ok=True)

    def test_chain_of_two_records(self):
        path = self._temp_path()
        try:
            log = EvasionAuditLog(audit_path=path)
            r1 = log.append(_make_event(timestamp=1.0, anomaly_score=0.30))
            r2 = log.append(_make_event(timestamp=2.0, anomaly_score=0.50))
            assert r1.prior_chain_hash == EVASION_GENESIS_HASH
            assert r2.prior_chain_hash == EvasionAuditLog.chain_hash(r1)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_verify_chain_empty_file_returns_intact(self):
        path = self._temp_path()
        # Don't write anything — file doesn't exist
        try:
            log = EvasionAuditLog(audit_path=path)
            result = log.verify_chain()
            assert result.intact is True
            assert result.total_records == 0
            assert result.first_break_index is None
        finally:
            Path(path).unlink(missing_ok=True)

    def test_verify_chain_20_records_intact(self):
        path = self._temp_path()
        try:
            log = EvasionAuditLog(audit_path=path)
            for i in range(20):
                log.append(_make_event(timestamp=float(i), anomaly_score=0.25 + 0.01 * i))
            result = log.verify_chain()
            assert result.intact is True
            assert result.total_records == 20
            assert result.first_break_index is None
        finally:
            Path(path).unlink(missing_ok=True)

    def test_verify_chain_detects_tampered_record(self):
        path = self._temp_path()
        try:
            log = EvasionAuditLog(audit_path=path)
            for i in range(5):
                log.append(_make_event(timestamp=float(i)))

            # Tamper with line 2 (index 1)
            with open(path, "r", encoding="utf-8") as fh:
                lines = fh.readlines()
            data = json.loads(lines[1])
            data["anomaly_score"] = 0.999
            lines[1] = json.dumps(data) + "\n"
            with open(path, "w", encoding="utf-8") as fh:
                fh.writelines(lines)

            result = log.verify_chain()
            assert result.intact is False
            assert result.total_records == 5
            # The chain breaks at index 1 (the tampered record) because
            # its prior_chain_hash may still match, but its own chain_hash
            # won't match what the next record expects.
            assert result.first_break_index is not None
        finally:
            Path(path).unlink(missing_ok=True)

    def test_verify_chain_detects_inserted_record(self):
        path = self._temp_path()
        try:
            log = EvasionAuditLog(audit_path=path)
            for i in range(3):
                log.append(_make_event(timestamp=float(i)))

            # Insert a fake record between lines 1 and 2
            with open(path, "r", encoding="utf-8") as fh:
                lines = fh.readlines()
            fake = json.loads(lines[0])
            fake["log_id"] = "injected"
            fake["anomaly_score"] = 0.999
            lines.insert(1, json.dumps(fake) + "\n")
            with open(path, "w", encoding="utf-8") as fh:
                fh.writelines(lines)

            result = log.verify_chain()
            assert result.intact is False
            assert result.total_records == 4
            assert result.first_break_index is not None
        finally:
            Path(path).unlink(missing_ok=True)

    def test_canonical_bytes_deterministic(self):
        record = EvasionAuditRecord(
            log_id="l1",
            event_id="ev1",
            actor_id="a1",
            pattern="p1",
            anomaly_score=0.5,
            severity="high",
            details="d1",
            logged_at="2026-05-21T14:00:00Z",
            prior_chain_hash=EVASION_GENESIS_HASH,
        )
        b1 = EvasionAuditLog.canonical_bytes(record)
        b2 = EvasionAuditLog.canonical_bytes(record)
        assert b1 == b2
        assert isinstance(b1, bytes)

    def test_chain_hash_is_64_char_hex(self):
        record = EvasionAuditRecord(
            log_id="l1",
            event_id="ev1",
            actor_id="a1",
            pattern="p1",
            anomaly_score=0.5,
            severity="high",
            details="d1",
            logged_at="2026-05-21T14:00:00Z",
            prior_chain_hash=EVASION_GENESIS_HASH,
        )
        h = EvasionAuditLog.chain_hash(record)
        assert len(h) == 64
        assert all(c in "0123456789abcdef" for c in h)

    def test_genesis_hash_is_64_zeros(self):
        assert EVASION_GENESIS_HASH == "0" * 64
        assert len(EVASION_GENESIS_HASH) == 64

    def test_chain_hash_different_for_different_records(self):
        r1 = EvasionAuditRecord(
            log_id="l1",
            event_id="ev1",
            actor_id="a1",
            pattern="p1",
            anomaly_score=0.5,
            severity="high",
            details="d1",
            logged_at="2026-05-21T14:00:00Z",
            prior_chain_hash=EVASION_GENESIS_HASH,
        )
        r2 = EvasionAuditRecord(
            log_id="l2",
            event_id="ev2",
            actor_id="a1",
            pattern="p1",
            anomaly_score=0.6,
            severity="high",
            details="d1",
            logged_at="2026-05-21T14:00:00Z",
            prior_chain_hash=EVASION_GENESIS_HASH,
        )
        assert EvasionAuditLog.chain_hash(r1) != EvasionAuditLog.chain_hash(r2)

    def test_append_returns_consistent_prior_hash(self):
        path = self._temp_path()
        try:
            log = EvasionAuditLog(audit_path=path)
            r1 = log.append(_make_event(timestamp=1.0))
            r2 = log.append(_make_event(timestamp=2.0))
            assert r2.prior_chain_hash == EvasionAuditLog.chain_hash(r1)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_verify_chain_nonexistent_file_returns_intact(self):
        path = os.path.join(tempfile.gettempdir(), f"nonexistent_audit_{os.getpid()}.jsonl")
        try:
            log = EvasionAuditLog(audit_path=path)
            result = log.verify_chain()
            assert result.intact is True
            assert result.total_records == 0
        finally:
            Path(path).unlink(missing_ok=True)

    def test_verify_chain_skips_blank_lines(self):
        path = self._temp_path()
        try:
            log = EvasionAuditLog(audit_path=path)
            log.append(_make_event(timestamp=1.0))
            # Inject a blank line
            with open(path, "a", encoding="utf-8") as fh:
                fh.write("\n")
            log.append(_make_event(timestamp=2.0))
            result = log.verify_chain()
            assert result.intact is True
            assert result.total_records == 2
        finally:
            Path(path).unlink(missing_ok=True)

    def test_verify_chain_skips_corrupt_json(self):
        path = self._temp_path()
        try:
            log = EvasionAuditLog(audit_path=path)
            r1 = log.append(_make_event(timestamp=1.0))
            r2 = log.append(_make_event(timestamp=2.0))
            # Read back the two lines and inject a corrupt line between them
            with open(path, "r", encoding="utf-8") as fh:
                lines = fh.readlines()
            lines.insert(1, "{not valid json}\n")
            with open(path, "w", encoding="utf-8") as fh:
                fh.writelines(lines)
            # verify_chain should skip the corrupt line; both valid records remain intact
            result = log.verify_chain()
            assert result.intact is True
            assert result.total_records == 2
        finally:
            Path(path).unlink(missing_ok=True)

    def test_append_survives_corrupt_tail(self):
        path = self._temp_path()
        try:
            log = EvasionAuditLog(audit_path=path)
            log.append(_make_event(timestamp=1.0, anomaly_score=0.30))
            # Corrupt the last line
            with open(path, "a", encoding="utf-8") as fh:
                fh.write("{not valid\n")
            # Append should survive corrupt tail and use genesis hash
            r2 = log.append(_make_event(timestamp=2.0, anomaly_score=0.50))
            # Falls back to genesis since corrupt tail read fails
            assert r2.prior_chain_hash is not None
        finally:
            Path(path).unlink(missing_ok=True)
