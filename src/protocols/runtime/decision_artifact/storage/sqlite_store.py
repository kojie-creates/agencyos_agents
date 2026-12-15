"""SQLite-backed local trust receipt store.

WQ-UNI-3296 / 3272 / 3402. Primary persistent store for local trust
receipts. Wraps a single SQLite connection in WAL mode with append-only
triggers plus a hash-chained sequence-numbered receipt table.

WQ-UNI-3402 adds optional SQLCipher full-DB encryption, OS keychain key
handling, OS-FDE fallback detection, and per-field AES-GCM encryption
for ``decision_reason`` and ``payload``. All four are opt-in; the default
constructor signature still produces a plaintext store (backward-compat
with WQ-UNI-3296 MVP).
"""
from __future__ import annotations

import json
import logging
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from src.protocols.runtime.decision_artifact.storage.field_crypto import (
    decrypt_field,
    encrypt_field,
)
from src.protocols.runtime.decision_artifact.storage.fde_probe import os_fde_detected
from src.protocols.runtime.decision_artifact.storage.hash_chain import ReceiptHashChain
from src.protocols.runtime.decision_artifact.storage.keychain import (
    ACCOUNT_DB_KEY,
    ACCOUNT_FIELD_ROOT,
    SERVICE,
    KeychainBackend,
)
from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptStatus,
)
from src.protocols.runtime.decision_artifact.storage.sequence_counter import SequenceCounter

_log = logging.getLogger(__name__)


_SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# Field-encryption salt labels — must match field_crypto envelope contract.
_FIELD_REASON = b"decision_reason"
_FIELD_PAYLOAD = b"payload"


class AppendOnlyViolation(RuntimeError):
    """Raised when a SQLite trigger rejects an UPDATE/DELETE."""


class EncryptionUnavailable(RuntimeError):
    """Raised when an encryption key is supplied but no backend can honor it."""


class EncryptionKeyMismatch(RuntimeError):
    """Raised when a SQLCipher DB is opened with the wrong key."""


class EncryptionModeError(RuntimeError):
    """Raised when an operation requires a different encryption mode."""


def sqlcipher_available() -> bool:
    """True iff pysqlcipher3 / sqlcipher3 is importable AND functional.

    Probes by importing and opening a transient in-memory cipher DB.
    Returns False on any ImportError or operational failure.
    """
    try:
        import pysqlcipher3.dbapi2 as _cipher  # type: ignore[import-not-found]
    except ImportError:
        try:
            import sqlcipher3 as _cipher  # type: ignore[import-not-found, no-redef]
        except ImportError:
            return False
    try:  # pragma: no cover - requires pysqlcipher3 (not locked)
        conn = _cipher.connect(":memory:")
        conn.execute("PRAGMA key = 'probe'")
        conn.execute("SELECT count(*) FROM sqlite_master")
        conn.close()
    except Exception:  # pragma: no cover - requires pysqlcipher3 (not locked)
        return False
    return True  # pragma: no cover - requires pysqlcipher3 (not locked)


def encryption_mode(
    *,
    encryption_key: bytes | None,
    field_encryption: bool,
) -> Literal["sqlcipher", "os_fde", "per_field", "plaintext"]:
    """Pure function — what mode :class:`LocalReceiptStore` would enter."""
    if encryption_key is None:
        return "plaintext"
    if sqlcipher_available():  # pragma: no cover - SQLCipher-only branch
        return "sqlcipher"
    if os_fde_detected():
        return "os_fde"
    if field_encryption:
        return "per_field"
    raise EncryptionUnavailable(
        "encryption_key supplied but no SQLCipher, no OS-FDE, and field_encryption=False"
    )


class LocalReceiptStore:
    """SQLite-backed store + sequence allocator + hash chain.

    Use as a context manager or call :meth:`close` explicitly. Concurrent
    writers are not supported; the store assumes a single owning process.
    """

    def __init__(
        self,
        db_path: Path | str,
        *,
        chain: Optional[ReceiptHashChain] = None,
        encryption_key: bytes | None = None,
        keychain: KeychainBackend | None = None,
        field_encryption: bool = False,
        exhaustion_monitor: "object | None" = None,
    ) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        # WQ-UNI-3555: optional storage-exhaustion gate. When provided, every
        # write_receipt is enforced against the 5-tier ladder (WQ-UNI-3403)
        # before persisting; reclaim fires at the evict tier via the monitor's
        # evictor. None (default) == no enforcement, byte-identical to before.
        self._exhaustion_monitor = exhaustion_monitor

        # Resolve encryption key from keychain if requested.
        if encryption_key is None and keychain is not None:
            existing = keychain.get_key(SERVICE, ACCOUNT_DB_KEY)
            if existing is None:
                encryption_key = secrets.token_bytes(32)
                keychain.set_key(SERVICE, ACCOUNT_DB_KEY, encryption_key)
            else:
                encryption_key = existing

        self._encryption_key = encryption_key
        self._field_encryption = field_encryption
        self._keychain = keychain
        self._field_root_key: bytes | None = None
        self._mode: Literal["sqlcipher", "os_fde", "per_field", "plaintext"]

        if encryption_key is None:
            self._mode = "plaintext"
            self._conn = sqlite3.connect(
                str(self._db_path),
                isolation_level=None,
                check_same_thread=False,
            )
        else:
            self._mode = encryption_mode(
                encryption_key=encryption_key,
                field_encryption=field_encryption,
            )
            if self._mode == "sqlcipher":  # pragma: no cover - SQLCipher-only branch
                self._conn = self._open_sqlcipher(encryption_key)
            else:
                if self._mode == "os_fde":
                    _log.warning(
                        "SQLCipher unavailable; relying on OS-level disk encryption"
                    )
                self._conn = sqlite3.connect(
                    str(self._db_path),
                    isolation_level=None,
                    check_same_thread=False,
                )

        if field_encryption:
            self._field_root_key = self._resolve_field_root_key(encryption_key, keychain)

        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.execute("PRAGMA busy_timeout = 5000")
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._init_schema()
        self._sequence = SequenceCounter(self._conn)
        self._sequence.initialize()
        # Reconcile counter with MAX(sequence_number) per 3272 §5.
        cur = self._conn.execute(
            "SELECT COALESCE(MAX(sequence_number), 0) FROM trust_receipts"
        )
        max_seq = int(cur.fetchone()[0])
        self._sequence.reconcile_with_max(max_seq)
        self._chain = chain or ReceiptHashChain()

    # ---------------------------------------------------------- encryption
    def _open_sqlcipher(self, key: bytes):  # pragma: no cover - requires pysqlcipher3
        """Open the SQLCipher connection and issue ``PRAGMA key`` first.

        PRAGMA ordering invariant (WQ-UNI-3402 §4): ``PRAGMA key`` must
        precede any other PRAGMA. We verify the key by selecting from
        ``sqlite_master``; a failure surfaces as :class:`EncryptionKeyMismatch`.
        """
        try:
            import pysqlcipher3.dbapi2 as _cipher  # type: ignore[import-not-found]
        except ImportError:
            import sqlcipher3 as _cipher  # type: ignore[import-not-found, no-redef]
        conn = _cipher.connect(
            str(self._db_path),
            isolation_level=None,
            check_same_thread=False,
        )
        conn.execute(f"PRAGMA key = \"x'{key.hex()}'\"")
        conn.execute("PRAGMA cipher_compatibility = 4")
        try:
            conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
        except Exception as exc:
            conn.close()
            raise EncryptionKeyMismatch("wrong key or non-cipher DB") from exc
        return conn

    def _resolve_field_root_key(
        self,
        encryption_key: bytes | None,
        keychain: KeychainBackend | None,
    ) -> bytes:
        """Resolve or generate the per-field-encryption root key."""
        if keychain is not None:
            existing = keychain.get_key(SERVICE, ACCOUNT_FIELD_ROOT)
            if existing is not None:
                return existing
            fresh = secrets.token_bytes(32)
            keychain.set_key(SERVICE, ACCOUNT_FIELD_ROOT, fresh)
            return fresh
        # No keychain — derive from the DB key (deterministic, single-process).
        if encryption_key is None:
            raise EncryptionUnavailable(
                "field_encryption=True requires either a keychain or an encryption_key"
            )
        return encryption_key  # HKDF salt diversifies per field.

    def encryption_mode(self) -> str:
        """Active mode for this instance."""
        return self._mode

    def rotate_key(
        self,
        new_key: bytes,
        *,
        keychain: KeychainBackend | None = None,
    ) -> None:
        """Rotate the SQLCipher master key. Archives the old key if a keychain
        is provided. Raises :class:`EncryptionModeError` outside sqlcipher mode.
        """
        if self._mode != "sqlcipher":
            raise EncryptionModeError(
                f"rotate_key requires sqlcipher mode (current: {self._mode})"
            )
        kc = keychain or self._keychain  # pragma: no cover - SQLCipher-only branch
        if kc is not None and self._encryption_key is not None:  # pragma: no cover
            stamp = datetime.now(timezone.utc).isoformat()  # pragma: no cover
            kc.set_key(  # pragma: no cover
                SERVICE, f"{ACCOUNT_DB_KEY}:archived:{stamp}", self._encryption_key
            )
            kc.set_key(SERVICE, ACCOUNT_DB_KEY, new_key)  # pragma: no cover
        self._conn.execute(f"PRAGMA rekey = \"x'{new_key.hex()}'\"")  # pragma: no cover
        self._encryption_key = new_key  # pragma: no cover

    # --------------------------------------------------------------- schema
    def _init_schema(self) -> None:
        ddl = _SCHEMA_PATH.read_text(encoding="utf-8")
        self._conn.executescript(ddl)

    # ---------------------------------------------------------------- writes
    def write_receipt(self, receipt: LocalReceipt) -> tuple[int, str]:
        """Insert ``receipt``, allocating sequence + chain hash atomically.

        Returns ``(sequence_number, receipt_hash)``.

        WQ-UNI-3555: when an exhaustion monitor is configured, the write is
        gated by the 5-tier ladder BEFORE the transaction begins — a blocked
        write raises :class:`StorageExhaustedError` and advances nothing (no
        sequence allocation, no row).
        """
        if self._exhaustion_monitor is not None:
            self._exhaustion_monitor.enforce_write_allowed(receipt)
        try:
            self._conn.execute("BEGIN IMMEDIATE")
            sequence_number = self._sequence.next_value()
            previous_hash = self._latest_hash_unsafe()
            receipt_hash = self._chain.compute(
                receipt,
                sequence_number=sequence_number,
                previous_receipt_hash=previous_hash,
            )
            # Per-field encryption: applied AFTER chain hash is computed so
            # the chain is over plaintext and survives mode toggles (3402 §7).
            stored_reason = receipt.decision_reason
            if self._field_encryption and self._field_root_key is not None:
                stored_reason = encrypt_field(
                    _FIELD_REASON,
                    receipt.decision_reason,
                    receipt.receipt_id.encode("utf-8"),
                    root_key=self._field_root_key,
                )
            self._conn.execute(
                """
                INSERT INTO trust_receipts (
                    receipt_id, layer_id, sequence_number, parent_receipt_id,
                    action_hash, action_type, decision, decision_reason,
                    timestamp, policy_version, policy_hash, consent_hash,
                    evidence_origin, status, provisional, offline, unsynced,
                    sync_deadline, user_override, evaluator_id, device_site_id,
                    previous_receipt_hash, receipt_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt.receipt_id,
                    receipt.layer_id,
                    sequence_number,
                    receipt.parent_receipt_id,
                    receipt.action_hash,
                    receipt.action_type,
                    receipt.decision.value,
                    stored_reason,
                    receipt.timestamp,
                    receipt.policy_version,
                    receipt.policy_hash,
                    receipt.consent_hash,
                    receipt.evidence_origin,
                    receipt.status.value,
                    1 if receipt.provisional else 0,
                    1 if receipt.offline else 0,
                    1 if receipt.unsynced else 0,
                    receipt.sync_deadline,
                    1 if receipt.user_override else 0,
                    receipt.evaluator_id,
                    receipt.device_site_id,
                    previous_hash,
                    receipt_hash,
                ),
            )
            self._conn.execute("COMMIT")
            return sequence_number, receipt_hash
        except Exception:
            self._conn.execute("ROLLBACK")
            raise

    # Legal status transitions (3272 §4). synced + voided are terminal.
    _TRANSITION_MAP: dict[ReceiptStatus, set[ReceiptStatus]] = {
        ReceiptStatus.draft: {ReceiptStatus.local_provisional},
        ReceiptStatus.local_provisional: {
            ReceiptStatus.stale,
            ReceiptStatus.voided,
            ReceiptStatus.synced,
            ReceiptStatus.rejected,
            ReceiptStatus.conflicted,
        },
        ReceiptStatus.stale: {ReceiptStatus.local_provisional, ReceiptStatus.voided},
        ReceiptStatus.rejected: {ReceiptStatus.local_provisional},
        ReceiptStatus.conflicted: {ReceiptStatus.local_provisional},
    }

    def transition_status(
        self,
        receipt_id: str,
        new_status: ReceiptStatus,
        *,
        reason: str = "",
    ) -> dict:
        """Record a status transition via the audit-journal pattern.

        Validates the transition against the legal state machine, records
        old→new status in ``evidence_queue`` as an auditable event, and
        updates the row for draft→X transitions (which the append-only
        trigger permits). Non-draft transitions are recorded in the queue
        only — the row stays at its current status per 3272 §4.

        Returns ``{receipt_id, old_status, new_status, reason}``.
        """
        row = self.get_receipt(receipt_id)
        if row is None:
            raise ValueError(f"receipt {receipt_id!r} not found")

        old_status = self._effective_status(receipt_id)
        if new_status not in self._TRANSITION_MAP.get(old_status, set()):
            raise ValueError(
                f"Illegal transition: {old_status.value} -> {new_status.value}"
            )

        payload = json.dumps(
            {
                "receipt_id": receipt_id,
                "old_status": old_status.value,
                "new_status": new_status.value,
                "reason": reason,
            },
            sort_keys=True,
        )
        self.append_queue_event(
            queue_entry_id=str(uuid.uuid4()),
            event_type="sync",
            payload=payload,
            receipt_id=receipt_id,
        )

        # Draft→X: row update is allowed by the append-only trigger.
        if old_status == ReceiptStatus.draft:
            self._conn.execute(
                "UPDATE trust_receipts SET status = ? WHERE receipt_id = ?",
                (new_status.value, receipt_id),
            )

        return {
            "receipt_id": receipt_id,
            "old_status": old_status.value,
            "new_status": new_status.value,
            "reason": reason,
        }

    def _effective_status(self, receipt_id: str) -> ReceiptStatus:
        """Derive effective status from evidence_queue audit journal.

        Latest ``event_type='sync'`` entry carries the authoritative status.
        Falls back to the row status when no transitions have been recorded.
        """
        cur = self._conn.execute(
            "SELECT queue_entry_id, payload FROM evidence_queue "
            "WHERE receipt_id = ? AND event_type = 'sync' "
            "ORDER BY rowid DESC LIMIT 1",
            (receipt_id,),
        )
        row = cur.fetchone()
        if row:
            raw_payload = row["payload"]
            if (
                self._field_encryption
                and self._field_root_key is not None
                and isinstance(raw_payload, (bytes, bytearray))
            ):
                raw_payload = decrypt_field(
                    _FIELD_PAYLOAD,
                    bytes(raw_payload),
                    row["queue_entry_id"].encode("utf-8"),
                    root_key=self._field_root_key,
                )
            payload = json.loads(raw_payload)
            ns = payload.get("new_status")
            if ns:
                return ReceiptStatus(ns)
        r = self.get_receipt(receipt_id)
        if r is not None:
            return ReceiptStatus(r["status"])
        return ReceiptStatus.draft

    def mark_synced(self, receipt_id: str) -> None:
        """Transition a receipt to ``synced``. Triggers reject if non-draft.

        Status transitions on non-draft receipts are intentionally
        rejected by the append-only trigger; this method exists so callers
        get a clear exception path. Production lifecycle transitions are
        recorded via :meth:`append_queue_event` per the audit-journal
        pattern (3272 §4).
        """
        try:
            self._conn.execute(
                "UPDATE trust_receipts SET status = ? WHERE receipt_id = ?",
                (ReceiptStatus.synced.value, receipt_id),
            )
        except sqlite3.IntegrityError as exc:
            raise AppendOnlyViolation(str(exc)) from exc

    def append_queue_event(
        self,
        *,
        queue_entry_id: str,
        event_type: str,
        payload: str,
        receipt_id: Optional[str] = None,
        priority: int = 0,
    ) -> None:
        stored_payload: str | bytes = payload
        if self._field_encryption and self._field_root_key is not None:
            stored_payload = encrypt_field(
                _FIELD_PAYLOAD,
                payload,
                queue_entry_id.encode("utf-8"),
                root_key=self._field_root_key,
            )
        self._conn.execute(
            """
            INSERT INTO evidence_queue (
                queue_entry_id, receipt_id, event_type, payload, priority
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (queue_entry_id, receipt_id, event_type, stored_payload, priority),
        )

    # ----------------------------------------------------------------- reads
    def get_receipt(self, receipt_id: str) -> Optional[dict]:
        cur = self._conn.execute(
            "SELECT * FROM trust_receipts WHERE receipt_id = ?", (receipt_id,)
        )
        row = cur.fetchone()
        if row is None:
            return None
        out = dict(row)
        if self._field_encryption and self._field_root_key is not None:
            reason = out.get("decision_reason")
            if isinstance(reason, (bytes, bytearray)):
                out["decision_reason"] = decrypt_field(
                    _FIELD_REASON,
                    bytes(reason),
                    receipt_id.encode("utf-8"),
                    root_key=self._field_root_key,
                )
        return out

    def list_pending_sync(self) -> list[dict]:
        cur = self._conn.execute(
            "SELECT * FROM trust_receipts WHERE unsynced = 1 "
            "ORDER BY sequence_number"
        )
        return [dict(r) for r in cur.fetchall()]

    def count_receipts(self) -> int:
        cur = self._conn.execute("SELECT COUNT(*) FROM trust_receipts")
        return int(cur.fetchone()[0])

    def current_sequence(self) -> int:
        return self._sequence.current()

    # ------------------------------------------------------------- eviction
    @property
    def db_path(self) -> Path:
        """Filesystem path of the backing SQLite database."""
        return self._db_path

    def get_chain_anchor(self) -> Optional[dict]:
        """Return the chain-anchor row (``None`` until any eviction occurs)."""
        cur = self._conn.execute(
            "SELECT evicted_through_sequence, anchor_hash, evicted_count, "
            "last_eviction_at FROM chain_anchor WHERE id = 1"
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None

    def receipts_after_sequence(self, sequence: int) -> list[dict]:
        """All receipt rows with ``sequence_number > sequence``, ascending."""
        cur = self._conn.execute(
            "SELECT * FROM trust_receipts WHERE sequence_number > ? "
            "ORDER BY sequence_number",
            (sequence,),
        )
        return [dict(r) for r in cur.fetchall()]

    def max_sequence(self) -> int:
        """Highest assigned ``sequence_number`` (0 when the table is empty)."""
        cur = self._conn.execute(
            "SELECT COALESCE(MAX(sequence_number), 0) FROM trust_receipts"
        )
        return int(cur.fetchone()[0])

    def evict_synced_prefix(
        self,
        *,
        through_sequence: int,
        anchor_hash: str,
        evicted_count_total: int,
    ) -> int:
        """Delete the synced prefix ``(prev_anchor, through_sequence]`` and move
        the chain anchor. Returns the number of rows deleted.

        Caller MUST have archived + verified the segment first. The delete is
        guarded by the append-only trigger (synced-only) as defence in depth.
        Runs ``VACUUM`` after commit so freed pages are returned to the OS —
        row deletion alone does not shrink the SQLite file.
        """
        prev_through = 0
        anchor = self.get_chain_anchor()
        if anchor is not None:
            prev_through = int(anchor["evicted_through_sequence"])
        try:
            self._conn.execute("BEGIN IMMEDIATE")
            cur = self._conn.execute(
                "DELETE FROM trust_receipts "
                "WHERE sequence_number > ? AND sequence_number <= ? "
                "AND status = 'synced'",
                (prev_through, through_sequence),
            )
            deleted = cur.rowcount
            self._conn.execute(
                "INSERT INTO chain_anchor "
                "(id, evicted_through_sequence, anchor_hash, evicted_count) "
                "VALUES (1, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "evicted_through_sequence = excluded.evicted_through_sequence, "
                "anchor_hash = excluded.anchor_hash, "
                "evicted_count = excluded.evicted_count, "
                "last_eviction_at = datetime('now')",
                (through_sequence, anchor_hash, evicted_count_total),
            )
            self._conn.execute("COMMIT")
        except Exception:  # pragma: no cover - defensive: mid-txn SQL failure rollback
            self._conn.execute("ROLLBACK")
            raise
        # VACUUM cannot run inside a transaction; reclaim file bytes now.
        # In WAL mode VACUUM's rewrite lands in the WAL, so checkpoint+truncate
        # to return the freed bytes to the OS (the file-size probe sees it).
        self._conn.execute("VACUUM")
        self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return deleted

    def verify_chain(self) -> list[str]:
        """Recompute chain hashes; return list of receipt_ids with mismatches.

        Empty list = chain intact. Anchor-aware: when receipts have been
        evicted, the walk starts from the recorded ``anchor_hash`` over the
        live segment (``sequence_number > evicted_through_sequence``), so the
        live chain still verifies and live-row tampering is still detected.
        """
        anchor = self.get_chain_anchor()
        if anchor is not None:
            cur = self._conn.execute(
                "SELECT * FROM trust_receipts WHERE sequence_number > ? "
                "ORDER BY sequence_number",
                (anchor["evicted_through_sequence"],),
            )
            previous_hash: Optional[str] = anchor["anchor_hash"]
        else:
            cur = self._conn.execute(
                "SELECT * FROM trust_receipts ORDER BY sequence_number"
            )
            previous_hash = None
        bad: list[str] = []
        for row in cur.fetchall():
            r = dict(row)
            # Rebuild a transient LocalReceipt-like surface for hash check.
            class _Shim:
                pass

            shim = _Shim()
            shim.receipt_id = r["receipt_id"]
            shim.action_hash = r["action_hash"]
            shim.decision = r["decision"]
            shim.timestamp = r["timestamp"]
            shim.policy_version = r["policy_version"]
            shim.consent_hash = r["consent_hash"]
            shim.status = r["status"]
            shim.provisional = bool(r["provisional"])
            shim.offline = bool(r["offline"])
            expected = self._chain.compute(
                shim,  # type: ignore[arg-type]
                sequence_number=r["sequence_number"],
                previous_receipt_hash=previous_hash,
            )
            if expected != r["receipt_hash"]:
                bad.append(r["receipt_id"])
            previous_hash = r["receipt_hash"]
        return bad

    # ----------------------------------------------------------------- utils
    def _latest_hash_unsafe(self) -> Optional[str]:
        cur = self._conn.execute(
            "SELECT receipt_hash FROM trust_receipts "
            "ORDER BY sequence_number DESC LIMIT 1"
        )
        row = cur.fetchone()
        return row[0] if row else None

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "LocalReceiptStore":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()
