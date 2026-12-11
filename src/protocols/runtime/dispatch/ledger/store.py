"""
Dispatch Invariant Ledger — append-only filesystem store (WQ-UNI-295.1).

DispatchLedgerStore is strictly append-only:
    - No mutator methods (no update/delete/overwrite/set_/modify_).
    - No override keyword, no bypass parameter, no env-var back door.
    - Every append is schema-validated and WAL-pre-written before primary.

File layout:
    log_path          — JSONL primary log (one entry per line)
    wal_path          — directory of per-entry .wal files (pre-write evidence)
    fallback_path     — optional JSONL fallback used only when primary write
                        fails with OSError; WAL is preserved on fallback.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.protocols.runtime.dispatch.ledger.schema import SchemaError, validate_entry


# WQ-UNI-295.3 §2.2 — ledger audit report dataclass.
@dataclass(frozen=True)
class LedgerAuditReport:
    """Completeness report produced by :meth:`DispatchLedgerStore.audit_completeness`.

    ``passed`` is True iff every tuple is empty AND
    ``witness_separation_verified`` is True.

    - ``wal_residue`` — invariant_ids with residual ``*.wal`` files.
    - ``fallback_spill`` — invariant_ids present in the fallback log but
      absent from the primary log.
    - ``chain_linkage_gaps`` — ``(expected_prev_hash, observed_prev_hash)``
      tuples for chain-linkage violations.
    - ``witness_separation_verified`` — every entry either shows an
      author/signer pubkey split (G1–G7) OR is an allowlisted self-sign
      (G-meta genesis carve-out).
    - ``self_signed_entries`` — invariant_ids whose author pubkey equals
      their signer pubkey. Only ``G-meta`` is allowlisted.
    """

    passed: bool
    wal_residue: Tuple[str, ...]
    fallback_spill: Tuple[str, ...]
    chain_linkage_gaps: Tuple[Tuple[str, str], ...]
    witness_separation_verified: bool
    self_signed_entries: Tuple[str, ...]


# Only entry whose author == signer is allowed per architect design §4.1
# (genesis-paradox carve-out from 295.1 R4).
_SELF_SIGN_ALLOWLIST: frozenset = frozenset({"G-meta"})


class DispatchLedgerStore:
    """Append-only JSONL store with WAL pre-write for dispatch invariant ledger."""

    def __init__(
        self,
        log_path: str | Path,
        wal_path: Optional[str | Path] = None,
        fallback_path: Optional[str | Path] = None,
    ) -> None:
        self._log_path: Path = Path(log_path)
        self._log_path.parent.mkdir(parents=True, exist_ok=True)
        self._fallback_path: Optional[Path] = (
            Path(fallback_path) if fallback_path else None
        )
        self._wal_dir: Path = (
            Path(wal_path) if wal_path else self._log_path.parent / "wal"
        )

    def append_entry(self, entry: Dict[str, Any]) -> str:
        """
        Append a single ledger entry to the log.

        WAL pre-write + primary append + WAL cleanup protocol. Entry is
        schema-validated before any filesystem mutation; if validation
        fails no file is touched.

        Returns the invariant_id of the appended entry.
        """
        validate_entry(entry)

        # WQ-UNI-295.2 §5.2 — purpose-named placeholder guard. Technically
        # redundant with §5.1 regex tightening but kept as a distinct error
        # message for operator legibility.
        if (
            entry["entry_signature"] == ""
            or entry["public_key"] == ""
            or entry["entry_hash"] == ""
        ):
            raise SchemaError(
                f"append_entry rejects unsigned or unhashed entry "
                f"{entry.get('invariant_id', '<unknown>')!r}; entries must "
                f"carry entry_hash, entry_signature, and public_key before append"
            )

        invariant_id = entry["invariant_id"]
        line = json.dumps(entry, ensure_ascii=False) + "\n"

        # Step 1 — WAL pre-write
        self._wal_dir.mkdir(parents=True, exist_ok=True)
        wal_file = self._wal_dir / f"{invariant_id}.wal"
        wal_file.write_text(line, encoding="utf-8")
        with open(wal_file, "a", encoding="utf-8") as wf:
            wf.flush()
            os.fsync(wf.fileno())

        # Step 2 — Primary append
        try:
            with open(self._log_path, "a", encoding="utf-8") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())
        except OSError as primary_exc:
            if self._fallback_path is not None:
                try:
                    self._fallback_path.parent.mkdir(parents=True, exist_ok=True)
                    with open(self._fallback_path, "a", encoding="utf-8") as fb:
                        fb.write(line)
                        fb.flush()
                        os.fsync(fb.fileno())
                except OSError as fallback_exc:
                    raise IOError(
                        f"Primary write failed ({primary_exc}) and fallback "
                        f"write also failed ({fallback_exc}) for "
                        f"invariant_id {invariant_id!r}. "
                        f"WAL entry preserved at {wal_file}"
                    ) from fallback_exc
                # Fallback succeeded — keep WAL as spill evidence.
                return invariant_id
            raise IOError(
                f"Primary write failed for invariant_id {invariant_id!r}; "
                f"no fallback configured. WAL entry preserved at {wal_file}"
            ) from primary_exc

        # Step 3 — WAL cleanup
        try:
            wal_file.unlink()
        except OSError:
            # non-fatal at write time; WAL residue surfaced by audit_completeness() — see WQ-UNI-295.3 §3
            pass

        return invariant_id

    def audit_completeness(self) -> LedgerAuditReport:
        """Return a completeness report for the dispatch invariant ledger.

        Mirrors :meth:`runtime.state.immutable_event_log.ImmutableEventLog.audit_completeness`
        (WQ-UNI-295.3 §2). Non-destructive; no filesystem mutation.

        Sub-checks (design §2.3):
          1. WAL residue — stale ``*.wal`` files under the WAL directory.
          2. Fallback spill — invariant_ids present in fallback but absent
             from primary log.
          3. Chain linkage — walk primary entries; assert each entry's
             ``prev_hash`` equals the previous entry's ``entry_hash``.
          4. Witness separation — compare ``created_by.public_key`` vs
             top-level ``public_key``. Equal = self-signed. Only G-meta is
             allowlisted; any other self-signed entry fails.
        """
        # Check 1 — WAL residue.
        wal_residue: List[str] = []
        if self._wal_dir.exists():
            for wal_file in sorted(self._wal_dir.glob("*.wal")):
                wal_residue.append(wal_file.stem)

        # Check 2 — fallback spill.
        fallback_spill: List[str] = []
        if self._fallback_path is not None and self._fallback_path.exists():
            primary_ids = {e.get("invariant_id") for e in self.get_entries()}
            with open(self._fallback_path, "r", encoding="utf-8") as fb:
                for line in fb:
                    stripped = line.strip()
                    if not stripped:
                        continue
                    try:
                        rec = json.loads(stripped)
                    except json.JSONDecodeError:
                        continue
                    iid = rec.get("invariant_id")
                    if iid and iid not in primary_ids:
                        fallback_spill.append(iid)

        # Check 3 — chain linkage gaps.
        entries = self.get_entries()
        chain_linkage_gaps: List[Tuple[str, str]] = []
        for idx in range(1, len(entries)):
            expected_prev = entries[idx - 1].get("entry_hash", "")
            observed_prev = entries[idx].get("prev_hash", "")
            if observed_prev != expected_prev:
                chain_linkage_gaps.append((expected_prev, observed_prev))

        # Check 4 — witness separation.
        self_signed_entries: List[str] = []
        witness_separation_verified = True
        for entry in entries:
            author_pk = entry.get("created_by", {}).get("public_key", "")
            signer_pk = entry.get("public_key", "")
            if author_pk and author_pk == signer_pk:
                iid = entry.get("invariant_id", "")
                self_signed_entries.append(iid)
                if iid not in _SELF_SIGN_ALLOWLIST:
                    witness_separation_verified = False

        passed = (
            not wal_residue
            and not fallback_spill
            and not chain_linkage_gaps
            and witness_separation_verified
        )
        return LedgerAuditReport(
            passed=passed,
            wal_residue=tuple(wal_residue),
            fallback_spill=tuple(fallback_spill),
            chain_linkage_gaps=tuple(chain_linkage_gaps),
            witness_separation_verified=witness_separation_verified,
            self_signed_entries=tuple(self_signed_entries),
        )

    def get_entries(self) -> List[Dict[str, Any]]:
        """Return all ledger entries in append order."""
        if not self._log_path.exists():
            return []
        entries: List[Dict[str, Any]] = []
        with open(self._log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                entries.append(json.loads(line))
        return entries

    def get_entry(self, invariant_id: str) -> Optional[Dict[str, Any]]:
        """Return the entry with the given invariant_id, or None if absent."""
        for entry in self.get_entries():
            if entry.get("invariant_id") == invariant_id:
                return entry
        return None
