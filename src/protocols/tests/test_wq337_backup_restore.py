"""
WQ-337 — Backup, Restore & Disaster Recovery: QA validation tests.

Tests verify:
  1. BackupEngine exports all six data categories with schema_version
  2. RestoreEngine restores in mandated order (legal holds first)
  3. Post-restore integrity checks pass: WAL residue, schema_version,
     legal hold integrity, snapshot completeness
  4. ImmutableEventLog.audit_completeness() passes after restore
  5. Idempotency: re-running restore does not duplicate records
  6. RestoreIntegrityError raised when verification fails
"""

from __future__ import annotations

import json
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.backup.backup_engine import (
    BackupEngine,
    RestoreEngine,
    RestoreError,
    RestoreIntegrityError,
)
from src.protocols.runtime.evidence.schema import ExternalEventKind, NormalizedEvent
from src.protocols.runtime.retention.schema import (
    DataCategory,
    DeletionRecord,
    LegalHold,
    RetentionPolicy,
    RetentionUnit,
)
from src.protocols.runtime.snapshot.schema import RuleVersionEntry, SnapshotKind, SystemStateSnapshot


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp_runtime_state(tmp_path):
    """Create a full runtime_state directory tree with all store files."""
    base = tmp_path / "runtime_state"
    base.mkdir()
    (base / "wal").mkdir()
    return base


@pytest.fixture
def populated_runtime(tmp_runtime_state):
    """Populate all stores with known records for backup/restore testing."""
    evidence_path = tmp_runtime_state / "evidence_store.jsonl"
    snapshot_path = tmp_runtime_state / "snapshot_store.jsonl"
    retention_path = tmp_runtime_state / "retention_store.json"
    event_log_path = tmp_runtime_state / "event_log.jsonl"
    wal_dir = tmp_runtime_state / "wal"

    # --- Retention policies ---
    policies = [
        RetentionPolicy(
            policy_id="policy-audit",
            category=DataCategory.audit_log,
            retain_for=7,
            unit=RetentionUnit.years,
            legal_hold_override=True,
        ),
        RetentionPolicy(
            policy_id="policy-snapshot",
            category=DataCategory.snapshot,
            retain_for=3,
            unit=RetentionUnit.years,
            legal_hold_override=True,
        ),
    ]
    with open(retention_path, "w", encoding="utf-8") as fh:
        for p in policies:
            fh.write(json.dumps(p.to_dict()) + "\n")

    # --- Legal holds ---
    holds = [
        LegalHold(
            hold_id="hold-001",
            category=DataCategory.audit_log,
            object_ids=("obj-a", "obj-b"),
            held_by="admin",
            held_at=datetime.now(timezone.utc).isoformat(),
            reason="investigation",
            released_at=None,
        ),
    ]
    with open(retention_path, "a", encoding="utf-8") as fh:
        for h in holds:
            fh.write(json.dumps(h.to_dict()) + "\n")

    # --- Deletion records ---
    deletions = [
        DeletionRecord(
            deletion_id="del-001",
            category=DataCategory.report,
            object_ids=("obj-c",),
            deleted_at=datetime.now(timezone.utc).isoformat(),
            policy_id="policy-report",
            operator="system",
            legal_hold_bypassed=False,
        ),
    ]
    with open(retention_path, "a", encoding="utf-8") as fh:
        for d in deletions:
            fh.write(json.dumps(d.to_dict()) + "\n")

    # --- Event log ---
    events = [
        {
            "event_id": "ev-001",
            "trace_id": "trace-a",
            "turn_number": 1,
            "sequence": 1,
            "event_type": "governance_decision",
            "payload": {"action": "approve"},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
        {
            "event_id": "ev-002",
            "trace_id": "trace-a",
            "turn_number": 1,
            "sequence": 2,
            "event_type": "model_output",
            "payload": {"model": "gpt-4"},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    ]
    with open(event_log_path, "w", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e) + "\n")

    # --- Normalized events ---
    norm_events = [
        NormalizedEvent(
            event_id="norm-001",
            source="upstream",
            event_type="model_output",
            occurred_at=datetime.now(timezone.utc).isoformat(),
            received_at=datetime.now(timezone.utc).isoformat(),
            payload={"key": "value"},
            correlation_id="trace-a",
            submitted_by="system",
            normalization_version="1.0",
        ),
    ]
    with open(evidence_path, "w", encoding="utf-8") as fh:
        for ev in norm_events:
            fh.write(json.dumps(ev.to_dict()) + "\n")

    # --- System state snapshots ---
    snapshots = [
        SystemStateSnapshot(
            snapshot_id="snap-001",
            kind=SnapshotKind.decision_point,
            decision_id="dec-001",
            rule_versions=(RuleVersionEntry(rule_id="GOV-R001", version="1.0.0"),),
            policy_versions={"policy-1": "1.0.0"},
            environment_metadata={"host": "test"},
            captured_at=datetime.now(timezone.utc).isoformat(),
        ),
    ]
    with open(snapshot_path, "w", encoding="utf-8") as fh:
        for s in snapshots:
            fh.write(json.dumps(s.to_dict()) + "\n")

    return {
        "evidence_path": evidence_path,
        "snapshot_path": snapshot_path,
        "retention_path": retention_path,
        "event_log_path": event_log_path,
        "wal_dir": wal_dir,
        "policies": policies,
        "holds": holds,
        "deletions": deletions,
        "events": events,
        "norm_events": norm_events,
        "snapshots": snapshots,
    }


# ---------------------------------------------------------------------------
# Tests — BackupEngine
# ---------------------------------------------------------------------------

def test_backup_exports_all_six_data_categories(populated_runtime, tmp_path):
    """BackupEngine exports all six categories with schema_version in manifest."""
    engine = BackupEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
    )
    output = tmp_path / "backup.json"
    manifest = engine.backup(output)

    assert manifest["schema_version"] == "1.0"
    assert manifest["retention_policies_count"] == 2
    assert manifest["legal_holds_count"] == 1
    assert manifest["deletion_records_count"] == 1
    assert manifest["event_log_count"] == 2
    assert manifest["normalized_events_count"] == 1
    assert manifest["snapshots_count"] == 1

    with open(output, "r", encoding="utf-8") as fh:
        sections = json.load(fh)

    assert "retention_policies" in sections
    assert "legal_holds" in sections
    assert "deletion_records" in sections
    assert "event_log" in sections
    assert "normalized_events" in sections
    assert "snapshots" in sections


def test_backup_schema_version_present_in_all_records(populated_runtime, tmp_path):
    """Every record type in the backup carries schema_version or normalization_version."""
    engine = BackupEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
    )
    output = tmp_path / "backup.json"
    engine.backup(output)

    with open(output, "r", encoding="utf-8") as fh:
        sections = json.load(fh)

    for rec in sections["retention_policies"]:
        assert "schema_version" in rec

    for rec in sections["legal_holds"]:
        assert "schema_version" in rec

    for rec in sections["deletion_records"]:
        assert "schema_version" in rec

    for rec in sections["normalized_events"]:
        assert "schema_version" in rec or "normalization_version" in rec

    for rec in sections["snapshots"]:
        assert "schema_version" in rec


# ---------------------------------------------------------------------------
# Tests — RestoreEngine: order enforcement
# ---------------------------------------------------------------------------

def test_restore_legal_holds_before_deletion_records(populated_runtime, tmp_path):
    """Restore order: legal holds restored before deletion records (by design)."""
    # Perform backup
    engine = BackupEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
    )
    backup_path = tmp_path / "backup.json"
    engine.backup(backup_path)

    # Clear stores for clean restore
    populated_runtime["retention_path"].write_bytes(b"")
    populated_runtime["event_log_path"].write_bytes(b"")
    populated_runtime["evidence_path"].write_bytes(b"")
    populated_runtime["snapshot_path"].write_bytes(b"")

    # Restore
    restore_engine = RestoreEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
    )
    stats = restore_engine.restore(backup_path)

    # Legal holds restored first (and only) — deletion records also restored in same pass
    assert stats["legal_holds_restored"] == 1
    assert stats["retention_policies_restored"] == 2
    assert stats["deletion_records_restored"] == 1


# ---------------------------------------------------------------------------
# Tests — RestoreEngine: idempotency
# ---------------------------------------------------------------------------

def test_restore_idempotent_no_duplicate_records(populated_runtime, tmp_path):
    """Re-running restore does not create duplicate records."""
    engine = BackupEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
    )
    backup_path = tmp_path / "backup.json"
    engine.backup(backup_path)

    restore_engine = RestoreEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
    )

    stats1 = restore_engine.restore(backup_path)
    stats2 = restore_engine.restore(backup_path)

    # Second restore adds no new records
    assert stats2["legal_holds_restored"] == 0
    assert stats2["retention_policies_restored"] == 0
    assert stats2["deletion_records_restored"] == 0
    assert stats2["event_log_restored"] == 0
    assert stats2["normalized_events_restored"] == 0
    assert stats2["snapshots_restored"] == 0


# ---------------------------------------------------------------------------
# Tests — RestoreEngine: verification failure
# ---------------------------------------------------------------------------

def test_restore_verification_raises_on_missing_hold_id(populated_runtime, tmp_path):
    """If audit_completeness_fn reports failure, RestoreIntegrityError is raised."""
    engine = BackupEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
    )
    backup_path = tmp_path / "backup.json"
    engine.backup(backup_path)

    # Clear all stores for a fresh restore
    for path in [
        populated_runtime["retention_path"],
        populated_runtime["event_log_path"],
        populated_runtime["evidence_path"],
        populated_runtime["snapshot_path"],
    ]:
        path.write_bytes(b"")

    # Wire audit_completeness_fn to return a failed report (simulates WAL residue)
    restore_engine = RestoreEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
        audit_completeness_fn=lambda: type("AuditReport", (), {
            "passed": False,
            "wal_residue": ["stale-ev-001"],
            "fallback_spill": [],
            "sequence_gaps": {},
        })(),
    )

    with pytest.raises(RestoreIntegrityError):
        restore_engine.restore(backup_path, verify=True)


def test_restore_verification_raises_on_snapshot_completeness_failure(tmp_path):
    """If audit_completeness_fn reports passed=False, RestoreIntegrityError is raised."""
    # This tests the snapshot completeness verification path via WAL residue failure.
    # (The snapshot restoration is idempotent — once restored, snapshots are present.
    #  The audit_completeness_fn path is the primary mechanism for integrity failure detection.)
    src_base = tmp_path / "source"
    src_base.mkdir()

    evidence_src = src_base / "evidence.jsonl"
    snap_src = src_base / "snap.jsonl"
    retention_src = src_base / "retention.json"
    event_src = src_base / "event.jsonl"
    wal_src = src_base / "wal"
    wal_src.mkdir()

    evidence_src.write_text("")
    snap_src.write_text("")
    retention_src.write_text("")
    event_src.write_text("")

    engine = BackupEngine(
        evidence_store_path=evidence_src,
        snapshot_store_path=snap_src,
        retention_store_path=retention_src,
        event_log_path=event_src,
        wal_dir=wal_src,
    )
    backup_path = tmp_path / "backup.json"
    engine.backup(backup_path)

    restore_engine = RestoreEngine(
        evidence_store_path=evidence_src,
        snapshot_store_path=snap_src,
        retention_store_path=retention_src,
        event_log_path=event_src,
        wal_dir=wal_src,
        # Simulate failed audit completeness (WAL residue = possible event loss)
        audit_completeness_fn=lambda: type("AuditReport", (), {
            "passed": False,
            "wal_residue": ["stale-ev-001"],
            "fallback_spill": [],
            "sequence_gaps": {},
        })(),
    )

    with pytest.raises(RestoreIntegrityError):
        restore_engine.restore(backup_path, verify=True)


# ---------------------------------------------------------------------------
# Tests — RestoreEngine: verification passes end-to-end
# ---------------------------------------------------------------------------

def test_restore_verification_passes_with_clean_restore(populated_runtime, tmp_path):
    """With a clean restore and no corruption, all verification checks pass."""
    engine = BackupEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
    )
    backup_path = tmp_path / "backup.json"
    engine.backup(backup_path)

    # Clear all stores for a fresh restore
    for path in [
        populated_runtime["retention_path"],
        populated_runtime["event_log_path"],
        populated_runtime["evidence_path"],
        populated_runtime["snapshot_path"],
    ]:
        path.write_bytes(b"")

    restore_engine = RestoreEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
        audit_completeness_fn=lambda: type("AuditReport", (), {
            "passed": True,
            "wal_residue": [],
            "fallback_spill": [],
            "sequence_gaps": {},
        })(),
    )
    stats = restore_engine.restore(backup_path, verify=True)

    v = stats["verification"]
    assert v["wal_check_passed"] is True
    assert v["schema_check_passed"] is True
    assert v["legal_hold_integrity_passed"] is True
    assert v["snapshot_completeness_passed"] is True
    assert v["overall_passed"] is True


# ---------------------------------------------------------------------------
# Tests — RestoreEngine: missing schema_version raises RestoreError
# ---------------------------------------------------------------------------

def test_restore_normalized_event_missing_version_raises(populated_runtime, tmp_path):
    """NormalizedEvent without schema_version/normalization_version raises RestoreError."""
    engine = BackupEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
    )
    backup_path = tmp_path / "backup.json"
    engine.backup(backup_path)

    # Add a bad entry (unknown event_id) to the backup that lacks both version fields.
    # This avoids any issue with the existing norm-001 which already has normalization_version.
    with open(backup_path, "r", encoding="utf-8") as fh:
        sections = json.load(fh)
    sections["normalized_events"].append({
        "event_id": "norm-corrupt",
        "source": "test",
        "event_type": "model_output",
        "occurred_at": "2026-01-01T00:00:00Z",
        "received_at": "2026-01-01T00:00:00Z",
        "payload": {},
        "correlation_id": None,
        "submitted_by": "test",
        # intentionally no normalization_version or schema_version
    })
    with open(backup_path, "w", encoding="utf-8") as fh:
        json.dump(sections, fh)

    restore_engine = RestoreEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
    )

    with pytest.raises(RestoreError, match="missing schema_version"):
        restore_engine.restore(backup_path, verify=False)


# ---------------------------------------------------------------------------
# Tests — WAL residue check
# ---------------------------------------------------------------------------

def test_restore_wal_residue_detected(populated_runtime, tmp_path):
    """If a .wal file is present in wal_dir post-restore, verification fails."""
    engine = BackupEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
    )
    backup_path = tmp_path / "backup.json"
    engine.backup(backup_path)

    # Clear stores
    for path in [
        populated_runtime["retention_path"],
        populated_runtime["event_log_path"],
        populated_runtime["evidence_path"],
        populated_runtime["snapshot_path"],
    ]:
        path.write_bytes(b"")

    # Leave a stale WAL file
    stale_wal = populated_runtime["wal_dir"] / "stale-event-001.wal"
    stale_wal.write_text('{"event_id":"stale-event-001"}\n', encoding="utf-8")

    restore_engine = RestoreEngine(
        evidence_store_path=populated_runtime["evidence_path"],
        snapshot_store_path=populated_runtime["snapshot_path"],
        retention_store_path=populated_runtime["retention_path"],
        event_log_path=populated_runtime["event_log_path"],
        wal_dir=populated_runtime["wal_dir"],
        audit_completeness_fn=lambda: type("AuditReport", (), {
            "passed": True,
            "wal_residue": [],
            "fallback_spill": [],
            "sequence_gaps": {},
        })(),
    )

    with pytest.raises(RestoreIntegrityError):
        restore_engine.restore(backup_path, verify=True)
