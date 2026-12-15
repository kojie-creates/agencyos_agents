"""
WQ-SEC-006: Ceremony type definitions.

Defines the shared dataclasses, enums, and constants used across the
ceremony tooling module. No runtime imports outside the standard library.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Tuple


#: Edwards curve group order from RFC 8032 (Ed25519).  Used as the prime
#: field for Shamir secret sharing.  Large enough to hold 32-byte secrets.
SHAMIR_PRIME = 2 ** 252 + 27742317777372353535851937790883648493


class CeremonyTrigger(str, enum.Enum):
    """Valid ceremony trigger types.  Only BOOTSTRAP is implemented in the
    smoke skeleton; ROTATE, REVOKE, and EXPAND are deferred stubs."""

    BOOTSTRAP = "bootstrap"
    ROTATE = "rotate"
    REVOKE = "revoke"
    EXPAND = "expand"


class Topology(str, enum.Enum):
    """Deployment topology enum per §3.5.1 matrix."""

    ON_PREM = "on_prem"
    SOVEREIGN_CLOUD = "sovereign_cloud"
    PARTNER_CLOUD = "partner_cloud"
    FEDERATED = "federated"


#: Topology-aware M-of-N defaults per §3.5.1:
#:   on_prem / partner_cloud → 2-of-3
#:   sovereign_cloud / federated → 3-of-5
TOPOLOGY_DEFAULTS: Dict[Topology, Tuple[int, int]] = {
    Topology.ON_PREM: (2, 3),
    Topology.PARTNER_CLOUD: (2, 3),
    Topology.SOVEREIGN_CLOUD: (3, 5),
    Topology.FEDERATED: (3, 5),
}


@dataclass(frozen=True)
class CeremonyShare:
    """A single Shamir share — (index, value) over the prime field.

    ``index`` runs 1..N inclusive (per Shamir convention x=1,2,...,n).
    ``value`` is an integer in [0, prime)."""

    index: int
    value: int


@dataclass
class CeremonyConfig:
    """Configuration for a ceremony trigger invocation.

    ``m`` and ``n`` may be omitted; if absent they are derived from
    ``topology`` via ``TOPOLOGY_DEFAULTS``.

    ``output_dir`` is the filesystem directory where serialized share files
    are written.  Defaults to ``./ceremony_shares``.
    """

    topology: Topology
    output_dir: str = "./ceremony_shares"
    m: int | None = None
    n: int | None = None

    def resolve_m_n(self) -> Tuple[int, int]:
        """Return (m, n), deriving from topology when not explicitly set."""
        m = self.m
        n = self.n
        if m is None or n is None:
            dm, dn = TOPOLOGY_DEFAULTS[self.topology]
            m = m if m is not None else dm
            n = n if n is not None else dn
        if m > n:
            raise ValueError(f"Threshold m={m} cannot exceed total n={n}")
        return m, n


@dataclass
class CeremonyRecord:
    """Immutable record produced by a ceremony trigger.

    ``attestation`` is an Ed25519 signature (hex) over the canonical JSON of
    the record's data fields (excluding the attestation field itself).
    """

    ceremony_id: str
    trigger: CeremonyTrigger
    topology: Topology
    m: int
    n: int
    key_fingerprint_pre: str
    key_fingerprint_post: str
    shareholder_fingerprints: list[str] = field(default_factory=list)
    attestation: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
