"""Pack registry — loads bundled packs from a directory (design §4.2 / §5).

Air-gapped: this module performs no network I/O. Signature verification
is a placeholder — `verify_signature` returns True for any non-empty
signature field. Real ed25519 key verification is deferred (a stub for
the function signature is reserved here so callers can be wired now and
the implementation swapped in later without API churn).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, List, Optional

from .pack import RegulatoryPack


BUNDLED_PACKS_DIRNAME = "packs"


def verify_signature(pack: RegulatoryPack, public_key: Optional[bytes] = None) -> bool:
    """Placeholder ed25519 signature verification (design §5).

    v1: a pack with a non-empty signature field is admitted; cryptographic
    verification is deferred. `public_key` is accepted to lock the call
    signature now; it is not consulted.
    """
    return bool(pack.signature)


class PackRegistry:
    """Loads packs from a directory of `*.pack.json` files."""

    def __init__(self, packs_dir: Optional[Path] = None) -> None:
        if packs_dir is None:
            packs_dir = Path(__file__).resolve().parent / BUNDLED_PACKS_DIRNAME
        self._packs_dir = Path(packs_dir)
        self._packs: List[RegulatoryPack] = []
        self._loaded = False

    @property
    def packs_dir(self) -> Path:
        return self._packs_dir

    def load(self) -> List[RegulatoryPack]:
        """Load and return all packs from the directory.

        Missing directory is handled (returns empty list). Files that do
        not end with `.pack.json` are ignored. Packs whose signature does
        not verify are skipped (quarantined).
        """
        self._packs = []
        if not self._packs_dir.exists() or not self._packs_dir.is_dir():
            self._loaded = True
            return self._packs
        for path in sorted(self._packs_dir.iterdir()):
            if not path.is_file() or not path.name.endswith(".pack.json"):
                continue
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            try:
                pack = RegulatoryPack.from_dict(raw)
            except ValueError:
                continue
            if not verify_signature(pack):
                continue
            self._packs.append(pack)
        self._loaded = True
        return list(self._packs)

    def all_packs(self) -> List[RegulatoryPack]:
        if not self._loaded:
            self.load()
        return list(self._packs)

    def add(self, pack: RegulatoryPack) -> None:
        """Register an additional in-memory pack (e.g. for test fixtures)."""
        if not verify_signature(pack):
            raise ValueError(f"pack {pack.pack_id!r} failed signature placeholder check")
        if not self._loaded:
            self.load()
        self._packs.append(pack)

    def extend(self, packs: Iterable[RegulatoryPack]) -> None:
        for p in packs:
            self.add(p)
