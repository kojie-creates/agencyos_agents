"""SnapshotRecord schema — WQ-239 §2.1."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class SnapshotRecord:
    """
    Self-contained integrity boundary for a snapshot of audit log records.

    Fields are immutable once constructed. All fields correspond to
    WQ-239 audit_integrity_design.md §2.1.
    """

    snapshot_id: str
    sequence_number: int
    started_at: str
    ended_at: str
    record_count: int
    first_trace_id: str
    last_trace_id: str
    content_hash: str
    previous_snapshot_id: str | None
    algorithm: str
    signature: str
    signed_at: str
    signing_authority: str
    # WQ-323: artifact schema version. NOT part of canonical bytes — existing
    # Ed25519 signatures remain valid across migrations.
    schema_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        """Return a dict representation matching the export schema."""
        return asdict(self)

    @property
    def previous_snapshot_id_display(self) -> str:
        """Return 'none' for null previous_snapshot_id, per §2.3."""
        return "none" if self.previous_snapshot_id is None else self.previous_snapshot_id


def build_canonical_snapshot_bytes(
    snapshot_id: str,
    sequence_number: int,
    started_at: str,
    ended_at: str,
    record_count: int,
    first_trace_id: str,
    last_trace_id: str,
    content_hash: str,
    previous_snapshot_id: str | None,
    algorithm: str,
    signing_authority: str,
    signed_at: str,
) -> bytes:
    """
    Compute the canonical byte string over which Ed25519 signature is computed.

    Per WQ-239 audit_integrity_design.md §2.3:
      - Fields appear in declaration order
      - Each field terminated by a single newline
      - previous_snapshot_id uses literal "none" when null

    Args:
        snapshot_id: UUID v4 string
        sequence_number: Monotonically increasing integer starting at 1
        started_at: ISO8601 UTC — first event timestamp in this snapshot
        ended_at: ISO8601 UTC — last event timestamp in this snapshot
        record_count: Number of log records in this snapshot
        first_trace_id: trace_id of the first event
        last_trace_id: trace_id of the last event
        content_hash: Lowercase hex SHA-256 of canonicalized record list
        previous_snapshot_id: snapshot_id of preceding snapshot, or None for seq=1
        algorithm: Fixed "Ed25519"
        signing_authority: Key identifier string
        signed_at: ISO8601 UTC — when signature was computed

    Returns:
        UTF-8 encoded canonical byte string per §2.3
    """
    prev_id = "none" if previous_snapshot_id is None else previous_snapshot_id
    return (
        f"{snapshot_id}\n"
        f"{sequence_number}\n"
        f"{started_at}\n"
        f"{ended_at}\n"
        f"{record_count}\n"
        f"{first_trace_id}\n"
        f"{last_trace_id}\n"
        f"{content_hash}\n"
        f"{prev_id}\n"
        f"{algorithm}\n"
        f"{signing_authority}\n"
        f"{signed_at}\n"
    ).encode("utf-8")


def compute_content_hash(records: list[dict[str, Any]]) -> str:
    """
    Compute SHA-256 content hash over canonicalized record list.

    Per WQ-239 audit_integrity_design.md §2.2:
      1. Sort records by (trace_id, sequence) — already guaranteed by WQ-236.
      2. Canonicalize each record as json.dumps(record, sort_keys=True, ensure_ascii=True).
      3. Compute SHA-256 over b"\\x00" joined canonicalized strings.
      4. Encode as lowercase hex.

    Args:
        records: List of event record dicts from ImmutableEventLog.get_events()

    Returns:
        Lowercase hex SHA-256 digest.
    """
    import hashlib
    import json

    canonical_records = [
        json.dumps(rec, sort_keys=True, ensure_ascii=True).encode("utf-8") for rec in records
    ]
    separator = b"\x00"
    content_hash = hashlib.sha256(separator.join(canonical_records)).hexdigest()
    return content_hash


def generate_snapshot_id() -> str:
    """Generate a new UUID v4 for a snapshot."""
    return str(uuid.uuid4())


def generate_signed_at() -> str:
    """Return current UTC timestamp in ISO8601 format."""
    return datetime.now(timezone.utc).isoformat()
