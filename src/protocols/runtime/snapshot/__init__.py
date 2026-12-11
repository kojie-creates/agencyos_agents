"""
runtime/snapshot — Full State Snapshot & Reconstruction (WQ-267).

Public surface:

    SnapshotKind            — enum of snapshot trigger categories
    RuleVersionEntry        — one rule captured at snapshot time
    SystemStateSnapshot     — immutable snapshot record
    SnapshotCapturer        — reads live state, writes snapshot event to log
    SnapshotReconstructor   — query interface backed by a snapshot store
    InMemorySnapshotStore   — in-process store; swap for persistent impl at wire-up

Usage::

    from src.protocols.runtime.snapshot import (
        SnapshotCapturer,
        SnapshotReconstructor,
        InMemorySnapshotStore,
        SnapshotKind,
    )

Design constraint: all components use constructor injection.
Do not import this package at module level in runtime/; wire at server startup.
"""

from .schema import SnapshotKind, RuleVersionEntry, SystemStateSnapshot
from .snapshot_store import InMemorySnapshotStore
from .capturer import SnapshotCapturer
from .reconstructor import SnapshotReconstructor

__all__ = [
    "SnapshotKind",
    "RuleVersionEntry",
    "SystemStateSnapshot",
    "InMemorySnapshotStore",
    "SnapshotCapturer",
    "SnapshotReconstructor",
]
