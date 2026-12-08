"""
WQ-SEC-006: M-of-N ceremony tooling (smoke skeleton).

Public API surface for Arbiter key ceremony operations:
  - Shamir secret sharing over RFC 8032 prime field
  - Bootstrap ceremony with share file output + audit trail
  - Stub triggers for rotate / revoke / expand (deferred)
"""

from runtime.ceremony.shamir import generate_shares, reconstruct_secret
from runtime.ceremony.audit import write_ceremony_audit
from runtime.ceremony.ceremony import (
    bootstrap,
    expand,
    revoke,
    rotate,
    verify_reconstruction,
)
from runtime.ceremony.types import (
    CeremonyConfig,
    CeremonyRecord,
    CeremonyShare,
    CeremonyTrigger,
    Topology,
)

__all__ = [
    "generate_shares",
    "reconstruct_secret",
    "write_ceremony_audit",
    "bootstrap",
    "rotate",
    "revoke",
    "expand",
    "verify_reconstruction",
    "CeremonyConfig",
    "CeremonyRecord",
    "CeremonyShare",
    "CeremonyTrigger",
    "Topology",
]
