"""Archive manifest + index entry schemas (WQ-UNI-3297).

See docs/architecture/cluster_5c_memory_archival.md §3.2 REQ 3297-R2, R3.

Frozen dataclasses with deterministic ``to_dict`` / ``from_dict`` round-trips.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


SCHEMA_VERSION = "1"


@dataclass(frozen=True)
class ArchiveManifest:
    """Manifest for a single archive window.

    REQ 3297-R2 / R7: ``sha256`` is computed over the GZIP BYTES (not over the
    JSON payload). ``policy_snapshot`` is a frozen view of ``RetentionPolicy``
    captured at archival time.
    """

    window_key: str
    created_at: str
    record_count: int
    archive_path: str
    manifest_path: str
    sha256: str
    policy_snapshot: dict
    first_receipt_id: Optional[str] = None
    last_receipt_id: Optional[str] = None
    schema_version: str = SCHEMA_VERSION

    def to_dict(self) -> dict:
        return {
            "window_key": self.window_key,
            "created_at": self.created_at,
            "record_count": self.record_count,
            "archive_path": self.archive_path,
            "manifest_path": self.manifest_path,
            "sha256": self.sha256,
            "policy_snapshot": dict(self.policy_snapshot),
            "first_receipt_id": self.first_receipt_id,
            "last_receipt_id": self.last_receipt_id,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "ArchiveManifest":
        return cls(
            window_key=payload["window_key"],
            created_at=payload["created_at"],
            record_count=int(payload["record_count"]),
            archive_path=payload["archive_path"],
            manifest_path=payload["manifest_path"],
            sha256=payload["sha256"],
            policy_snapshot=dict(payload.get("policy_snapshot", {})),
            first_receipt_id=payload.get("first_receipt_id"),
            last_receipt_id=payload.get("last_receipt_id"),
            schema_version=payload.get("schema_version", SCHEMA_VERSION),
        )


@dataclass(frozen=True)
class ArchiveIndexEntry:
    """Append-only index row for the archive_index.jsonl store.

    REQ 3297-R3: ``expires_at`` is derived from ``created_at`` plus the
    maximum per-receipt retention applicable to the archive window.
    """

    window_key: str
    archive_path: str
    created_at: str
    expires_at: str
    manifest_sha256: str
    record_count: int
    schema_version: str = SCHEMA_VERSION

    def to_dict(self) -> dict:
        return {
            "window_key": self.window_key,
            "archive_path": self.archive_path,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "manifest_sha256": self.manifest_sha256,
            "record_count": self.record_count,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "ArchiveIndexEntry":
        return cls(
            window_key=payload["window_key"],
            archive_path=payload["archive_path"],
            created_at=payload["created_at"],
            expires_at=payload["expires_at"],
            manifest_sha256=payload["manifest_sha256"],
            record_count=int(payload["record_count"]),
            schema_version=payload.get("schema_version", SCHEMA_VERSION),
        )
