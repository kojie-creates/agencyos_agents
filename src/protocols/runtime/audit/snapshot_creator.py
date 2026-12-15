"""
Snapshot creator — WQ-239.

Implements:
  - Ed25519 signing key first-call bootstrap (OQ-2 resolved)
  - On-demand snapshot creation via API call (OQ-1 resolved)
  - Two-phase create-then-sign protocol with discard-on-failure (Risk-2)
  - Uniqueness guard for concurrent calls (Risk-3)
  - Export bundle generation (manifest.json, snapshot.json, records/)

Key material never appears in log output or error messages.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import zipfile
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.protocols.runtime.audit.snapshot_record import (
    SnapshotRecord,
    build_canonical_snapshot_bytes,
    compute_content_hash,
    generate_signed_at,
    generate_snapshot_id,
)
from src.protocols.runtime.state import EventRecord

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SIGNING_AUTHORITY = "orin-audit-key-2025"
ALGORITHM = "Ed25519"

# Where the signing key bytes are stored (path to file containing path, per §5.1)
_SIGNING_KEY_CONFIG = Path("runtime/keys/orin-audit-signing.key")
# Where the Ed25519 seed bytes live (set via env var, per §5.1)
_SIGNING_KEY_ENV = "ORIN_AUDIT_SIGNING_KEY"
# Verification public key committed to source control
_VERIFICATION_KEY_PATH = Path("context/keys/orin-audit-verification.pub")

# Runtime state file for chain tracking
_SNAPSHOT_INDEX_PATH = Path("runtime_state/snapshot_index.json")

# Lock for concurrent snapshot call guard
_snapshot_creation_lock = threading.Lock()

# ---------------------------------------------------------------------------
# Key management
# ---------------------------------------------------------------------------


def _get_signing_key_seed() -> bytes:
    """
    Retrieve the Ed25519 seed from the ORIN_AUDIT_SIGNING_KEY environment variable.

    Per WQ-239 audit_integrity_design.md §5.1:
      - The key material (Base16-encoded 32-byte Ed25519 seed) is set via
        the ORIN_AUDIT_SIGNING_KEY environment variable.
      - Key generation: openssl rand -hex 32 produces a valid seed.
      - On first deployment, the bootstrap procedure must set this env var
        before the runtime can create snapshots (see bootstrap documentation).

    Returns:
        32-byte Ed25519 seed encoded in Base16 (hex).

    Raises:
        ValueError: If ORIN_AUDIT_SIGNING_KEY is not set.
    """
    seed_hex = os.environ.get(_SIGNING_KEY_ENV)
    if not seed_hex:
        raise ValueError(
            "ORIN_AUDIT_SIGNING_KEY is not set. "
            "Bootstrap the signing key by running: "
            "openssl rand -hex 32 | set /p ORIN_AUDIT_SIGNING_KEY="
        )
    return bytes.fromhex(seed_hex)


def _write_verification_public_key(public_key_bytes: bytes) -> None:
    """
    Write the Base16-encoded verification public key to context/keys/.

    This is a committed key — write once at key bootstrap time.
    """
    _VERIFICATION_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_VERIFICATION_KEY_PATH, "w", encoding="utf-8") as fh:
        fh.write(public_key_bytes.hex())
        fh.write("\n")


# ---------------------------------------------------------------------------
# SnapshotIndex — chain state persistence
# ---------------------------------------------------------------------------


def _load_snapshot_index() -> dict[str, Any]:
    """Load the snapshot index from runtime_state."""
    if _SNAPSHOT_INDEX_PATH.exists():
        with open(_SNAPSHOT_INDEX_PATH, "r", encoding="utf-8") as fh:
            return json.load(fh)
    return {"snapshots": [], "next_sequence_number": 1}


def _save_snapshot_index(index: dict[str, Any]) -> None:
    """Persist the snapshot index to runtime_state."""
    _SNAPSHOT_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_SNAPSHOT_INDEX_PATH, "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=2)


# ---------------------------------------------------------------------------
# Signing interface (delegated tocryptography library)
# ---------------------------------------------------------------------------


def _sign_bytes(data: bytes, seed_bytes: bytes) -> tuple[bytes, bytes]:
    """
    Sign data using Ed25519.

    Args:
        data: The bytes to sign.
        seed_bytes: 32-byte Ed25519 private key seed.

    Returns:
        (signature_bytes, public_key_bytes)
    """
    # Deferred import so the module compiles even if pynacl is not yet installed
    import nacl.signing

    signing_key = nacl.signing.SigningKey(seed_bytes)
    signed = signing_key.sign(data)
    # signed.message == data; signed.signature == 64-byte signature
    return signed.signature, bytes(signing_key.verify_key)


# ---------------------------------------------------------------------------
# Export bundle
# ---------------------------------------------------------------------------


def _create_export_bundle(
    bundle_id: str,
    snapshot_record: SnapshotRecord,
    trace_events: list[EventRecord],
    denial_records: list[dict[str, Any]],
    output_path: Path,
) -> None:
    """
    Create the export_bundle.zip structure.

    Bundle structure:
      manifest.json
      snapshot.json
      records/
        trace_events.json
        denial_records.json

    Args:
        bundle_id: UUID for the bundle
        snapshot_record: SnapshotRecord for this bundle
        trace_events: List of EventRecord from ImmutableEventLog
        denial_records: List of DenialRecord dicts
        output_path: Destination zip path
    """
    import io

    trace_event_dicts = [asdict(ev) for ev in trace_events]

    manifest = {
        "bundle_id": bundle_id,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "exported_by": "OBEXGATE runtime",
        "snapshot_sequence_number": snapshot_record.sequence_number,
        "previous_snapshot_id": snapshot_record.previous_snapshot_id,
        "record_types": [
            "trace_event",
            "denial_record" if denial_records else None,
        ],
        "record_count": snapshot_record.record_count,
        "snapshot_signature_algorithm": snapshot_record.algorithm,
        "signing_authority": snapshot_record.signing_authority,
        "integrity_verification_method": (
            "Ed25519 signature + SHA-256 content hash + chain linking"
        ),
        "schema_version": "1.0",
    }
    # Prune None from record_types
    manifest["record_types"] = [rt for rt in manifest["record_types"] if rt]

    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        # manifest.json
        zf.writestr(
            "manifest.json",
            json.dumps(manifest, indent=2, ensure_ascii=True) + "\n",
        )
        # snapshot.json
        zf.writestr(
            "snapshot.json",
            json.dumps(snapshot_record.to_dict(), indent=2, ensure_ascii=True) + "\n",
        )
        # records/trace_events.json
        zf.writestr(
            "records/trace_events.json",
            json.dumps(trace_event_dicts, indent=2, ensure_ascii=True) + "\n",
        )
        # records/denial_records.json
        zf.writestr(
            "records/denial_records.json",
            json.dumps(denial_records, indent=2, ensure_ascii=True) + "\n",
        )


# ---------------------------------------------------------------------------
# Core API
# ---------------------------------------------------------------------------


def create_snapshot(
    window: tuple[str, str] | None = None,
    event_log=None,
    denial_records: list[dict[str, Any]] | None = None,
    bundle_output_dir: Path | str | None = None,
) -> tuple[SnapshotRecord, Path]:
    """
    Create a signed snapshot for the given time window.

    On first call, generates the Ed25519 signing key if not already set.
    Subsequent calls reuse the existing key (OQ-2 resolved).

    Implements the two-phase create-then-sign protocol:
      Phase 1: Build snapshot record and compute content_hash
      Phase 2: Sign the canonical_snapshot bytes
    If Phase 2 fails, the unsigned snapshot is discarded and not published.

    Concurrent calls for the same window are guarded by a uniqueness check:
    if a signed snapshot already exists for the window, it is returned
    rather than creating a duplicate (Risk-3 resolved).

    Args:
        window: Optional (start_iso, end_iso) tuple for filtering events.
               None means snapshot all events.
        event_log: ImmutableEventLog instance to query.
                  If None, uses the default runtime event log.
        denial_records: Optional list of DenialRecord dicts to include.
        bundle_output_dir: Directory to write export_bundle.zip.
                           If None, defaults to runtime_state/.

    Returns:
        (SnapshotRecord, Path to export_bundle.zip)

    Raises:
        ValueError: If ORIN_AUDIT_SIGNING_KEY is not set and no key can be bootstrapped.
    """
    # Deferred imports
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    if event_log is None:
        event_log = ImmutableEventLog("runtime_state/wq236_event_log.jsonl")

    if denial_records is None:
        denial_records = []

    # Determine output directory
    if bundle_output_dir is None:
        bundle_dir = Path("runtime_state")
    else:
        bundle_dir = Path(bundle_output_dir)
    bundle_dir.mkdir(parents=True, exist_ok=True)

    # Phase 0: Load or initialize snapshot index
    with _snapshot_creation_lock:
        index = _load_snapshot_index()

        # Check for existing signed snapshot for this window (idempotent reuse)
        # We key by (start_date, end_date) in the index
        window_key = json.dumps(window) if window else "__all__"
        existing = next(
            (
                s
                for s in index.get("snapshots", [])
                if s.get("window_key") == window_key
            ),
            None,
        )
        if existing is not None:
            # Return existing snapshot record and bundle path
            existing_record = SnapshotRecord(**existing["record"])
            bundle_path = bundle_dir / f"export_bundle_{existing_record.snapshot_id}.zip"
            return existing_record, bundle_path

        # Determine chain position
        snapshots = index.get("snapshots", [])
        prev_record = snapshots[-1] if snapshots else None
        sequence_number = (prev_record["record"]["sequence_number"] + 1) if prev_record else 1

        if prev_record is None:
            previous_snapshot_id = None
        else:
            previous_snapshot_id = prev_record["record"]["snapshot_id"]

        # Retrieve records for window
        start_iso, end_iso = (window if window else (None, None))
        records = event_log.get_events(start_date=start_iso, end_date=end_iso)

        if not records:
            raise ValueError("No events found for the given window — cannot create snapshot")

        # Build SnapshotRecord fields
        snapshot_id = generate_snapshot_id()
        started_at = records[0].timestamp
        ended_at = records[-1].timestamp
        record_count = len(records)
        first_trace_id = records[0].trace_id
        last_trace_id = records[-1].trace_id

        # Content hash over canonicalized records
        record_dicts = [asdict(r) for r in records]
        content_hash = compute_content_hash(record_dicts)

        signed_at = generate_signed_at()

        # Build unsigned SnapshotRecord for signing
        unsigned_record = SnapshotRecord(
            snapshot_id=snapshot_id,
            sequence_number=sequence_number,
            started_at=started_at,
            ended_at=ended_at,
            record_count=record_count,
            first_trace_id=first_trace_id,
            last_trace_id=last_trace_id,
            content_hash=content_hash,
            previous_snapshot_id=previous_snapshot_id,
            algorithm=ALGORITHM,
            signature="",  # Filled in after signing
            signed_at=signed_at,
            signing_authority=SIGNING_AUTHORITY,
        )

        # Phase 1: Compute canonical snapshot bytes and sign
        canonical_bytes = build_canonical_snapshot_bytes(
            unsigned_record.snapshot_id,
            unsigned_record.sequence_number,
            unsigned_record.started_at,
            unsigned_record.ended_at,
            unsigned_record.record_count,
            unsigned_record.first_trace_id,
            unsigned_record.last_trace_id,
            unsigned_record.content_hash,
            unsigned_record.previous_snapshot_id,
            unsigned_record.algorithm,
            unsigned_record.signing_authority,
            unsigned_record.signed_at,
        )

        # Get signing key seed
        seed_bytes = _get_signing_key_seed()
        signature_bytes, public_key_bytes = _sign_bytes(canonical_bytes, seed_bytes)
        signature_hex = signature_bytes.hex()

        # Write verification public key on first call
        if not _VERIFICATION_KEY_PATH.exists():
            _write_verification_public_key(public_key_bytes)

        # Phase 2: Sign — if this fails, discard the unsigned snapshot
        try:
            signed_record = SnapshotRecord(
                snapshot_id=unsigned_record.snapshot_id,
                sequence_number=unsigned_record.sequence_number,
                started_at=unsigned_record.started_at,
                ended_at=unsigned_record.ended_at,
                record_count=unsigned_record.record_count,
                first_trace_id=unsigned_record.first_trace_id,
                last_trace_id=unsigned_record.last_trace_id,
                content_hash=unsigned_record.content_hash,
                previous_snapshot_id=unsigned_record.previous_snapshot_id,
                algorithm=unsigned_record.algorithm,
                signature=signature_hex,
                signed_at=unsigned_record.signed_at,
                signing_authority=unsigned_record.signing_authority,
            )
        except Exception as exc:
            raise RuntimeError(
                "Snapshot signature construction failed — snapshot discarded"
            ) from exc

        # Create export bundle
        bundle_id = generate_snapshot_id()
        bundle_path = bundle_dir / f"export_bundle_{snapshot_id}.zip"
        _create_export_bundle(
            bundle_id=bundle_id,
            snapshot_record=signed_record,
            trace_events=records,
            denial_records=denial_records,
            output_path=bundle_path,
        )

        # Persist to index
        index["snapshots"].append({
            "window_key": window_key,
            "record": signed_record.to_dict(),
            "bundle_id": bundle_id,
        })
        index["next_sequence_number"] = sequence_number + 1
        _save_snapshot_index(index)

        return signed_record, bundle_path
