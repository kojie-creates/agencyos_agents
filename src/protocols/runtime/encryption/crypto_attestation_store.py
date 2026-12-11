# WQ-UNI-017
"""Durable append-only store for CryptoAttestationRecord — WQ-UNI-017.

Follows the AttestationStore pattern (runtime/operational_integrity/):
  - append-only JSONL with fsync durability
  - no update or delete methods
  - thread-safe writes via threading.Lock
  - reads do not acquire the lock ( caller-supplied list)

Each record carries a previous_hash / link_hash so that the full chain
can be verified independently of the store's internal state.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from typing import List, Optional

from src.protocols.runtime.encryption.crypto_attestation import (
    CryptoAttestationRecord,
    CryptoOperationType,
    GENESIS_HASH,
)

_DEFAULT_STORE_PATH = (
    Path(__file__).resolve().parents[2]
    / "runtime_state"
    / "crypto_attestation_chain.jsonl"
)


def _sha256(data: str) -> str:
    """Return SHA-256 hex digest of a UTF-8 string."""
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _canonical_json(d: dict) -> str:
    """Deterministic JSON string for hashing."""
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class CryptoAttestationStore:
    """
    Append-only JSONL store for CryptoAttestationRecord.

    Adds cryptographic chaining: each appended record's link_hash covers
    the record contents + the previous record's link_hash, forming a
    tamper-evident chain independent of file integrity.

    Constructor args:
        path: Path to the JSONL file. Defaults to runtime_state/crypto_attestation_chain.jsonl.

    Methods:
        append(record)       — durably append a record with chaining (fsync).
        get_all()            — return all stored records in chain order.
        get_latest()         — return the most recent record, or None.
        verify_chain()       — verify chain integrity (returns bool).
        head_position()      — return current chain length (0 if empty).
    """

    def __init__(self, path: str | os.PathLike | None = None) -> None:
        self._path: Path = Path(path) if path else _DEFAULT_STORE_PATH
        self._lock = threading.Lock()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if not self._path.exists():
            self._path.touch()

    @property
    def path(self) -> Path:
        return self._path

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def append(self, record: CryptoAttestationRecord) -> CryptoAttestationRecord:
        """
        Append a record to the JSONL file with tamper-evident chaining.

        The record's previous_hash is set to the current head link_hash (or
        GENESIS_HASH if the chain is empty). link_hash is computed as
        SHA-256(previous_hash + canonical_record). chain_position is set to
        the next position.
        """
        with self._lock:
            position, prev_link = self._read_head()
            next_position = position + 1
            prev_hash = prev_link if prev_link else GENESIS_HASH

            # Build chained record
            chained = CryptoAttestationRecord(
                attestation_id=record.attestation_id,
                operation=record.operation,
                algorithm=record.algorithm,
                key_id=record.key_id,
                timestamp=record.timestamp,
                proof=record.proof,
                previous_hash=prev_hash,
                link_hash=None,  # computed below
                chain_position=next_position,
                scheme_id=record.scheme_id,
            )

            record_hash = _sha256(_canonical_json(chained.to_dict()))
            link_hash = _sha256(prev_hash + record_hash)

            # Finalise with computed link_hash
            finalised = CryptoAttestationRecord(
                attestation_id=chained.attestation_id,
                operation=chained.operation,
                algorithm=chained.algorithm,
                key_id=chained.key_id,
                timestamp=chained.timestamp,
                proof=chained.proof,
                previous_hash=prev_hash,
                link_hash=link_hash,
                chain_position=next_position,
                scheme_id=chained.scheme_id,
            )

            self._write_record(finalised)
            self._write_head(next_position, link_hash)
            return finalised

    def get_all(self) -> List[CryptoAttestationRecord]:
        """Return all records in chain order."""
        records: List[CryptoAttestationRecord] = []
        with self._lock:
            if not self._path.exists():
                return records
            with open(self._path, "r", encoding="utf-8") as fh:
                for line in fh:
                    s = line.strip()
                    if not s:
                        continue
                    records.append(CryptoAttestationRecord.from_dict(json.loads(s)))
        return sorted(records, key=lambda r: r.chain_position)

    def get_latest(self) -> Optional[CryptoAttestationRecord]:
        """Return the most recent record, or None if the store is empty."""
        records = self.get_all()
        return records[-1] if records else None

    def head_position(self) -> int:
        """Return current chain length (0 if empty)."""
        with self._lock:
            pos, _ = self._read_head()
            return pos

    @staticmethod
    def verify_chain(records: List[CryptoAttestationRecord]) -> bool:
        """
        Verify the integrity of a chain of CryptoAttestationRecords.

        Checks:
          1. Chain positions are contiguous from 0.
          2. previous_hash links match the previous record's link_hash.
          3. Each link_hash recomputes correctly from previous_hash + record_hash.
        """
        if not records:
            return True
        sorted_records = sorted(records, key=lambda r: r.chain_position)
        if sorted_records[0].chain_position != 1:
            return False

        expected_prev = GENESIS_HASH
        for i, rec in enumerate(sorted_records):
            if rec.chain_position != i + 1:
                return False

            if rec.previous_hash != expected_prev:
                return False

            # Recompute record_hash from canonical form (excluding link_hash itself)
            rec_dict = rec.to_dict()
            rec_dict["link_hash"] = None  # exclude link_hash before hashing
            record_hash = _sha256(_canonical_json(rec_dict))
            expected_link = _sha256(rec.previous_hash + record_hash)

            if rec.link_hash != expected_link:
                return False

            expected_prev = rec.link_hash

        return True

    # ------------------------------------------------------------------
    # Internal I/O
    # ------------------------------------------------------------------

    def _read_head(self) -> tuple[int, Optional[str]]:
        """Return (chain_position, link_hash) of the current head, or (0, None)."""
        head_path = self._path.with_suffix(".head.json")
        if not head_path.exists():
            return 0, None
        try:
            with open(head_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return int(data.get("chain_position", 0)), data.get("link_hash")
        except Exception:
            return 0, None

    def _write_record(self, record: CryptoAttestationRecord) -> None:
        try:
            with open(self._path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record.to_dict()) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
        except Exception as exc:
            raise CryptoAttestationStoreError(
                f"Failed to append record {record.attestation_id}"
            ) from exc

    def _write_head(self, position: int, link_hash: str) -> None:
        head_path = self._path.with_suffix(".head.json")
        try:
            tmp = head_path.with_suffix(".json.tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"chain_position": position, "link_hash": link_hash}, fh)
            tmp.replace(head_path)
        except Exception as exc:
            raise CryptoAttestationStoreError(
                "Failed to write chain head"
            ) from exc


class CryptoAttestationStoreError(Exception):
    """Raised when the store encounters an unrecoverable error."""
