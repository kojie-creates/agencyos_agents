"""
WQ-UNI-2956 -- TrustListLookup.

Query API for consumers (e.g. WQ-UNI-2955's RFC3161Provider, via a future
re-architect pass that is NOT part of this ticket).

is_qualified_tsa() answers from the operator-confirmed active snapshot.
Freshly fetched data does NOT affect the lookup until the operator
promotes it to active -- section 7 of the architect design.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional

from src.protocols.runtime.governance.trust_lists.schema import (
    LOTLStaleEvent,
    ServiceStatus,
    TrustAnchor,
)
from src.protocols.runtime.governance.trust_lists.store import TrustListStore


EventEmitter = Callable[[object], None]


def _parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


@dataclass
class TrustListLookup:
    """Query surface over a TrustListStore."""

    store: TrustListStore
    emit: Optional[EventEmitter] = None

    def _maybe_emit_stale(self) -> None:
        if self.store.is_stale() and self.emit is not None:
            tl = self.store.load()
            self.emit(
                LOTLStaleEvent(
                    source_url=tl.source_url,
                    last_fetch=tl.last_fetch,
                    age_seconds=self.store.staleness_seconds(),
                )
            )

    def find_anchor(
        self, cert_ski_hex: str, cert_subject_dn: str
    ) -> Optional[TrustAnchor]:
        """Return first anchor matching SKI or subject DN; None if no match."""
        self._maybe_emit_stale()
        tl = self.store.load()
        for anchor in tl.anchors:
            if anchor.matches_certificate(cert_ski_hex, cert_subject_dn):
                return anchor
        return None

    def is_qualified_tsa(
        self,
        cert_ski_hex: str,
        cert_subject_dn: str,
        at: Optional[str] = None,
    ) -> bool:
        """
        True iff a matching anchor is GRANTED and within valid_from/valid_to
        at the supplied instant (default: now UTC).
        """
        anchor = self.find_anchor(cert_ski_hex, cert_subject_dn)
        if anchor is None:
            return False
        if anchor.status != ServiceStatus.GRANTED:
            return False
        at_dt = _parse_iso(at) if at else datetime.now(timezone.utc)
        if anchor.valid_from:
            if at_dt < _parse_iso(anchor.valid_from):
                return False
        if anchor.valid_to:
            if at_dt > _parse_iso(anchor.valid_to):
                return False
        return True

    def staleness(self) -> dict:
        """Report staleness metadata without mutating state."""
        tl = self.store.load()
        return {
            "source_url": tl.source_url,
            "last_fetch": tl.last_fetch,
            "is_stale": self.store.is_stale(),
            "age_seconds": self.store.staleness_seconds(),
            "signature_verified": tl.signature_verified,
            "tl_sequence_number": tl.tl_sequence_number,
        }
