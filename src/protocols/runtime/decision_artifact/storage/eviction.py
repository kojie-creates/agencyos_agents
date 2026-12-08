"""Receipt eviction policy + archive + chain anchor (WQ-UNI-3403).

Tamper-core: only fully-synced receipts (acked upstream) may be evicted, and
only as a contiguous prefix by sequence number, excluding the newest
``RETENTION_FLOOR_COUNT`` receipts. Evicted rows are archived to an append-only
cold log and the archive is re-read + count-verified BEFORE any delete; an
archive-verify failure aborts with zero deletes. The store then moves the chain
anchor so ``verify_chain`` re-anchors the live segment.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

# Never evict the newest N receipts, regardless of sync state.
RETENTION_FLOOR_COUNT = 100

_ARCHIVE_NAME = "evicted_receipts.archive.jsonl"


class ArchiveVerificationError(RuntimeError):
    """Raised when the cold archive cannot be confirmed before a delete."""


@dataclass(frozen=True)
class EvictionResult:
    evicted_count: int
    through_sequence: int | None = None
    archive_path: str | None = None


class Evictor:
    """Reclaims disk by evicting the contiguous synced prefix (best-effort).

    ``evict_until`` reclaims as much safely-evictable space as the policy
    permits in one pass; ``target_fraction`` is advisory (the contiguous +
    retention-floor constraints govern how much is freed). If nothing is
    safely evictable it frees nothing — the caller then degrades to the block
    tiers, which is the correct fail-safe.
    """

    def __init__(self, store, *, retention_floor: int = RETENTION_FLOOR_COUNT,
                 archive_path=None) -> None:
        self._store = store
        self._retention_floor = retention_floor
        self._archive_path = (
            Path(archive_path)
            if archive_path is not None
            else store.db_path.parent / _ARCHIVE_NAME
        )

    @property
    def archive_path(self) -> Path:
        return self._archive_path

    def _evictable_prefix(self) -> list[dict]:
        """The contiguous run of evictable synced receipts above the anchor.

        Evictable ⇔ ``status == 'synced'`` AND ``unsynced == 0`` AND the row is
        not within the retention floor (newest N by sequence). Walk stops at the
        first non-evictable row so no chain gaps are created.
        """
        anchor = self._store.get_chain_anchor()
        prev_through = int(anchor["evicted_through_sequence"]) if anchor else 0
        retention_cutoff = self._store.max_sequence() - self._retention_floor

        prefix: list[dict] = []
        for row in self._store.receipts_after_sequence(prev_through):
            if row["sequence_number"] > retention_cutoff:
                break
            if row["status"] != "synced" or row["unsynced"] != 0:
                break
            prefix.append(row)
        return prefix

    def _archive_and_verify(self, rows: list[dict]) -> None:
        """Append rows to the cold archive, then re-read + count-verify them.

        Raises :class:`ArchiveVerificationError` (before any delete) if the
        re-read segment does not match what we intended to archive.
        """
        self._archive_path.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(r, sort_keys=True, default=str) for r in rows]
        with self._archive_path.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")

        expected_ids = [r["receipt_id"] for r in rows]
        with self._archive_path.open("r", encoding="utf-8") as fh:
            archived = [ln for ln in fh.read().splitlines() if ln]
        tail = archived[-len(rows):]
        # Corruption tripwires: unreachable in single-process normal flow (we
        # just appended exactly ``rows``); they fire only on a partial/failed
        # write (e.g. the disk-full condition that triggered eviction) or a
        # concurrent writer. Kept as a hard pre-delete guard.
        if len(tail) != len(rows):  # pragma: no cover - corruption tripwire
            raise ArchiveVerificationError(
                f"archive tail {len(tail)} != intended {len(rows)}"
            )
        got_ids = [json.loads(ln)["receipt_id"] for ln in tail]
        if got_ids != expected_ids:  # pragma: no cover - corruption tripwire
            raise ArchiveVerificationError(
                "archived receipt_ids do not match the segment to evict"
            )

    def evict_until(self, target_fraction: float) -> EvictionResult:
        prefix = self._evictable_prefix()
        if not prefix:
            return EvictionResult(evicted_count=0)

        # Archive + verify BEFORE any delete. Failure aborts with zero deletes.
        self._archive_and_verify(prefix)

        last = prefix[-1]
        anchor = self._store.get_chain_anchor()
        prior_total = int(anchor["evicted_count"]) if anchor else 0
        deleted = self._store.evict_synced_prefix(
            through_sequence=last["sequence_number"],
            anchor_hash=last["receipt_hash"],
            evicted_count_total=prior_total + len(prefix),
        )
        return EvictionResult(
            evicted_count=deleted,
            through_sequence=last["sequence_number"],
            archive_path=str(self._archive_path),
        )
