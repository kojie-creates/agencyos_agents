"""Append-only chain-of-custody per WQ-UNI-3274 design §3.

Hops are append-only. Existing hops cannot be mutated. Corrections to
envelope content go via `supersedes` on a new envelope, not via custody
rewrite.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from src.protocols.runtime.cross_layer.envelope import Layer


class Transport(str, Enum):
    PUSH = "push"
    PULL = "pull"
    REPLAY = "replay"
    BACKFILL = "backfill"


@dataclass(frozen=True)
class CustodyHop:
    hop_index: int
    actor_id: str
    node_id: str
    layer: Layer
    received_at: str
    transport: Transport
    prev_envelope_hash: str
    post_envelope_hash: str
    late: bool = False
    forwarded_at: Optional[str] = None  # required if not terminal
    signature: Optional[str] = None  # required at Enterprise/RD hops

    def __post_init__(self) -> None:
        if self.hop_index < 0:
            raise ValueError("hop_index must be >= 0")
        if not self.actor_id or not self.node_id:
            raise ValueError("actor_id and node_id required")
        if not self.prev_envelope_hash or not self.post_envelope_hash:
            raise ValueError("prev/post envelope hashes required")
        if self.layer in (Layer.ENTERPRISE, Layer.REGULATORY_DISCOVERY):
            if not self.signature:
                raise ValueError(
                    "signature required at Enterprise and Regulatory hops"
                )


class CustodyChain:
    """Append-only ordered hop sequence.

    Raises on attempts to mutate or replace existing hops. New hops may be
    appended only with monotonically increasing hop_index.
    """

    def __init__(self, hops: Optional[list[CustodyHop]] = None) -> None:
        self._hops: list[CustodyHop] = []
        for h in hops or []:
            self.append(h)

    @property
    def hops(self) -> tuple[CustodyHop, ...]:
        # Tuple = read-only view; prevents external in-place mutation.
        return tuple(self._hops)

    def __len__(self) -> int:
        return len(self._hops)

    def __iter__(self):
        return iter(self._hops)

    def append(self, hop: CustodyHop) -> None:
        if not isinstance(hop, CustodyHop):
            raise TypeError("only CustodyHop instances may be appended")
        expected_index = len(self._hops)
        if hop.hop_index != expected_index:
            raise ValueError(
                f"hop_index must be {expected_index}, got {hop.hop_index}"
            )
        if self._hops:
            prev = self._hops[-1]
            if hop.prev_envelope_hash != prev.post_envelope_hash:
                raise ValueError(
                    "prev_envelope_hash must match previous hop's "
                    "post_envelope_hash"
                )
            # If previous was terminal (no forwarded_at), it must now be
            # treated as terminal — current hop cannot continue from it.
            if prev.forwarded_at is None:
                raise ValueError(
                    "previous hop is terminal (no forwarded_at); "
                    "cannot append further hops"
                )
        self._hops.append(hop)

    def replace(self, index: int, hop: CustodyHop) -> None:
        """Always raises. Custody is append-only — corrections happen on a
        new envelope via supersedes (§3)."""
        raise PermissionError(
            "custody chain is append-only; use supersedes for corrections"
        )

    def mark_backfill(self, hop: CustodyHop) -> None:
        """Append a backfill hop. Backfill hops MUST carry late=True
        and transport=BACKFILL per §3 + §8."""
        if hop.transport != Transport.BACKFILL:
            raise ValueError("mark_backfill requires transport=BACKFILL")
        if not hop.late:
            raise ValueError("backfill hops must set late=True")
        self.append(hop)
