"""runtime/audit — snapshot tamper-evidence system for WQ-239.

Service Boundary: Receipts / Audit (WQ-UNI-3505 REQ-3505-003)
Owns the immutable event pipeline. Every API mutation emits via
ImmutableEventLog before returning (Invariant 4 contract). Provides
access logging, snapshot creation/verification, and evidence REST
interface. The sole audit sink for all governed operations.
"""

from src.protocols.runtime.audit.snapshot_record import SnapshotRecord
from src.protocols.runtime.audit.snapshot_creator import create_snapshot
from src.protocols.runtime.audit.snapshot_verifier import (
    VerificationResult,
    PhaseResult,
    PhaseOutcome,
    verify_bundle,
)

__all__ = [
    "SnapshotRecord",
    "create_snapshot",
    "VerificationResult",
    "PhaseResult",
    "PhaseOutcome",
    "verify_bundle",
]