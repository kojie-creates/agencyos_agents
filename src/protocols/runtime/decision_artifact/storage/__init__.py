"""Local trust receipt storage substrate (WQ-UNI-3296).

SQLite primary store + JSONL sync bridge for OBEXGATE Local. See
``docs/local-trust-receipt-storage-schema.md`` for the full schema and
``team/handoffs/WQ-UNI-3272_architect_design.md`` for design rationale.

Public surface:

- :class:`LocalReceiptStore` — SQLite-backed receipt + evidence queue store
- :class:`JsonlSyncBridge` — append-only JSONL log for upstream relay
- :class:`ReceiptHashChain` — canonical-field SHA256 running chain
- :class:`SequenceCounter` — persistent monotonic sequence allocator
- :class:`StorageExhaustionMonitor` — 5-tier capacity ladder
  (warn/evict/block_low_risk/block_all) + :class:`Evictor` reclaim
- :class:`SyncRelayReader` — tailing relay with cursor persistence
- :class:`LocalReceipt` — minimal dataclass for in-flight rows

SQLCipher integration is deferred to a follow-up ticket; this MVP ships
plaintext SQLite with a capability flag (``sqlcipher_available`` returns
False).
"""
from src.protocols.runtime.decision_artifact.storage.hash_chain import (
    ReceiptHashChain,
    canonical_fields,
)
from src.protocols.runtime.decision_artifact.storage.jsonl_bridge import JsonlSyncBridge
from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
    ReceiptStatus,
)
from src.protocols.runtime.decision_artifact.storage.sequence_counter import SequenceCounter
from src.protocols.runtime.decision_artifact.storage.sqlite_store import (
    LocalReceiptStore,
    AppendOnlyViolation,
    sqlcipher_available,
)
from src.protocols.runtime.decision_artifact.storage.exhaustion import (
    StorageExhaustionMonitor,
    ExhaustionState,
    StorageExhaustedError,
    RiskTier,
    classify_risk,
)
from src.protocols.runtime.decision_artifact.storage.eviction import (
    Evictor,
    EvictionResult,
    ArchiveVerificationError,
    RETENTION_FLOOR_COUNT,
)
from src.protocols.runtime.decision_artifact.storage.sync_relay import SyncRelayReader
from src.protocols.runtime.decision_artifact.storage.verdict_followup import (
    FollowupSource,
    FollowupVerdict,
    followups_for,
    record_verdict_followup,
)


__all__ = [
    "LocalReceiptStore",
    "JsonlSyncBridge",
    "ReceiptHashChain",
    "SequenceCounter",
    "StorageExhaustionMonitor",
    "ExhaustionState",
    "StorageExhaustedError",
    "RiskTier",
    "classify_risk",
    "Evictor",
    "EvictionResult",
    "ArchiveVerificationError",
    "RETENTION_FLOOR_COUNT",
    "AppendOnlyViolation",
    "LocalReceipt",
    "ReceiptDecision",
    "ReceiptStatus",
    "canonical_fields",
    "sqlcipher_available",
    "SyncRelayReader",
    "FollowupSource",
    "FollowupVerdict",
    "followups_for",
    "record_verdict_followup",
]
