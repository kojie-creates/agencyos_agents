"""
runtime/certification/hash_chain.py — WQ-274.

Append-only hash chain over evidence records.

Thread safety: a single threading.Lock serialises all writes to the chain
store and head file.  Reads (verify_chain) do not acquire the lock because
they operate on a caller-supplied in-memory list.

Dependencies: standard library only.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from src.protocols.runtime.certification.schema import (
    GENESIS_HASH,
    CertificationError,
    CertifiedRecord,
    ChainHead,
)

_log = logging.getLogger(__name__)

_DEFAULT_CHAIN_PATH = (
    Path(__file__).resolve().parents[2]
    / "runtime_state"
    / "evidence_chain.jsonl"
)
_DEFAULT_HEAD_PATH = (
    Path(__file__).resolve().parents[2]
    / "runtime_state"
    / "evidence_chain_head.json"
)


def _sha256(data: str) -> str:
    """Return the SHA-256 hex digest of a UTF-8 string."""
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _canonical_json(d: dict) -> str:
    """Return a deterministic, compact JSON string for hashing."""
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class HashChain:
    """
    Manages an append-only hash chain stored in a JSONL file.

    Constructor args:
        chain_path: Path to the JSONL file holding CertifiedRecord lines.
        head_path:  Path to the JSON file holding the current ChainHead.
    """

    def __init__(
        self,
        chain_path: Optional[Path] = None,
        head_path: Optional[Path] = None,
    ) -> None:
        self._chain_path: Path = chain_path or _DEFAULT_CHAIN_PATH
        self._head_path: Path = head_path or _DEFAULT_HEAD_PATH
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def append(self, record_dict: dict, record_id: str) -> CertifiedRecord:
        """
        Certify a record and append it to the chain.

        Args:
            record_dict: The to_dict() output of the evidence record.
            record_id:   The evidence_id / event_id of the record.

        Returns:
            The newly created CertifiedRecord.

        Raises:
            CertificationError: if the append cannot be written durably.
        """
        with self._lock:
            head = self._read_head()
            previous_hash = head.head_hash if head else GENESIS_HASH
            chain_position = head.chain_length if head else 0

            record_hash = _sha256(_canonical_json(record_dict))
            link_hash = _sha256(previous_hash + record_hash)
            certified_at = datetime.now(timezone.utc).isoformat()

            certified = CertifiedRecord(
                record_id=record_id,
                record_hash=record_hash,
                previous_hash=previous_hash,
                link_hash=link_hash,
                chain_position=chain_position,
                certified_at=certified_at,
            )

            self._write_record(certified)
            new_head = ChainHead(
                head_hash=link_hash,
                chain_length=chain_position + 1,
                updated_at=certified_at,
            )
            self._write_head(new_head)

        return certified

    def get_head(self) -> Optional[ChainHead]:
        """Return the current chain head, or None if the chain is empty."""
        with self._lock:
            return self._read_head()

    @staticmethod
    def verify_chain(records: List[CertifiedRecord]) -> bool:
        """
        Recompute and verify the hash chain over an ordered list of records.

        Args:
            records: CertifiedRecord instances in chain_position order.

        Returns:
            True if the chain is intact; False if any link is broken.
        """
        if not records:
            return True

        # Sort defensively by chain_position.
        sorted_records = sorted(records, key=lambda r: r.chain_position)

        expected_previous = GENESIS_HASH
        for i, rec in enumerate(sorted_records):
            if rec.chain_position != i:
                _log.warning(
                    "HashChain.verify_chain: gap at position %d (found %d)",
                    i,
                    rec.chain_position,
                )
                return False

            # Recompute link_hash from stored previous_hash and record_hash.
            expected_link = _sha256(rec.previous_hash + rec.record_hash)
            if rec.link_hash != expected_link:
                _log.warning(
                    "HashChain.verify_chain: link_hash mismatch at position %d "
                    "record_id=%s",
                    i,
                    rec.record_id,
                )
                return False

            if rec.previous_hash != expected_previous:
                _log.warning(
                    "HashChain.verify_chain: previous_hash mismatch at position %d "
                    "record_id=%s",
                    i,
                    rec.record_id,
                )
                return False

            expected_previous = rec.link_hash

        return True

    # ------------------------------------------------------------------
    # Internal I/O
    # ------------------------------------------------------------------

    def _read_head(self) -> Optional[ChainHead]:
        if not self._head_path.exists():
            return None
        try:
            with open(self._head_path, "r", encoding="utf-8") as fh:
                return ChainHead.from_dict(json.load(fh))
        except Exception:
            _log.exception("HashChain: failed to read head file %s", self._head_path)
            return None

    def _write_record(self, record: CertifiedRecord) -> None:
        try:
            self._chain_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._chain_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record.to_dict()) + "\n")
        except Exception as exc:
            raise CertificationError(
                f"HashChain: failed to write record {record.record_id}"
            ) from exc

    def _write_head(self, head: ChainHead) -> None:
        try:
            self._head_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._head_path.with_suffix(".json.tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(head.to_dict(), fh)
            tmp.replace(self._head_path)
        except Exception as exc:
            raise CertificationError(
                "HashChain: failed to write head file"
            ) from exc
