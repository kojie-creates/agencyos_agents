"""runtime.evidence — External Evidence Ingestion Layer (WQ-266)."""

from src.protocols.runtime.evidence.schema import (
    ExternalEvidenceRecord,
    ExternalEventKind,
    NormalizedEvent,
    NORMALIZATION_VERSION,
)
from src.protocols.runtime.evidence.ingester import EvidenceIngester
from src.protocols.runtime.evidence.store import NormalizedEventStore
from src.protocols.runtime.evidence.webhook_replay_guard import WebhookReplayGuard, WebhookReplayDecision
from src.protocols.runtime.evidence.shared_envelope import (
    EvidenceOrigin,
    EvidenceType,
    IngestionVerificationState,
    ReferenceTimeSource,
    SharedEvidenceEnvelope,
    SyncStatus,
    UncertaintyState,
    is_shared_field,
)
from src.protocols.runtime.evidence.envelope_validator import (
    EnvelopeValidationResult,
    validate_envelope,
)
from src.protocols.runtime.evidence.local_sync_relay import (
    LocalSyncRelay,
    MAX_RETRIES,
    RETRY_SCHEDULE_MS,
    RetryRecord,
    SyncBatchResult,
    SyncTarget,
)
from src.protocols.runtime.evidence.enterprise_sync_relay import (
    AcknowledgementError,
    BatchAcknowledgement,
    EnterpriseSyncRelay,
)
from src.protocols.runtime.evidence.idempotency import (
    BatchIdempotencyRecord,
    EnterpriseIdempotencyLayer,
    EvidenceIdempotencyRecord,
)
from src.protocols.runtime.evidence.regulatory_propagator import (
    DiscoveryAdvisory,
    DiscoveryState,
    DiscoveryUnreachableClassification,
    RegulatoryAttentionPropagator,
)
from src.protocols.runtime.evidence.conflict_detector import (
    ConflictCoverageImpact,
    ConflictDetector,
    ConflictDimension,
    ConflictPosition,
    ConflictReport,
    ConflictResolutionStatus,
)
from src.protocols.runtime.evidence.audit_export import (
    AuditExport,
    AuditExportAssembler,
)
from src.protocols.runtime.evidence.lan_sync_relay import (
    ForwardBatchResult,
    LanSyncRelay,
    LocalBatchIngestResult,
    MAX_RETRIES,
    RETRY_SCHEDULE_MS,
    RetryRecord,
)
from src.protocols.runtime.evidence.gap_detector import (
    CoverageImpact,
    DEFAULT_CONFIG,
    GapCategory,
    GapDetector,
    GapDetectorConfig,
    GapRecord,
    GapSeverity,
    InvestigationStatus,
)

__all__ = [
    "AuditExport",
    "AuditExportAssembler",
    "IngestionVerificationState",
    "AcknowledgementError",
    "BatchAcknowledgement",
    "BatchIdempotencyRecord",
    "ForwardBatchResult",
    "ConflictCoverageImpact",
    "ConflictDetector",
    "ConflictDimension",
    "ConflictPosition",
    "ConflictReport",
    "ConflictResolutionStatus",
    "CoverageImpact",
    "DEFAULT_CONFIG",
    "DiscoveryAdvisory",
    "DiscoveryState",
    "DiscoveryUnreachableClassification",
    "EnterpriseIdempotencyLayer",
    "EnterpriseSyncRelay",
    "EvidenceIdempotencyRecord",
    "EnvelopeValidationResult",
    "EvidenceIngester",
    "EvidenceOrigin",
    "EvidenceType",
    "ExternalEventKind",
    "ExternalEvidenceRecord",
    "GapCategory",
    "GapDetector",
    "GapDetectorConfig",
    "GapRecord",
    "GapSeverity",
    "InvestigationStatus",
    "LocalBatchIngestResult",
    "LocalSyncRelay",
    "LanSyncRelay",
    "MAX_RETRIES",
    "NormalizedEvent",
    "NORMALIZATION_VERSION",
    "NormalizedEventStore",
    "ReferenceTimeSource",
    "RegulatoryAttentionPropagator",
    "RETRY_SCHEDULE_MS",
    "RetryRecord",
    "SharedEvidenceEnvelope",
    "SyncBatchResult",
    "SyncStatus",
    "SyncTarget",
    "UncertaintyState",
    "WebhookReplayGuard",
    "WebhookReplayDecision",
    "is_shared_field",
    "validate_envelope",
]
