"""runtime.evidence — External Evidence Ingestion Layer (WQ-266)."""

from runtime.evidence.schema import (
    ExternalEvidenceRecord,
    ExternalEventKind,
    NormalizedEvent,
    NORMALIZATION_VERSION,
)
from runtime.evidence.ingester import EvidenceIngester
from runtime.evidence.store import NormalizedEventStore
from runtime.evidence.webhook_replay_guard import WebhookReplayGuard, WebhookReplayDecision
from runtime.evidence.shared_envelope import (
    EvidenceOrigin,
    EvidenceType,
    IngestionVerificationState,
    ReferenceTimeSource,
    SharedEvidenceEnvelope,
    SyncStatus,
    UncertaintyState,
    is_shared_field,
)
from runtime.evidence.envelope_validator import (
    EnvelopeValidationResult,
    validate_envelope,
)
from runtime.evidence.local_sync_relay import (
    LocalSyncRelay,
    MAX_RETRIES,
    RETRY_SCHEDULE_MS,
    RetryRecord,
    SyncBatchResult,
    SyncTarget,
)
from runtime.evidence.enterprise_sync_relay import (
    AcknowledgementError,
    BatchAcknowledgement,
    EnterpriseSyncRelay,
)
from runtime.evidence.idempotency import (
    BatchIdempotencyRecord,
    EnterpriseIdempotencyLayer,
    EvidenceIdempotencyRecord,
)
from runtime.evidence.regulatory_propagator import (
    DiscoveryAdvisory,
    DiscoveryState,
    DiscoveryUnreachableClassification,
    RegulatoryAttentionPropagator,
)
from runtime.evidence.conflict_detector import (
    ConflictCoverageImpact,
    ConflictDetector,
    ConflictDimension,
    ConflictPosition,
    ConflictReport,
    ConflictResolutionStatus,
)
from runtime.evidence.audit_export import (
    AuditExport,
    AuditExportAssembler,
)
from runtime.evidence.lan_sync_relay import (
    ForwardBatchResult,
    LanSyncRelay,
    LocalBatchIngestResult,
    MAX_RETRIES,
    RETRY_SCHEDULE_MS,
    RetryRecord,
)
from runtime.evidence.gap_detector import (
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
