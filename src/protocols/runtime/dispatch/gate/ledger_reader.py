"""
Pre-Dispatch EVF Gate — cached genesis loader (WQ-UNI-295.2 §3).

:class:`LedgerReader` reads ``runtime_state/dispatch_ledger/ledger.jsonl``,
chain-verifies every entry via :func:`chain.verify_entry`, and pins each
entry's ``public_key`` against the on-disk public-key registry at
``context/governance/dispatch_ledger_keys/<role>-<key_id>.pub``. Loads
are cached per-reader and revalidated on ``ledger.jsonl`` mtime change.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Dict, List, Optional

from src.protocols.runtime.dispatch.gate.rejection import LedgerUnavailable, LedgerUnsigned
from src.protocols.runtime.dispatch.ledger.chain import verify_entry
from src.protocols.runtime.dispatch.ledger.schema import SchemaError, validate_entry
from src.protocols.runtime.dispatch.ledger.store import (
    DispatchLedgerStore,
    LedgerAuditReport,
)


_SELF_SIGN_ALLOWLIST: frozenset = frozenset({"G-meta"})

# Pubkey-registry filename pattern: ``<role>-<key_id>.pub``. Role may
# contain underscores (e.g. ``product_steward``). Key id is opaque.
_PUBKEY_FILENAME_PATTERN = re.compile(r"^(?P<role>[a-z0-9_]+)-(?P<key_id>[A-Za-z0-9]+)\.pub$")


class UnknownInvariant(LookupError):
    """Raised when a caller asks for a custody record of an invariant id
    that is not present on the chain-verified ledger."""


@dataclass(frozen=True)
class CustodyRecord:
    """Chain-of-custody projection of a single ledger entry (WQ-UNI-295.3 §5.2)."""

    invariant_id: str
    chain_position: int
    author_role: str
    author_public_key: str
    signer_role: str
    signer_public_key: str
    entry_hash: str
    prev_hash: str
    entry_signature: str
    created_at: str
    witness_separated: bool
    self_signed_carve_out: bool


_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_LEDGER_PATH: Path = (
    _REPO_ROOT / "runtime_state" / "dispatch_ledger" / "ledger.jsonl"
)
DEFAULT_PUBKEY_DIR: Path = (
    _REPO_ROOT / "context" / "governance" / "dispatch_ledger_keys"
)


class LedgerReader:
    """Load + verify + cache the signed dispatch invariant ledger.

    A single reader instance owns its own cache. Override the ledger
    path and/or public-key directory by construction; tests should
    instantiate fresh readers with ``tmp_path``-bound paths rather than
    mutate the module-level default reader.
    """

    def __init__(
        self,
        log_path: Optional[Path] = None,
        *,
        pubkey_dir: Optional[Path] = None,
    ) -> None:
        self._log_path: Path = Path(log_path) if log_path else DEFAULT_LEDGER_PATH
        self._pubkey_dir: Path = Path(pubkey_dir) if pubkey_dir else DEFAULT_PUBKEY_DIR
        self._cache: Optional[List[Dict]] = None
        self._cache_mtime_ns: Optional[int] = None
        self._completeness_report: Optional[LedgerAuditReport] = None
        self._pubkey_to_role: Optional[Dict[str, str]] = None
        self._lock = Lock()

    def _load_pubkey_role_registry(self) -> Dict[str, str]:
        """Build ``pubkey → role`` map from the on-disk registry.

        Each file must match ``<role>-<key_id>.pub`` and contain 64 lowercase
        hex chars. Any non-conforming file raises :class:`LedgerUnavailable`.
        Cached after first successful load.
        """
        if self._pubkey_to_role is not None:
            return self._pubkey_to_role
        if not self._pubkey_dir.exists():
            raise LedgerUnavailable(
                f"public-key registry directory not found at "
                f"{self._pubkey_dir}"
            )
        mapping: Dict[str, str] = {}
        for path in sorted(self._pubkey_dir.glob("*.pub")):
            match = _PUBKEY_FILENAME_PATTERN.match(path.name)
            if not match:
                raise LedgerUnavailable(
                    f"public-key registry file {path.name!r} does not match "
                    f"required pattern <role>-<key_id>.pub"
                )
            role = match.group("role")
            text = path.read_text(encoding="ascii").strip()
            if len(text) != 64 or not all(c in "0123456789abcdef" for c in text):
                raise LedgerUnavailable(
                    f"public-key registry file {path.name!r} contents are "
                    f"not 64 lowercase hex chars"
                )
            mapping[text] = role
        if not mapping:
            raise LedgerUnavailable(
                f"no valid public keys found in registry at "
                f"{self._pubkey_dir}"
            )
        self._pubkey_to_role = mapping
        return mapping

    def load_genesis(self) -> List[Dict]:
        """Return the list of chain-verified, pubkey-pinned ledger entries.

        Raises:
            LedgerUnavailable: file missing / empty / malformed / chain
                broken / public-key not registered.
            LedgerUnsigned: entry carries empty signature or public_key.
        """
        with self._lock:
            if not self._log_path.exists():
                raise LedgerUnavailable(
                    f"ledger file not found at {self._log_path}"
                )
            current_mtime_ns = self._log_path.stat().st_mtime_ns
            if (
                self._cache is not None
                and self._cache_mtime_ns == current_mtime_ns
            ):
                return list(self._cache)

            entries = self._read_and_verify()
            self._cache = entries
            self._cache_mtime_ns = current_mtime_ns
            return list(entries)

    def _read_and_verify(self) -> List[Dict]:
        raw_text = self._log_path.read_text(encoding="utf-8")
        if not raw_text.strip():
            raise LedgerUnavailable(
                "ledger is empty; genesis not committed"
            )

        entries: List[Dict] = []
        for line_no, raw in enumerate(raw_text.splitlines(), start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            try:
                entry = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise LedgerUnavailable(
                    f"malformed JSON at {self._log_path}:{line_no}: {exc}"
                ) from exc
            try:
                validate_entry(entry)
            except SchemaError as exc:
                raise LedgerUnavailable(
                    f"schema violation at {self._log_path}:{line_no}: {exc}"
                ) from exc
            if not entry.get("entry_signature") or not entry.get("public_key"):
                raise LedgerUnsigned(
                    f"unsigned entry at {self._log_path}:{line_no}: "
                    f"invariant_id={entry.get('invariant_id')!r}"
                )
            entries.append(entry)

        # Chain verification: G_META has prev_hash="", subsequent entries
        # chain to predecessor.
        prev_hash: Optional[str] = None
        for entry in entries:
            ok, failures = verify_entry(entry, prev_hash)
            if not ok:
                raise LedgerUnavailable(
                    f"chain verification failed at "
                    f"{entry.get('invariant_id')!r}: {failures}"
                )
            prev_hash = entry["entry_hash"]

        # Public-key pinning against the on-disk registry (WQ-UNI-295.3 §4.5
        # uses the role-resolving map).
        self._load_pubkey_role_registry()
        assert self._pubkey_to_role is not None
        for entry in entries:
            pk = entry["public_key"]
            role = entry["created_by"]["role"]
            # Signer role differs from author role for G1..G7 (author =
            # product_steward; signer = architect). For G-meta they
            # coincide. Accept the key only if it appears in the registry
            # at all; filename pattern <role>-<key_id>.pub bounds to some
            # known role already.
            if pk not in self._pubkey_to_role:
                raise LedgerUnavailable(
                    f"public_key {pk!r} on entry "
                    f"{entry['invariant_id']!r} (author role {role!r}) is "
                    f"not present in the on-disk registry at "
                    f"{self._pubkey_dir}"
                )

        # WQ-UNI-295.3 §2.5 — invoke store-level completeness after chain
        # verification and cache the report. Does NOT raise on non-passing
        # (R-295.3.6); consumer policy decides treatment.
        store = DispatchLedgerStore(log_path=self._log_path)
        self._completeness_report = store.audit_completeness()

        return entries

    @property
    def completeness_report(self) -> LedgerAuditReport:
        """Return the cached :class:`LedgerAuditReport` for the ledger.

        Triggers :meth:`load_genesis` if the chain has not been verified yet.
        Does NOT raise on non-passing reports — consumer policy decides
        treatment (WQ-UNI-295.3 R-295.3.6).
        """
        if self._completeness_report is None:
            self.load_genesis()
        # load_genesis populates _completeness_report before return. mypy
        # reassurance only:
        assert self._completeness_report is not None
        return self._completeness_report

    def get_custody_record(self, invariant_id: str) -> CustodyRecord:
        """Return the chain-of-custody projection for ``invariant_id``.

        Pure read; no audit emission. Raises :class:`UnknownInvariant` if
        the id is absent. Raises :class:`LedgerUnavailable` if the chain
        has not been (or cannot be) verified.
        """
        entries = self.load_genesis()
        # load_genesis populates _pubkey_to_role as part of chain pinning.
        assert self._pubkey_to_role is not None
        for position, entry in enumerate(entries):
            if entry.get("invariant_id") != invariant_id:
                continue
            author_pk = entry["created_by"]["public_key"]
            signer_pk = entry["public_key"]
            author_role = self._pubkey_to_role.get(author_pk)
            signer_role = self._pubkey_to_role.get(signer_pk)
            if author_role is None or signer_role is None:
                raise LedgerUnavailable(
                    f"pubkey for entry {invariant_id!r} not present in the "
                    f"on-disk registry at {self._pubkey_dir}"
                )
            witness_separated = author_pk != signer_pk
            self_signed_carve_out = (
                not witness_separated and invariant_id in _SELF_SIGN_ALLOWLIST
            )
            return CustodyRecord(
                invariant_id=invariant_id,
                chain_position=position,
                author_role=author_role,
                author_public_key=author_pk,
                signer_role=signer_role,
                signer_public_key=signer_pk,
                entry_hash=entry["entry_hash"],
                prev_hash=entry["prev_hash"],
                entry_signature=entry["entry_signature"],
                created_at=entry["created_at"],
                witness_separated=witness_separated,
                self_signed_carve_out=self_signed_carve_out,
            )
        raise UnknownInvariant(
            f"invariant_id {invariant_id!r} not present on ledger at "
            f"{self._log_path}"
        )


_default_reader: Optional[LedgerReader] = None
_default_reader_lock = Lock()


def get_default_reader() -> LedgerReader:
    """Return the module-level singleton reader, constructing on first use."""
    global _default_reader
    with _default_reader_lock:
        if _default_reader is None:
            _default_reader = LedgerReader()
        return _default_reader
