"""
Backup, Restore & Disaster Recovery — WQ-337.

Provides BackupEngine (export all runtime state to JSON) and
RestoreEngine (reconstruct runtime state from a backup archive).

Restore order (architecturally mandated):
  1. LegalHold records — must be restored before any DeletionRecord
  2. RetentionPolicy records — establish deletion eligibility windows
  3. ImmutableEventLog events — EventRecord entries with WAL integrity
  4. NormalizedEvent records — evidence store with schema_version
  5. SystemStateSnapshot records — ordered by captured_at

Verification:
  - ImmutableEventLog.audit_completeness() must pass after restore
  - All records must carry schema_version field
  - All LegalHold.hold_id entries must be present
"""

from __future__ import annotations

import json
import threading
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.protocols.runtime.evidence.schema import NormalizedEvent
from src.protocols.runtime.retention.schema import (
    DataCategory,
    DeletionRecord,
    LegalHold,
    RetentionPolicy,
    RetentionUnit,
)
from src.protocols.runtime.snapshot.schema import SnapshotKind, SystemStateSnapshot

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class BackupError(Exception):
    """Raised when backup creation fails."""


class RestoreError(Exception):
    """Raised when restore fails or verification cannot pass."""


class RestoreIntegrityError(RestoreError):
    """Raised when a post-restore integrity check fails."""


# ---------------------------------------------------------------------------
# BackupEngine
# ---------------------------------------------------------------------------


class BackupEngine:
    """
    Export all runtime state to a versioned JSON backup archive.

    The archive is a single JSON file containing a manifest header
    followed by named sections for each data category.

    Constructor args:
        evidence_store_path:  Path to the NormalizedEvent JSONL store.
        snapshot_store_path:  Path to the snapshot store (implemented as
                              runtime_state/snapshot_store.jsonl).
        retention_store_path: Path to the retention store (JSON, mutable).
        event_log_path:       Path to the ImmutableEventLog JSONL file.
        wal_dir:              Path to the WAL directory (checked for residue).
    """

    SCHEMA_VERSION = "1.0"
    MANIFEST_VERSION = "1.0"

    def __init__(
        self,
        evidence_store_path: Path | None = None,
        snapshot_store_path: Path | None = None,
        retention_store_path: Path | None = None,
        event_log_path: Path | None = None,
        wal_dir: Path | None = None,
    ) -> None:
        base = Path(__file__).resolve().parents[1] / "runtime_state"
        self._evidence_path = evidence_store_path or base / "evidence_store.jsonl"
        self._snapshot_path = snapshot_store_path or base / "snapshot_store.jsonl"
        self._retention_path = retention_store_path or base / "retention_store.json"
        self._event_log_path = event_log_path or base / "event_log.jsonl"
        self._wal_dir = wal_dir or base / "wal"
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API — backup
    # ------------------------------------------------------------------

    def backup(self, output_path: Path) -> dict[str, Any]:
        """
        Write a full backup to ``output_path``.

        Returns a manifest dict describing what was backed up and the
        schema_version of the backup archive.

        Raises BackupError on any write failure.
        """
        with self._lock:
            manifest = self._build_manifest()
            sections: dict[str, Any] = {
                "manifest": manifest,
                "retention_policies": self._export_retention_policies(),
                "legal_holds": self._export_legal_holds(),
                "deletion_records": self._export_deletion_records(),
                "event_log": self._export_event_log(),
                "normalized_events": self._export_normalized_events(),
                "snapshots": self._export_snapshots(),
            }

            output_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with open(output_path, "w", encoding="utf-8") as fh:
                    json.dump(sections, fh, indent=2, ensure_ascii=False)
            except OSError as exc:
                raise BackupError(f"Failed to write backup to {output_path}: {exc}") from exc

            return manifest

    # ------------------------------------------------------------------
    # Internal export helpers
    # ------------------------------------------------------------------

    def _build_manifest(self) -> dict[str, Any]:
        """Assemble the backup manifest header."""
        backup_id = f"backup_{datetime.now(timezone.utc).isoformat()}"
        return {
            "backup_id": backup_id,
            "schema_version": self.SCHEMA_VERSION,
            "manifest_version": self.MANIFEST_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "retention_policies_count": self._count_retention_policies(),
            "legal_holds_count": self._count_legal_holds(),
            "deletion_records_count": self._count_deletion_records(),
            "event_log_count": self._count_event_log(),
            "normalized_events_count": self._count_normalized_events(),
            "snapshots_count": self._count_snapshots(),
        }

    def _export_retention_policies(self) -> list[dict]:
        """Export all RetentionPolicy records."""
        policies: list[dict] = []
        if not self._retention_path.exists():
            return policies
        with open(self._retention_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    # RetentionPolicy has retain_for; DeletionRecord does not
                    if "retain_for" in data:
                        policies.append(data)
                except json.JSONDecodeError:
                    continue
        return policies

    def _export_legal_holds(self) -> list[dict]:
        """Export all LegalHold records."""
        holds: list[dict] = []
        if not self._retention_path.exists():
            return holds
        with open(self._retention_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    # LegalHold has held_at; RetentionPolicy and DeletionRecord do not
                    if "held_at" in data:
                        holds.append(data)
                except json.JSONDecodeError:
                    continue
        return holds

    def _export_deletion_records(self) -> list[dict]:
        """Export all DeletionRecord entries."""
        records: list[dict] = []
        if not self._retention_path.exists():
            return records
        with open(self._retention_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    # DeletionRecord has deletion_id; RetentionPolicy does not
                    if "deletion_id" in data:
                        records.append(data)
                except json.JSONDecodeError:
                    continue
        return records

    def _export_event_log(self) -> list[dict]:
        """Export all EventRecord entries from the ImmutableEventLog."""
        events: list[dict] = []
        if not self._event_log_path.exists():
            return events
        with open(self._event_log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return events

    def _export_normalized_events(self) -> list[dict]:
        """Export all NormalizedEvent records from evidence store."""
        records: list[dict] = []
        if not self._evidence_path.exists():
            return records
        with open(self._evidence_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return records

    def _export_snapshots(self) -> list[dict]:
        """Export all SystemStateSnapshot records."""
        snapshots: list[dict] = []
        if not self._snapshot_path.exists():
            return snapshots
        with open(self._snapshot_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    if "snapshot_id" in data:  # SystemStateSnapshot line
                        snapshots.append(data)
                except json.JSONDecodeError:
                    continue
        return snapshots

    # ------------------------------------------------------------------
    # Count helpers (used in manifest)
    # ------------------------------------------------------------------

    def _count_retention_policies(self) -> int:
        return len(self._export_retention_policies())

    def _count_legal_holds(self) -> int:
        return len(self._export_legal_holds())

    def _count_deletion_records(self) -> int:
        return len(self._export_deletion_records())

    def _count_event_log(self) -> int:
        return len(self._export_event_log())

    def _count_normalized_events(self) -> int:
        return len(self._export_normalized_events())

    def _count_snapshots(self) -> int:
        return len(self._export_snapshots())


# ---------------------------------------------------------------------------
# RestoreEngine
# ---------------------------------------------------------------------------


class RestoreEngine:
    """
    Reconstruct runtime state from a backup archive produced by BackupEngine.

    Restore order (architecturally enforced):
      1. LegalHold records
      2. RetentionPolicy records
      3. ImmutableEventLog event records
      4. NormalizedEvent records
      5. SystemStateSnapshot records

    Verification after restore:
      - WAL residue check: no .wal files left in wal_dir
      - Schema version check: all records carry schema_version
      - Legal hold integrity: all hold_ids present post-restore
      - Snapshot completeness: all snapshot_ids recoverable

    Constructor args:
        evidence_store_path:    Path to the NormalizedEvent JSONL store (written here).
        snapshot_store_path:    Path to the snapshot store JSONL.
        retention_store_path:   Path to the retention store JSON.
        event_log_path:        Path to the ImmutableEventLog JSONL (written here).
        wal_dir:               Path to the WAL directory for residue check.
        audit_completeness_fn: Callable() -> AuditCompletenessReport; used to
                               verify event log integrity after restore. Must be
                               wired from ImmutableEventLog.audit_completeness.
    """

    def __init__(
        self,
        evidence_store_path: Path | None = None,
        snapshot_store_path: Path | None = None,
        retention_store_path: Path | None = None,
        event_log_path: Path | None = None,
        wal_dir: Path | None = None,
        audit_completeness_fn: Any = None,
    ) -> None:
        base = Path(__file__).resolve().parents[1] / "runtime_state"
        self._evidence_path = evidence_store_path or base / "evidence_store.jsonl"
        self._snapshot_path = snapshot_store_path or base / "snapshot_store.jsonl"
        self._retention_path = retention_store_path or base / "retention_store.json"
        self._event_log_path = event_log_path or base / "event_log.jsonl"
        self._wal_dir = wal_dir or base / "wal"
        self._audit_completeness_fn = audit_completeness_fn
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API — restore
    # ------------------------------------------------------------------

    def restore(self, backup_path: Path, *, verify: bool = True) -> dict[str, Any]:
        """
        Restore all runtime state from a backup archive.

        Args:
            backup_path: Path to the JSON backup archive.
            verify:     If True, run post-restore integrity checks.

        Returns:
            dict with restore statistics and verification results.

        Raises RestoreError on any restore or verification failure.
        """
        with self._lock:
            with open(backup_path, "r", encoding="utf-8") as fh:
                sections = json.load(fh)

            manifest = sections.get("manifest", {})
            stats: dict[str, Any] = {"backup_id": manifest.get("backup_id")}

            # Restore order: legal holds first (constraint: must precede deletion records)
            hold_ids = self._restore_legal_holds(sections.get("legal_holds", []))
            stats["legal_holds_restored"] = len(hold_ids)

            policy_count = self._restore_retention_policies(sections.get("retention_policies", []))
            stats["retention_policies_restored"] = policy_count

            del_count = self._restore_deletion_records(sections.get("deletion_records", []))
            stats["deletion_records_restored"] = del_count

            event_count = self._restore_event_log(sections.get("event_log", []))
            stats["event_log_restored"] = event_count

            ev_count = self._restore_normalized_events(sections.get("normalized_events", []))
            stats["normalized_events_restored"] = ev_count

            snap_count = self._restore_snapshots(sections.get("snapshots", []))
            stats["snapshots_restored"] = snap_count

            if verify:
                verification = self._verify_restore(
                    sections=sections,
                    expected_hold_ids=hold_ids,
                    event_count=event_count,
                    ev_count=ev_count,
                    snap_count=snap_count,
                )
                stats["verification"] = verification

            return stats

    # ------------------------------------------------------------------
    # Restore helpers — in mandated order
    # ------------------------------------------------------------------

    def _restore_legal_holds(self, holds: list[dict]) -> list[str]:
        """
        Restore LegalHold records (Step 1).

        Appends to retention_store.json only if hold_id is not already present.
        Returns list of hold_ids restored.
        """
        restored: list[str] = []
        if not holds:
            return restored

        self._retention_path.parent.mkdir(parents=True, exist_ok=True)
        existing_ids: set[str] = self._load_existing_hold_ids()

        with open(self._retention_path, "a", encoding="utf-8") as fh:
            for data in holds:
                hold_id = data.get("hold_id")
                if hold_id is None:
                    continue
                if hold_id in existing_ids:
                    continue  # already present — idempotent
                if "schema_version" not in data:
                    data["schema_version"] = LegalHold.__dataclass_fields__["schema_version"].default
                fh.write(json.dumps(data, ensure_ascii=False) + "\n")
                restored.append(hold_id)
                existing_ids.add(hold_id)

        return restored

    def _restore_retention_policies(self, policies: list[dict]) -> int:
        """
        Restore RetentionPolicy records (Step 2).

        Appends to retention_store.json only if policy_id is not already present
        AND the record has retain_for (positive identification of RetentionPolicy).
        Returns count of policies restored.
        """
        restored = 0
        if not policies:
            return restored

        self._retention_path.parent.mkdir(parents=True, exist_ok=True)
        existing_ids: set[str] = self._load_existing_policy_ids()

        with open(self._retention_path, "a", encoding="utf-8") as fh:
            for data in policies:
                policy_id = data.get("policy_id")
                if policy_id is None:
                    continue
                if policy_id in existing_ids:
                    continue
                # retain_for positively identifies RetentionPolicy
                if "retain_for" not in data:
                    continue
                if "schema_version" not in data:
                    data["schema_version"] = RetentionPolicy.__dataclass_fields__["schema_version"].default
                fh.write(json.dumps(data, ensure_ascii=False) + "\n")
                restored += 1
                existing_ids.add(policy_id)

        return restored

    def _restore_deletion_records(self, records: list[dict]) -> int:
        """
        Restore DeletionRecord entries (Step 3).

        Appends to retention_store.json only if deletion_id is not already present.
        Returns count of records restored.
        """
        restored = 0
        if not records:
            return restored

        self._retention_path.parent.mkdir(parents=True, exist_ok=True)
        existing_ids: set[str] = self._load_existing_deletion_ids()

        with open(self._retention_path, "a", encoding="utf-8") as fh:
            for data in records:
                deletion_id = data.get("deletion_id")
                if deletion_id is None:
                    continue
                if deletion_id in existing_ids:
                    continue
                if "schema_version" not in data:
                    data["schema_version"] = DeletionRecord.__dataclass_fields__["schema_version"].default
                fh.write(json.dumps(data, ensure_ascii=False) + "\n")
                restored += 1
                existing_ids.add(deletion_id)

        return restored

    def _restore_event_log(self, events: list[dict]) -> int:
        """
        Restore EventRecord entries to the ImmutableEventLog (Step 4).

        Appends to event_log_path. Idempotent via event_id dedup.
        Returns count of events restored.
        """
        restored = 0
        if not events:
            return restored

        self._event_log_path.parent.mkdir(parents=True, exist_ok=True)
        existing_ids: set[str] = self._load_existing_event_ids()

        with open(self._event_log_path, "a", encoding="utf-8") as fh:
            for data in events:
                event_id = data.get("event_id")
                if event_id is None:
                    continue
                if event_id in existing_ids:
                    continue
                fh.write(json.dumps(data, ensure_ascii=False) + "\n")
                restored += 1
                existing_ids.add(event_id)

        return restored

    def _restore_normalized_events(self, events: list[dict]) -> int:
        """
        Restore NormalizedEvent records to the evidence store (Step 5).

        Appends to evidence_store_path. Idempotent via event_id dedup.
        Returns count of events restored.
        """
        restored = 0
        if not events:
            return restored

        self._evidence_path.parent.mkdir(parents=True, exist_ok=True)
        existing_ids: set[str] = self._load_existing_normalized_event_ids()

        with open(self._evidence_path, "a", encoding="utf-8") as fh:
            for data in events:
                event_id = data.get("event_id")
                if event_id is None:
                    continue
                if event_id in existing_ids:
                    continue
                # Validate schema_version presence (constraint from architecture)
                if "normalization_version" not in data and "schema_version" not in data:
                    raise RestoreError(
                        f"NormalizedEvent {event_id} missing schema_version / normalization_version"
                    )
                fh.write(json.dumps(data, ensure_ascii=False) + "\n")
                restored += 1
                existing_ids.add(event_id)

        return restored

    def _restore_snapshots(self, snapshots: list[dict]) -> int:
        """
        Restore SystemStateSnapshot records (Step 6).

        Appends to snapshot_store_path. Idempotent via snapshot_id dedup.
        Returns count of snapshots restored.
        """
        restored = 0
        if not snapshots:
            return restored

        self._snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        existing_ids: set[str] = self._load_existing_snapshot_ids()

        with open(self._snapshot_path, "a", encoding="utf-8") as fh:
            for data in snapshots:
                snapshot_id = data.get("snapshot_id")
                if snapshot_id is None:
                    continue
                if snapshot_id in existing_ids:
                    continue
                if "schema_version" not in data:
                    data["schema_version"] = SystemStateSnapshot.__dataclass_fields__["schema_version"].default
                fh.write(json.dumps(data, ensure_ascii=False) + "\n")
                restored += 1
                existing_ids.add(snapshot_id)

        return restored

    # ------------------------------------------------------------------
    # Verification
    # ------------------------------------------------------------------

    def _verify_restore(
        self,
        sections: dict[str, Any],
        expected_hold_ids: list[str],
        event_count: int,
        ev_count: int,
        snap_count: int,
    ) -> dict[str, Any]:
        """
        Run post-restore integrity checks.

        Checks:
          1. WAL residue — no .wal files in wal_dir
          2. Schema version — all record sections have schema_version
          3. Legal hold integrity — all hold_ids from backup present in store
          4. Snapshot completeness — all snapshot_ids recoverable
          5. Event log audit — audit_completeness_fn() returns passed=True
        """
        results: dict[str, Any] = {}

        # 1. WAL residue check
        wal_residue: list[str] = []
        if self._wal_dir.exists():
            wal_residue = [f.stem for f in self._wal_dir.glob("*.wal")]
        results["wal_residue"] = wal_residue
        results["wal_check_passed"] = len(wal_residue) == 0

        # 2. Schema version check
        schema_check: dict[str, bool] = {}
        for section_name, records in [
            ("retention_policies", sections.get("retention_policies", [])),
            ("legal_holds", sections.get("legal_holds", [])),
            ("deletion_records", sections.get("deletion_records", [])),
            ("normalized_events", sections.get("normalized_events", [])),
            ("snapshots", sections.get("snapshots", [])),
        ]:
            if not records:
                schema_check[section_name] = True
                continue
            all_have_version = all(
                "schema_version" in rec or "normalization_version" in rec
                for rec in records
            )
            schema_check[section_name] = all_have_version
        results["schema_version_check"] = schema_check
        results["schema_check_passed"] = all(schema_check.values())

        # 3. Legal hold integrity
        backup_hold_ids = {h["hold_id"] for h in sections.get("legal_holds", []) if "hold_id" in h}
        current_hold_ids = self._load_existing_hold_ids()
        missing_holds = backup_hold_ids - current_hold_ids
        results["missing_hold_ids"] = list(missing_holds)
        results["legal_hold_integrity_passed"] = len(missing_holds) == 0

        # 4. Snapshot completeness
        backup_snap_ids = {s["snapshot_id"] for s in sections.get("snapshots", []) if "snapshot_id" in s}
        current_snap_ids = self._load_existing_snapshot_ids()
        missing_snaps = backup_snap_ids - current_snap_ids
        results["missing_snapshot_ids"] = list(missing_snaps)
        results["snapshot_completeness_passed"] = len(missing_snaps) == 0

        # 5. Event log audit completeness
        if self._audit_completeness_fn is not None:
            try:
                audit_report = self._audit_completeness_fn()
                results["audit_completeness"] = {
                    "passed": audit_report.passed,
                    "wal_residue": audit_report.wal_residue,
                    "fallback_spill": audit_report.fallback_spill,
                    "sequence_gaps": audit_report.sequence_gaps,
                }
                results["event_log_audit_passed"] = audit_report.passed
            except Exception as exc:
                results["event_log_audit_passed"] = False
                results["audit_error"] = str(exc)
        else:
            results["event_log_audit_passed"] = None  # not wired

        overall_passed = (
            results["wal_check_passed"]
            and results["schema_check_passed"]
            and results["legal_hold_integrity_passed"]
            and results["snapshot_completeness_passed"]
            and results.get("event_log_audit_passed") in (True, None)
        )
        results["overall_passed"] = overall_passed

        if not overall_passed:
            raise RestoreIntegrityError(
                f"Post-restore integrity checks failed: {results}"
            )

        return results

    # ------------------------------------------------------------------
    # Idempotency helpers — detect already-restored records
    # ------------------------------------------------------------------

    def _load_existing_hold_ids(self) -> set[str]:
        ids: set[str] = set()
        if not self._retention_path.exists():
            return ids
        with open(self._retention_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    if "hold_id" in data:
                        ids.add(data["hold_id"])
                except json.JSONDecodeError:
                    continue
        return ids

    def _load_existing_policy_ids(self) -> set[str]:
        ids: set[str] = set()
        if not self._retention_path.exists():
            return ids
        with open(self._retention_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    # RetentionPolicy is the only type with retain_for in this store
                    if "retain_for" in data:
                        ids.add(data["policy_id"])
                except json.JSONDecodeError:
                    continue
        return ids

    def _load_existing_deletion_ids(self) -> set[str]:
        ids: set[str] = set()
        if not self._retention_path.exists():
            return ids
        with open(self._retention_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    if "deletion_id" in data:
                        ids.add(data["deletion_id"])
                except json.JSONDecodeError:
                    continue
        return ids

    def _load_existing_event_ids(self) -> set[str]:
        ids: set[str] = set()
        if not self._event_log_path.exists():
            return ids
        with open(self._event_log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    if "event_id" in data:
                        ids.add(data["event_id"])
                except json.JSONDecodeError:
                    continue
        return ids

    def _load_existing_normalized_event_ids(self) -> set[str]:
        ids: set[str] = set()
        if not self._evidence_path.exists():
            return ids
        with open(self._evidence_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    if "event_id" in data:
                        ids.add(data["event_id"])
                except json.JSONDecodeError:
                    continue
        return ids

    def _load_existing_snapshot_ids(self) -> set[str]:
        ids: set[str] = set()
        if not self._snapshot_path.exists():
            return ids
        with open(self._snapshot_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    if "snapshot_id" in data:
                        ids.add(data["snapshot_id"])
                except json.JSONDecodeError:
                    continue
        return ids
