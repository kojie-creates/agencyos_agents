"""
OBEXGATE PSSI — DSI Signal Store Tests
WQ-UNI-406 Phase 3 — Deliverable 2 (Test Coverage)

Requirements:
  - Three-role permission enforcement (each role x each operation)
  - SECURITY_AUDIT event emitted on read, delete, key store access
  - TTL purge transitions: ONLINE->ARCHIVED at 90 days, anonymise at 18-month hard cap
  - Append-only invariant preserved: no physical deletion
  - Cross-instance access blocked by _check_read_permission()
  - DSISignalRecord has no user_id field (identifier separation)
  - DSIKeyStoreLinkage GOVERNANCE_OPERATOR-only access
  - Coverage target: 100%
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any, Iterator, Optional


# ---------------------------------------------------------------------------
# Mock ImmutableEventLog
# ---------------------------------------------------------------------------

@dataclass
class MockEventRecord:
    trace_id: str
    turn_number: int
    sequence: int
    event_type: str
    payload: dict
    timestamp: str
    region: str = ""
    jurisdiction: str = ""
    ai_system_id: str = "obexgate-pssi"
    prev_hash: str = ""
    entry_hash: str = ""
    entry_id: str = ""


class MockImmutableEventLog:
    """Minimal mock for ImmutableEventLog used in dsi_signal_store tests."""

    def __init__(self) -> None:
        self._events: list[MockEventRecord] = []
        self._append_calls: list[dict] = []

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        *,
        region: str = "",
        jurisdiction: str = "",
        ai_system_id: str = "obexgate-pssi",
        event_id: str | None = None,
        stratum: str | None = None,
    ) -> str:
        eid = event_id or str(uuid.uuid4())
        record = MockEventRecord(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            timestamp=datetime.now(timezone.utc).isoformat(),
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id=ai_system_id,
            entry_id=eid,
        )
        self._events.append(record)
        self._append_calls.append({
            "trace_id": trace_id,
            "turn_number": turn_number,
            "sequence": sequence,
            "event_type": event_type,
            "payload": payload,
            "region": region,
            "jurisdiction": jurisdiction,
            "ai_system_id": ai_system_id,
        })
        return eid

    def stream_events(
        self,
        trace_id: str | None = None,
        org_id: str | None = None,
        workflow_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> Iterator[MockEventRecord]:
        for record in self._events:
            if trace_id is not None and record.trace_id != trace_id:
                continue
            yield record

    def get_append_calls(self, event_type: str | None = None) -> list[dict]:
        if event_type is None:
            return list(self._append_calls)
        return [c for c in self._append_calls if c["event_type"] == event_type]

    def seed_signal(self, signal_record: "DSISignalRecord") -> None:
        """Pre-populate the store with a DSI signal for read/delete tests."""
        self._events.append(MockEventRecord(
            trace_id=signal_record.trace_id,
            turn_number=signal_record.turn_number,
            sequence=0,
            event_type="dsi_signal",
            payload=signal_record.to_dict(),
            timestamp=signal_record.captured_at,
            region=signal_record.instance_id,
            jurisdiction=signal_record.instance_id,
            ai_system_id="obexgate-pssi",
            entry_id=str(uuid.uuid4()),
        ))

    def seed_linkage(self, linkage: "DSIKeyStoreLinkage") -> None:
        """Pre-populate the store with a key store linkage."""
        self._events.append(MockEventRecord(
            trace_id=linkage.signal_id,
            turn_number=0,
            sequence=0,
            event_type="dsi_linkage",
            payload=linkage.to_dict(),
            timestamp=linkage.created_at,
            region=linkage.instance_id,
            jurisdiction=linkage.instance_id,
            ai_system_id="obexgate-pssi",
            entry_id=str(uuid.uuid4()),
        ))

    def clear(self) -> None:
        self._events.clear()
        self._append_calls.clear()


# ---------------------------------------------------------------------------
# Import after mock defined
# ---------------------------------------------------------------------------

from src.protocols.runtime.compliance.invariant.pssi.dsi_signal_store import (
    DSISignalStore,
)
from src.protocols.runtime.compliance.invariant.pssi.storage_schema import (
    DSIAccessRole,
    DSILogType,
    DSIKeyStoreLinkage,
    DSIRetentionPolicy,
    DSIRetentionPeriod,
    DSIRetentionTier,
    DSISignalRecord,
)


# ---------------------------------------------------------------------------
# Helper: make a signal record for a given instance and age
# ---------------------------------------------------------------------------

def make_signal(signal_id: str, instance_id: str, captured_at: str, **kwargs) -> DSISignalRecord:
    defaults = dict(
        signal_id=signal_id,
        instance_id=instance_id,
        score=0.8,
        factors=("confidence_score",),
        latency_ms=500,
        captured_at=captured_at,
        weights_used={},
        trace_id="trace-test",
        turn_number=1,
    )
    defaults.update(kwargs)
    return DSISignalRecord(**defaults)


# ---------------------------------------------------------------------------
# Three-role permission enforcement
# ---------------------------------------------------------------------------

def test_governance_operator_can_write_signal():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    signal = make_signal("sig-001", "inst-001", datetime.now(timezone.utc).isoformat())
    result = store.write_signal(DSIAccessRole.GOVERNANCE_OPERATOR, signal)

    assert result == "sig-001"
    append_calls = log.get_append_calls("dsi_signal")
    assert len(append_calls) == 1
    print("  GOVERNANCE_OPERATOR write_signal OK")


def test_compliance_auditor_cannot_write_signal():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    signal = make_signal("sig-002", "inst-001", datetime.now(timezone.utc).isoformat())
    try:
        store.write_signal(DSIAccessRole.COMPLIANCE_AUDITOR, signal)
        raise AssertionError("COMPLIANCE_AUDITOR write should be blocked")
    except PermissionError as e:
        assert "cannot write DSI signals" in str(e)
    print("  COMPLIANCE_AUDITOR write_signal blocked OK")


def test_data_subject_cannot_write_signal():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    signal = make_signal("sig-003", "inst-001", datetime.now(timezone.utc).isoformat())
    try:
        store.write_signal(DSIAccessRole.DATA_SUBJECT, signal)
        raise AssertionError("DATA_SUBJECT write should be blocked")
    except PermissionError as e:
        assert "cannot write DSI signals" in str(e)
    print("  DATA_SUBJECT write_signal blocked OK")


def test_governance_operator_can_read_signal():
    log = MockImmutableEventLog()
    signal = make_signal("sig-read-001", "inst-001", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    record, audit = store.read_signal(
        DSIAccessRole.GOVERNANCE_OPERATOR,
        accessor_identity="gov_op_001",
        signal_id="sig-read-001",
        purpose="system_maintenance",
    )

    assert record.signal_id == "sig-read-001"
    print("  GOVERNANCE_OPERATOR read_signal OK")


def test_compliance_auditor_can_read_signal():
    log = MockImmutableEventLog()
    signal = make_signal("sig-read-002", "inst-001", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    record, audit = store.read_signal(
        DSIAccessRole.COMPLIANCE_AUDITOR,
        accessor_identity="auditor_001",
        signal_id="sig-read-002",
        purpose="compliance_audit",
    )

    assert record.signal_id == "sig-read-002"
    assert audit.accessor_role == DSIAccessRole.COMPLIANCE_AUDITOR
    print("  COMPLIANCE_AUDITOR read_signal OK")


def test_data_subject_can_read_signal():
    log = MockImmutableEventLog()
    signal = make_signal("sig-read-003", "inst-001", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    record, audit = store.read_signal(
        DSIAccessRole.DATA_SUBJECT,
        accessor_identity="user_042",
        signal_id="sig-read-003",
        purpose="data_subject_access_request",
    )

    assert record.signal_id == "sig-read-003"
    assert audit.accessor_role == DSIAccessRole.DATA_SUBJECT
    print("  DATA_SUBJECT read_signal OK")


def test_compliance_auditor_cannot_delete_signal():
    log = MockImmutableEventLog()
    signal = make_signal("sig-del-001", "inst-001", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    try:
        store.delete_signal(
            DSIAccessRole.COMPLIANCE_AUDITOR,
            accessor_identity="auditor_001",
            signal_id="sig-del-001",
            purpose="compliance_audit",
        )
        raise AssertionError("COMPLIANCE_AUDITOR delete should be blocked")
    except PermissionError as e:
        assert "only DATA_SUBJECT can delete" in str(e)
    print("  COMPLIANCE_AUDITOR delete_signal blocked OK")


def test_governance_operator_cannot_delete_signal():
    log = MockImmutableEventLog()
    signal = make_signal("sig-del-002", "inst-001", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    try:
        store.delete_signal(
            DSIAccessRole.GOVERNANCE_OPERATOR,
            accessor_identity="gov_op_001",
            signal_id="sig-del-002",
            purpose="system_maintenance",
        )
        raise AssertionError("GOVERNANCE_OPERATOR delete should be blocked")
    except PermissionError as e:
        assert "only DATA_SUBJECT can delete" in str(e)
    print("  GOVERNANCE_OPERATOR delete_signal blocked OK")


def test_data_subject_can_delete_signal():
    log = MockImmutableEventLog()
    signal = make_signal("sig-del-003", "inst-001", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    audit = store.delete_signal(
        DSIAccessRole.DATA_SUBJECT,
        accessor_identity="user_042",
        signal_id="sig-del-003",
        purpose="gdpr_article_17_erasure",
    )

    assert audit.access_type == "delete"
    assert audit.accessor_role == DSIAccessRole.DATA_SUBJECT
    print("  DATA_SUBJECT delete_signal OK")


# ---------------------------------------------------------------------------
# Cross-instance access blocked
# ---------------------------------------------------------------------------

def test_cross_instance_read_blocked_for_compliance_auditor():
    log = MockImmutableEventLog()
    # Signal belongs to a different instance
    signal = make_signal("sig-cross-001", "other-instance", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    try:
        store.read_signal(
            DSIAccessRole.COMPLIANCE_AUDITOR,
            accessor_identity="auditor_001",
            signal_id="sig-cross-001",
            purpose="compliance_audit",
        )
        raise AssertionError("Cross-instance read should be blocked")
    except PermissionError as e:
        assert "cannot access signals from instance" in str(e)
        assert "other-instance" in str(e)
    print("  Cross-instance read blocked for COMPLIANCE_AUDITOR OK")


def test_cross_instance_read_blocked_for_data_subject():
    log = MockImmutableEventLog()
    signal = make_signal("sig-cross-002", "other-instance", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    try:
        store.read_signal(
            DSIAccessRole.DATA_SUBJECT,
            accessor_identity="user_042",
            signal_id="sig-cross-002",
            purpose="data_subject_access_request",
        )
        raise AssertionError("Cross-instance read should be blocked")
    except PermissionError as e:
        assert "cannot access signals from instance" in str(e)
    print("  Cross-instance read blocked for DATA_SUBJECT OK")


def test_cross_instance_delete_blocked_for_data_subject():
    log = MockImmutableEventLog()
    signal = make_signal("sig-cross-003", "other-instance", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    try:
        store.delete_signal(
            DSIAccessRole.DATA_SUBJECT,
            accessor_identity="user_042",
            signal_id="sig-cross-003",
            purpose="gdpr_article_17_erasure",
        )
        raise AssertionError("Cross-instance delete should be blocked")
    except PermissionError as e:
        assert "cannot access signals from instance" in str(e)
    print("  Cross-instance delete blocked for DATA_SUBJECT OK")


# ---------------------------------------------------------------------------
# SECURITY_AUDIT event emitted on read
# ---------------------------------------------------------------------------

def test_read_signal_emits_security_audit():
    log = MockImmutableEventLog()
    signal = make_signal("sig-audit-read-001", "inst-001", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    record, audit = store.read_signal(
        DSIAccessRole.COMPLIANCE_AUDITOR,
        accessor_identity="auditor_001",
        signal_id="sig-audit-read-001",
        purpose="quarterly_review",
    )

    security_audit_calls = log.get_append_calls("security_audit")
    assert len(security_audit_calls) == 1
    assert security_audit_calls[0]["payload"]["access_type"] == "read"
    assert security_audit_calls[0]["payload"]["signal_id"] == "sig-audit-read-001"
    print("  read_signal emits SECURITY_AUDIT OK")


# ---------------------------------------------------------------------------
# SECURITY_AUDIT event emitted on delete
# ---------------------------------------------------------------------------

def test_delete_signal_emits_security_audit():
    log = MockImmutableEventLog()
    signal = make_signal("sig-audit-del-001", "inst-001", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    audit = store.delete_signal(
        DSIAccessRole.DATA_SUBJECT,
        accessor_identity="user_042",
        signal_id="sig-audit-del-001",
        purpose="right_to_erasure",
    )

    security_audit_calls = log.get_append_calls("security_audit")
    assert len(security_audit_calls) == 1
    assert security_audit_calls[0]["payload"]["access_type"] == "delete"
    assert security_audit_calls[0]["payload"]["signal_id"] == "sig-audit-del-001"
    print("  delete_signal emits SECURITY_AUDIT OK")


# ---------------------------------------------------------------------------
# SECURITY_AUDIT event emitted on key store access
# ---------------------------------------------------------------------------

def test_get_linkage_emits_security_audit():
    log = MockImmutableEventLog()
    now = datetime.now(timezone.utc).isoformat()
    linkage = DSIKeyStoreLinkage(
        linkage_id="link-audit-001",
        signal_id="sig-audit-key-001",
        instance_id="inst-001",
        encrypted_user_binding="enc_xyz",
        created_at=now,
        purpose="data_subject_rights",
    )
    log.seed_linkage(linkage)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    retrieved = store.get_linkage(
        DSIAccessRole.GOVERNANCE_OPERATOR,
        accessor_identity="gov_op_001",
        signal_id="sig-audit-key-001",
        purpose="key_retrieval",
    )

    security_audit_calls = log.get_append_calls("security_audit")
    assert len(security_audit_calls) == 1
    assert security_audit_calls[0]["payload"]["access_type"] == "read"
    assert "key_store" in security_audit_calls[0]["payload"]["access_purpose"]
    print("  get_linkage emits SECURITY_AUDIT OK")


# ---------------------------------------------------------------------------
# Key store: GOVERNANCE_OPERATOR-only access
# ---------------------------------------------------------------------------

def test_compliance_auditor_cannot_access_key_store():
    log = MockImmutableEventLog()
    now = datetime.now(timezone.utc).isoformat()
    linkage = DSIKeyStoreLinkage(
        linkage_id="link-no-auditor",
        signal_id="sig-no-auditor",
        instance_id="inst-001",
        encrypted_user_binding="enc_abc",
        created_at=now,
        purpose="compliance_report",
    )
    log.seed_linkage(linkage)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    try:
        store.get_linkage(
            DSIAccessRole.COMPLIANCE_AUDITOR,
            accessor_identity="auditor_001",
            signal_id="sig-no-auditor",
            purpose="compliance_review",
        )
        raise AssertionError("COMPLIANCE_AUDITOR key store access should be blocked")
    except PermissionError as e:
        assert "cannot access linkages" in str(e)
    print("  COMPLIANCE_AUDITOR key_store access blocked OK")


def test_data_subject_cannot_access_key_store():
    log = MockImmutableEventLog()
    now = datetime.now(timezone.utc).isoformat()
    linkage = DSIKeyStoreLinkage(
        linkage_id="link-no-subject",
        signal_id="sig-no-subject",
        instance_id="inst-001",
        encrypted_user_binding="enc_def",
        created_at=now,
        purpose="data_subject_request",
    )
    log.seed_linkage(linkage)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    try:
        store.get_linkage(
            DSIAccessRole.DATA_SUBJECT,
            accessor_identity="user_042",
            signal_id="sig-no-subject",
            purpose="my_data_request",
        )
        raise AssertionError("DATA_SUBJECT key store access should be blocked")
    except PermissionError as e:
        assert "cannot access linkages" in str(e)
    print("  DATA_SUBJECT key_store access blocked OK")


def test_governance_operator_can_write_linkage():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    now = datetime.now(timezone.utc).isoformat()
    linkage = DSIKeyStoreLinkage(
        linkage_id="link-write-001",
        signal_id="sig-write-001",
        instance_id="inst-001",
        encrypted_user_binding="enc_binding_xyz",
        created_at=now,
        purpose="data_subject_rights",
    )

    result = store.write_linkage(DSIAccessRole.GOVERNANCE_OPERATOR, linkage)
    assert result == "link-write-001"

    dsi_linkage_calls = log.get_append_calls("dsi_linkage")
    assert len(dsi_linkage_calls) == 1
    print("  GOVERNANCE_OPERATOR write_linkage OK")


def test_compliance_auditor_cannot_write_linkage():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    now = datetime.now(timezone.utc).isoformat()
    linkage = DSIKeyStoreLinkage(
        linkage_id="link-no-write",
        signal_id="sig-no-write",
        instance_id="inst-001",
        encrypted_user_binding="enc_ghi",
        created_at=now,
        purpose="compliance_storage",
    )

    try:
        store.write_linkage(DSIAccessRole.COMPLIANCE_AUDITOR, linkage)
        raise AssertionError("COMPLIANCE_AUDITOR write_linkage should be blocked")
    except PermissionError as e:
        assert "cannot write DSI signals" in str(e)
    print("  COMPLIANCE_AUDITOR write_linkage blocked OK")


# ---------------------------------------------------------------------------
# TTL purge: ONLINE -> ARCHIVED at 90 days
# ---------------------------------------------------------------------------

def test_purge_transitions_online_to_archived():
    log = MockImmutableEventLog()
    now = datetime.now(timezone.utc)

    # Signal captured 95 days ago — past the 90-day online cutoff
    old_date = (now - timedelta(days=95)).isoformat()
    signal = make_signal("sig-purge-online", "inst-001", old_date)
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    result = store.purge_expired(DSIAccessRole.GOVERNANCE_OPERATOR)

    assert result["archived_count"] == 1
    assert result["purged_count"] == 0

    # Check an archive entry was written
    archive_calls = log.get_append_calls("dsi_access_log")
    assert len(archive_calls) == 1
    assert archive_calls[0]["payload"]["access_type"] == "archive"
    print("  purge ONLINE -> ARCHIVED at 90 days OK")


# ---------------------------------------------------------------------------
# TTL purge: anonymise at 18-month hard cap
# ---------------------------------------------------------------------------

def test_purge_anonymises_at_hard_cap():
    log = MockImmutableEventLog()
    now = datetime.now(timezone.utc)

    # Signal captured 600 days ago — past the 548-day hard cap
    old_date = (now - timedelta(days=600)).isoformat()
    signal = make_signal("sig-purge-hardcap", "inst-001", old_date)
    log.seed_signal(signal)

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    result = store.purge_expired(DSIAccessRole.GOVERNANCE_OPERATOR)

    assert result["purged_count"] == 1
    assert result["archived_count"] == 0

    # Check an anonymised signal was written (append-only — original remains)
    dsi_signal_calls = log.get_append_calls("dsi_signal")
    assert len(dsi_signal_calls) == 1
    anonymised_payload = dsi_signal_calls[0]["payload"]
    assert anonymised_payload["score"] == 0.0
    assert anonymised_payload["factors"] == []
    assert anonymised_payload["latency_ms"] == 0
    print("  purge anonymise at 18-month hard cap OK")


def test_purge_requires_governance_operator():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    try:
        store.purge_expired(DSIAccessRole.COMPLIANCE_AUDITOR)
        raise AssertionError("COMPLIANCE_AUDITOR purge should be blocked")
    except PermissionError as e:
        assert "cannot write DSI signals" in str(e)

    try:
        store.purge_expired(DSIAccessRole.DATA_SUBJECT)
        raise AssertionError("DATA_SUBJECT purge should be blocked")
    except PermissionError as e:
        assert "cannot write DSI signals" in str(e)
    print("  purge_requires_governance_operator OK")


# ---------------------------------------------------------------------------
# Append-only invariant: no physical deletion
# ---------------------------------------------------------------------------

def test_append_only_no_physical_deletion():
    log = MockImmutableEventLog()
    signal = make_signal("sig-append-only", "inst-001", datetime.now(timezone.utc).isoformat())
    log.seed_signal(signal)

    initial_count = len(list(log.stream_events()))

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    store.delete_signal(
        DSIAccessRole.DATA_SUBJECT,
        accessor_identity="user_042",
        signal_id="sig-append-only",
        purpose="gdpr_article_17_erasure",
    )

    # After delete, the original signal still exists (append-only)
    final_count = len(list(log.stream_events()))
    # At least the original signal + deletion marker + security audit
    assert final_count >= initial_count
    print("  Append-only invariant: no physical deletion OK")


# ---------------------------------------------------------------------------
# DSISignalRecord has no user_id field (identifier separation)
# ---------------------------------------------------------------------------

def test_dsi_signal_record_no_user_id_in_store():
    """DSISignalRecord must not have user_id field — verified via store schema."""
    fields = [f.name for f in DSISignalRecord.__dataclass_fields__.values()]
    assert "user_id" not in fields
    print("  DSISignalRecord no user_id field (identifier separation) OK")


# ---------------------------------------------------------------------------
# Instance ID mismatch on write_signal
# ---------------------------------------------------------------------------

def test_write_signal_instance_id_mismatch():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    # Signal has different instance_id
    signal = make_signal("sig-mismatch", "other-instance", datetime.now(timezone.utc).isoformat())
    try:
        store.write_signal(DSIAccessRole.GOVERNANCE_OPERATOR, signal)
        raise AssertionError("Should raise ValueError for instance mismatch")
    except ValueError as e:
        assert "does not match" in str(e)
    print("  write_signal instance_id mismatch OK")


def test_write_linkage_instance_id_mismatch():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    now = datetime.now(timezone.utc).isoformat()
    linkage = DSIKeyStoreLinkage(
        linkage_id="link-mismatch",
        signal_id="sig-mismatch",
        instance_id="other-instance",
        encrypted_user_binding="enc_mismatch",
        created_at=now,
        purpose="test",
    )
    try:
        store.write_linkage(DSIAccessRole.GOVERNANCE_OPERATOR, linkage)
        raise AssertionError("Should raise ValueError for linkage instance mismatch")
    except ValueError as e:
        assert "does not match" in str(e)
    print("  write_linkage instance_id mismatch OK")


# ---------------------------------------------------------------------------
# get_linkage not found
# ---------------------------------------------------------------------------

def test_get_linkage_not_found():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    try:
        store.get_linkage(
            DSIAccessRole.GOVERNANCE_OPERATOR,
            accessor_identity="gov_op_001",
            signal_id="nonexistent-signal",
            purpose="test",
        )
        raise AssertionError("Should raise ValueError for missing linkage")
    except ValueError as e:
        assert "No key store linkage found" in str(e)
    print("  get_linkage not found OK")


# ---------------------------------------------------------------------------
# read_signal not found
# ---------------------------------------------------------------------------

def test_read_signal_not_found():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    try:
        store.read_signal(
            DSIAccessRole.GOVERNANCE_OPERATOR,
            accessor_identity="gov_op_001",
            signal_id="nonexistent-signal",
            purpose="test",
        )
        raise AssertionError("Should raise ValueError for missing signal")
    except ValueError as e:
        assert "No DSI signal found" in str(e)
    print("  read_signal not found OK")


# ---------------------------------------------------------------------------
# delete_signal not found
# ---------------------------------------------------------------------------

def test_delete_signal_not_found():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    try:
        store.delete_signal(
            DSIAccessRole.DATA_SUBJECT,
            accessor_identity="user_042",
            signal_id="nonexistent-signal",
            purpose="test",
        )
        raise AssertionError("Should raise ValueError for missing signal")
    except ValueError as e:
        assert "No DSI signal found" in str(e)
    print("  delete_signal not found OK")


# ---------------------------------------------------------------------------
# Retention policy access
# ---------------------------------------------------------------------------

def test_get_retention_policy():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")
    policy = store.get_retention_policy()
    assert policy.policy_id == "dsi-signal-default"
    assert policy.hard_cap_days == 548
    print("  get_retention_policy OK")


def test_update_retention_policy():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    new_policy = DSIRetentionPolicy(
        policy_id="custom-test-policy",
        log_type=DSILogType.DSI_SIGNAL,
        online_retention=DSIRetentionPeriod(30, DSIRetentionTier.ONLINE, "30-day online"),
        archived_retention=DSIRetentionPeriod(180, DSIRetentionTier.ARCHIVED, "180-day archive"),
        hard_cap_days=365,
        compliance_framework=store.get_retention_policy().compliance_framework,
    )

    store.update_retention_policy(DSIAccessRole.GOVERNANCE_OPERATOR, new_policy)
    assert store.get_retention_policy().policy_id == "custom-test-policy"
    print("  update_retention_policy OK")


def test_update_retention_policy_blocked_for_non_governance_operator():
    log = MockImmutableEventLog()
    store = DSISignalStore(event_log=log, instance_id="inst-001")

    new_policy = DSIRetentionPolicy(
        policy_id="blocked-policy",
        log_type=DSILogType.DSI_SIGNAL,
        online_retention=DSIRetentionPeriod(30, DSIRetentionTier.ONLINE, "30-day"),
        archived_retention=DSIRetentionPeriod(180, DSIRetentionTier.ARCHIVED, "180-day"),
        hard_cap_days=365,
        compliance_framework=store.get_retention_policy().compliance_framework,
    )

    try:
        store.update_retention_policy(DSIAccessRole.COMPLIANCE_AUDITOR, new_policy)
        raise AssertionError("COMPLIANCE_AUDITOR update_retention_policy should be blocked")
    except PermissionError:
        pass

    try:
        store.update_retention_policy(DSIAccessRole.DATA_SUBJECT, new_policy)
        raise AssertionError("DATA_SUBJECT update_retention_policy should be blocked")
    except PermissionError:
        pass
    print("  update_retention_policy blocked for non-GOVERNANCE_OPERATOR OK")


# ---------------------------------------------------------------------------
# list_signals
# ---------------------------------------------------------------------------

def test_list_signals_returns_own_instance_only():
    log = MockImmutableEventLog()
    now = datetime.now(timezone.utc).isoformat()

    # Signals for own instance
    log.seed_signal(make_signal("sig-list-001", "inst-001", now))
    log.seed_signal(make_signal("sig-list-002", "inst-001", now))

    # Signal for different instance — should be filtered
    log.seed_signal(make_signal("sig-list-003", "other-instance", now))

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    signals = store.list_signals(DSIAccessRole.GOVERNANCE_OPERATOR, "gov_op_001")

    signal_ids = [s.signal_id for s in signals]
    assert "sig-list-001" in signal_ids
    assert "sig-list-002" in signal_ids
    assert "sig-list-003" not in signal_ids
    print("  list_signals returns own instance only OK")


def test_list_signals_excludes_archived_by_default():
    log = MockImmutableEventLog()
    now = datetime.now(timezone.utc)
    older = (now - timedelta(days=100)).isoformat()

    # Recent signal (ONLINE)
    log.seed_signal(make_signal("sig-online", "inst-001", now.isoformat()))
    # Old signal (ARCHIVED)
    log.seed_signal(make_signal("sig-archived", "inst-001", older))

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    signals = store.list_signals(DSIAccessRole.GOVERNANCE_OPERATOR, "gov_op_001")

    signal_ids = [s.signal_id for s in signals]
    assert "sig-online" in signal_ids
    # Archived excluded by default
    assert "sig-archived" not in signal_ids
    print("  list_signals excludes archived by default OK")


def test_list_signals_includes_archived_when_requested():
    log = MockImmutableEventLog()
    now = datetime.now(timezone.utc)
    older = (now - timedelta(days=100)).isoformat()

    log.seed_signal(make_signal("sig-online-2", "inst-001", now.isoformat()))
    log.seed_signal(make_signal("sig-archived-2", "inst-001", older))

    store = DSISignalStore(event_log=log, instance_id="inst-001")
    signals = store.list_signals(
        DSIAccessRole.GOVERNANCE_OPERATOR,
        "gov_op_001",
        include_archived=True,
    )

    signal_ids = [s.signal_id for s in signals]
    assert "sig-online-2" in signal_ids
    assert "sig-archived-2" in signal_ids
    print("  list_signals includes archived when requested OK")


# ---------------------------------------------------------------------------
# Run all tests
# ---------------------------------------------------------------------------

def run():
    print("\n[PSSI DSI Signal Store Tests — WQ-UNI-406 Phase 3]")
    tests = [
        # Three-role permission enforcement
        test_governance_operator_can_write_signal,
        test_compliance_auditor_cannot_write_signal,
        test_data_subject_cannot_write_signal,
        test_governance_operator_can_read_signal,
        test_compliance_auditor_can_read_signal,
        test_data_subject_can_read_signal,
        test_compliance_auditor_cannot_delete_signal,
        test_governance_operator_cannot_delete_signal,
        test_data_subject_can_delete_signal,
        # Cross-instance access blocked
        test_cross_instance_read_blocked_for_compliance_auditor,
        test_cross_instance_read_blocked_for_data_subject,
        test_cross_instance_delete_blocked_for_data_subject,
        # SECURITY_AUDIT events
        test_read_signal_emits_security_audit,
        test_delete_signal_emits_security_audit,
        test_get_linkage_emits_security_audit,
        # Key store access control
        test_compliance_auditor_cannot_access_key_store,
        test_data_subject_cannot_access_key_store,
        test_governance_operator_can_write_linkage,
        test_compliance_auditor_cannot_write_linkage,
        # TTL purge
        test_purge_transitions_online_to_archived,
        test_purge_anonymises_at_hard_cap,
        test_purge_requires_governance_operator,
        # Append-only invariant
        test_append_only_no_physical_deletion,
        # Identifier separation
        test_dsi_signal_record_no_user_id_in_store,
        # Instance ID mismatch
        test_write_signal_instance_id_mismatch,
        test_write_linkage_instance_id_mismatch,
        # Not found
        test_get_linkage_not_found,
        test_read_signal_not_found,
        test_delete_signal_not_found,
        # Retention policy
        test_get_retention_policy,
        test_update_retention_policy,
        test_update_retention_policy_blocked_for_non_governance_operator,
        # list_signals
        test_list_signals_returns_own_instance_only,
        test_list_signals_excludes_archived_by_default,
        test_list_signals_includes_archived_when_requested,
    ]
    passed = 0
    failed = 0
    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"  FAILED {test.__name__}: {e}")
            failed += 1
    print(f"\nResults: {passed} passed, {failed} failed")
    return failed == 0


if __name__ == "__main__":
    success = run()
    exit(0 if success else 1)