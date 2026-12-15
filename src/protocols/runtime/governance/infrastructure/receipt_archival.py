"""Receipt archival + restore (WQ-UNI-3297).

See docs/architecture/cluster_5c_memory_archival.md §3.2.

Provides:

- :func:`archive_window` — idempotent gzip JSONL archival of synced+acked
  trust receipts (REQ R4, R5, R6, R7).
- :func:`restore_from_archive` — tamper-checked restore that emits a
  :class:`RestoreReceipt` and preserves original receipt identity (R8, R9).
- :func:`iter_expiring` — read-only expiry iterator with default ``P7D`` lead
  (R10). No deletion API exists in this module (R11).
- :func:`export_index` — deterministic audit export (R12).

Custom exceptions are defined in :mod:`runtime.governance.infrastructure.retention_policy`
and all subclass :class:`ReceiptArchivalError` (R13).

Trust receipt shape is duck-typed: the module reads ``receipt_id``,
``recorded_at`` (falls back to ``generated_at``), ``kind`` (optional;
defaults to ``"action"``), and ``is_synced`` / ``is_acknowledged`` boolean
attributes from each input object. Tests inject a minimal compatible
fixture; production callers will pass adapted :class:`TrustReceipt` objects.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Optional

from src.protocols.runtime.governance.infrastructure.archive_manifest import (
    SCHEMA_VERSION,
    ArchiveIndexEntry,
    ArchiveManifest,
)
from src.protocols.runtime.governance.infrastructure.retention_policy import (
    ArchiveNotFoundError,
    ArchiveTamperError,
    ReceiptArchivalError,
    RetentionPolicy,
    RetentionRegressionError,
    UnsyncedReceiptError,
)
from src.protocols.runtime.governance.infrastructure.store import InfrastructureStore


__all__ = [
    "RestoreReceipt",
    "RestoreResult",
    "archive_window",
    "restore_from_archive",
    "iter_expiring",
    "export_index",
    "parse_iso_duration",
    "receipt_to_payload",
    "payload_to_receipt",
    # Re-export exceptions for convenience.
    "ReceiptArchivalError",
    "RetentionRegressionError",
    "UnsyncedReceiptError",
    "ArchiveTamperError",
    "ArchiveNotFoundError",
]


# ---------------------------------------------------------------------------
# Restore receipt
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RestoreReceipt:
    """Restore audit record (REQ 3297-R9).

    A new ``restore_id`` is minted per restore. Restored receipts retain
    their original ``receipt_id`` and ``recorded_at`` — they are NOT mutated.
    """

    restore_id: str
    archive_path: str
    restorer_id: str
    restored_count: int
    recorded_at: str
    schema_version: str = SCHEMA_VERSION

    def to_dict(self) -> dict:
        return {
            "restore_id": self.restore_id,
            "archive_path": self.archive_path,
            "restorer_id": self.restorer_id,
            "restored_count": self.restored_count,
            "recorded_at": self.recorded_at,
            "schema_version": self.schema_version,
        }


@dataclass(frozen=True)
class RestoreResult:
    """Bundle returned by :func:`restore_from_archive`."""

    receipts: tuple[dict, ...]
    restore_receipt: RestoreReceipt
    manifest: ArchiveManifest


# ---------------------------------------------------------------------------
# Receipt <-> payload adapters (duck-typed)
# ---------------------------------------------------------------------------


def _attr(receipt: Any, name: str, default: Any = None) -> Any:
    """Read an attribute or dict key from a receipt-like object."""
    if isinstance(receipt, dict):
        return receipt.get(name, default)
    return getattr(receipt, name, default)


def receipt_to_payload(receipt: Any) -> dict:
    """Convert a receipt-like object to a JSON-serializable payload.

    Prefers ``for_export()`` then ``to_dict()`` if defined; otherwise
    materializes from known duck-typed attributes.
    """
    for method_name in ("for_export", "to_dict"):
        method = getattr(receipt, method_name, None)
        if callable(method):
            payload = method()
            if isinstance(payload, dict):
                return _coerce_payload(payload, receipt)
    if isinstance(receipt, dict):
        return _coerce_payload(dict(receipt), receipt)
    raise TypeError(
        f"receipt {receipt!r} is not serializable: "
        "no to_dict/for_export and not a dict"
    )


def _coerce_payload(payload: dict, source: Any) -> dict:
    """Ensure required duck-typed fields are present on the payload."""
    if "receipt_id" not in payload:
        rid = _attr(source, "receipt_id")
        if rid is not None:
            payload["receipt_id"] = rid
    if "recorded_at" not in payload:
        recorded = _attr(source, "recorded_at") or payload.get("generated_at") \
            or _attr(source, "generated_at")
        if recorded is not None:
            payload["recorded_at"] = recorded
    if "kind" not in payload:
        kind = _attr(source, "kind")
        if kind is not None:
            payload["kind"] = kind
    return payload


def payload_to_receipt(payload: dict) -> dict:
    """Return the payload as-is (dict). Restoration is data-only.

    Callers needing a typed object reconstruct via their own factory; the
    archival module deliberately stays receipt-shape-agnostic (see module
    docstring).
    """
    return dict(payload)


# ---------------------------------------------------------------------------
# ISO 8601 duration parsing (subset: PnD, PnW, etc.)
# ---------------------------------------------------------------------------


_DURATION_RE = re.compile(
    r"^P(?:(?P<weeks>\d+)W|(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?"
    r"(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?)$"
)


def parse_iso_duration(value: str) -> timedelta:
    """Parse a subset of ISO 8601 durations into a :class:`timedelta`.

    Supports weeks, days, hours, minutes, seconds. Years/months not supported
    (variable length); reject them with :class:`ValueError`.
    """
    if not isinstance(value, str) or not value:
        raise ValueError(f"duration must be a non-empty string; got {value!r}")
    match = _DURATION_RE.match(value)
    if not match:
        raise ValueError(f"unsupported ISO 8601 duration: {value!r}")
    parts = {k: int(v) for k, v in match.groupdict().items() if v is not None}
    if not parts:
        raise ValueError(f"duration {value!r} has no components")
    if "weeks" in parts:
        return timedelta(weeks=parts["weeks"])
    return timedelta(
        days=parts.get("days", 0),
        hours=parts.get("hours", 0),
        minutes=parts.get("minutes", 0),
        seconds=parts.get("seconds", 0),
    )


def _parse_iso_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _is_synced(receipt: Any) -> bool:
    return bool(_attr(receipt, "is_synced", False))


def _is_acked(receipt: Any) -> bool:
    return bool(_attr(receipt, "is_acknowledged", False))


def _validate_sync_ack(receipts: list[Any]) -> None:
    """REQ 3297-R5: every receipt must satisfy is_synced AND is_acknowledged."""
    for idx, r in enumerate(receipts):
        if not _is_synced(r):
            rid = _attr(r, "receipt_id", f"<index {idx}>")
            raise UnsyncedReceiptError(
                f"receipt {rid!r} is not synced; archival rejected pre-write"
            )
        if not _is_acked(r):
            rid = _attr(r, "receipt_id", f"<index {idx}>")
            raise UnsyncedReceiptError(
                f"receipt {rid!r} is not acknowledged; archival rejected pre-write"
            )


# ---------------------------------------------------------------------------
# archive_window
# ---------------------------------------------------------------------------


def _compute_receipt_expiry(
    receipt: Any,
    *,
    created_at: datetime,
    policy: RetentionPolicy,
    dispute_lookup: Optional[Callable[[str], bool]],
) -> datetime:
    """REQ 3297-R6: void/deletion linked to open dispute extends retention.

    Non-void receipts use jurisdiction override (if any) else default. Void or
    deletion receipts linked to an open dispute use ``dispute_extension_days``;
    other void/deletion receipts use ``void_retention_days``.
    """
    kind = _attr(receipt, "kind", "action")
    jurisdiction = _attr(receipt, "jurisdiction")
    if kind in ("void", "deletion"):
        rid = _attr(receipt, "receipt_id", "")
        has_open_dispute = bool(dispute_lookup(rid)) if dispute_lookup else False
        if has_open_dispute:
            return created_at + timedelta(days=policy.dispute_extension_days)
        return created_at + timedelta(days=policy.void_retention_days)
    days = policy.retention_days_for(jurisdiction)
    return created_at + timedelta(days=days)


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_existing_manifest(
    store: InfrastructureStore, window_key: str
) -> Optional[ArchiveManifest]:
    """Return the existing manifest for ``window_key`` if both files exist."""
    archive_path = store.archive_path_for(window_key)
    manifest_path = store.manifest_path_for(window_key)
    if not (archive_path.exists() and manifest_path.exists()):
        return None
    with manifest_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return ArchiveManifest.from_dict(data)


def archive_window(
    receipts: Iterable[Any],
    *,
    window_key: str,
    policy: RetentionPolicy,
    store: Optional[InfrastructureStore] = None,
    dispute_lookup: Optional[Callable[[str], bool]] = None,
    now: Optional[str] = None,
) -> ArchiveManifest:
    """Idempotently archive a batch of synced+acked trust receipts.

    REQ 3297-R4: re-invocation with the same ``window_key`` returns the
    existing manifest WITHOUT rewriting any file. REQ 3297-R5: receipts must
    be sync+ack — failure raises :class:`UnsyncedReceiptError` BEFORE any
    file is written. REQ 3297-R7: ``sha256`` is over gzip bytes.
    """
    if not window_key or not isinstance(window_key, str):
        raise ValueError(f"window_key must be a non-empty string; got {window_key!r}")
    store = store if store is not None else InfrastructureStore()

    existing = _load_existing_manifest(store, window_key)
    if existing is not None:
        return existing

    receipts_list = list(receipts)
    _validate_sync_ack(receipts_list)

    created_at_str = now if now is not None else _now_utc_iso()
    created_at_dt = _parse_iso_dt(created_at_str)

    # Build deterministic JSONL lines and per-receipt expiries.
    payloads: list[dict] = [receipt_to_payload(r) for r in receipts_list]
    lines = [json.dumps(p, sort_keys=True, separators=(",", ":")) for p in payloads]

    if payloads:
        first_receipt_id = payloads[0].get("receipt_id")
        last_receipt_id = payloads[-1].get("receipt_id")
        per_receipt_expiries = [
            _compute_receipt_expiry(
                r,
                created_at=created_at_dt,
                policy=policy,
                dispute_lookup=dispute_lookup,
            )
            for r in receipts_list
        ]
        max_expiry = max(per_receipt_expiries)
    else:
        first_receipt_id = None
        last_receipt_id = None
        max_expiry = created_at_dt + timedelta(days=policy.default_days)

    archive_path = store.write_gzip_jsonl(window_key, lines)
    gzip_bytes = store.read_gzip_bytes(archive_path)
    sha256_hex = hashlib.sha256(gzip_bytes).hexdigest()

    manifest = ArchiveManifest(
        window_key=window_key,
        created_at=created_at_str,
        record_count=len(payloads),
        archive_path=str(archive_path),
        manifest_path=str(store.manifest_path_for(window_key)),
        sha256=sha256_hex,
        policy_snapshot=policy.to_snapshot(),
        first_receipt_id=first_receipt_id,
        last_receipt_id=last_receipt_id,
    )

    manifest_path = store.manifest_path_for(window_key)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8") as f:
        json.dump(manifest.to_dict(), f, sort_keys=True, indent=2)

    index_entry = ArchiveIndexEntry(
        window_key=window_key,
        archive_path=str(archive_path),
        created_at=created_at_str,
        expires_at=max_expiry.isoformat(),
        manifest_sha256=sha256_hex,
        record_count=len(payloads),
    )
    store.append_archive_index(index_entry.to_dict())

    return manifest


# ---------------------------------------------------------------------------
# restore_from_archive
# ---------------------------------------------------------------------------


def restore_from_archive(
    archive_path: str | Path,
    *,
    restorer_id: str,
    store: Optional[InfrastructureStore] = None,
    now: Optional[str] = None,
) -> RestoreResult:
    """Read archive + manifest, verify sha256, return receipts + restore receipt.

    REQ 3297-R8: sha256 mismatch raises :class:`ArchiveTamperError`. No
    receipts yielded, no restore receipt appended.

    REQ 3297-R9: on success a :class:`RestoreReceipt` is appended to
    ``restores.jsonl`` and returned in :class:`RestoreResult`. Restored
    receipt payloads preserve their original ``receipt_id`` and
    ``recorded_at``.
    """
    if not restorer_id:
        raise ValueError("restorer_id must be non-empty")
    store = store if store is not None else InfrastructureStore()
    archive_path = Path(archive_path)
    if not archive_path.exists():
        raise ArchiveNotFoundError(f"archive not found: {archive_path}")

    # Derive sibling manifest path from the archive filename (.jsonl.gz -> .manifest.json).
    name = archive_path.name
    if not name.endswith(".jsonl.gz"):
        raise ArchiveNotFoundError(
            f"archive_path {archive_path} does not end with .jsonl.gz"
        )
    window_key = name[: -len(".jsonl.gz")]
    manifest_path = archive_path.parent / f"{window_key}.manifest.json"
    if not manifest_path.exists():
        raise ArchiveNotFoundError(f"manifest not found: {manifest_path}")

    with manifest_path.open("r", encoding="utf-8") as f:
        manifest = ArchiveManifest.from_dict(json.load(f))

    gzip_bytes = store.read_gzip_bytes(archive_path)
    actual_sha = hashlib.sha256(gzip_bytes).hexdigest()
    if actual_sha != manifest.sha256:
        raise ArchiveTamperError(
            f"sha256 mismatch for {archive_path}: "
            f"expected {manifest.sha256}, got {actual_sha}"
        )

    # Decompress + parse lines (only after integrity verified).
    decompressed = gzip.decompress(gzip_bytes).decode("utf-8")
    payloads = tuple(
        json.loads(line) for line in decompressed.splitlines() if line.strip()
    )

    restore_receipt = RestoreReceipt(
        restore_id=str(uuid.uuid4()),
        archive_path=str(archive_path),
        restorer_id=restorer_id,
        restored_count=len(payloads),
        recorded_at=now if now is not None else _now_utc_iso(),
    )
    store.append_restore_receipt(restore_receipt.to_dict())

    return RestoreResult(
        receipts=payloads,
        restore_receipt=restore_receipt,
        manifest=manifest,
    )


# ---------------------------------------------------------------------------
# iter_expiring + export_index
# ---------------------------------------------------------------------------


def iter_expiring(
    index_entries: Iterable[ArchiveIndexEntry | dict],
    now: str,
    lead: str = "P7D",
) -> Iterator[ArchiveIndexEntry]:
    """Yield index entries whose ``expires_at <= now + lead`` (REQ 3297-R10)."""
    now_dt = _parse_iso_dt(now)
    lead_td = parse_iso_duration(lead)
    cutoff = now_dt + lead_td
    for raw in index_entries:
        entry = (
            raw
            if isinstance(raw, ArchiveIndexEntry)
            else ArchiveIndexEntry.from_dict(raw)
        )
        if _parse_iso_dt(entry.expires_at) <= cutoff:
            yield entry


def export_index(
    *,
    since: str | None = None,
    store: Optional[InfrastructureStore] = None,
    now: Optional[str] = None,
) -> dict:
    """Deterministic audit export of the archive index (REQ 3297-R12).

    Entries are sorted by ``created_at``. Optional ``since`` filter returns
    only entries with ``created_at >= since``.
    """
    store = store if store is not None else InfrastructureStore()
    raw_entries = list(store.iter_archive_index())
    if since is not None:
        since_dt = _parse_iso_dt(since)
        raw_entries = [
            e for e in raw_entries if _parse_iso_dt(e["created_at"]) >= since_dt
        ]
    raw_entries.sort(key=lambda e: e["created_at"])
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": now if now is not None else _now_utc_iso(),
        "entries": raw_entries,
    }
