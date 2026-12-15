"""
Canonical Decision Artifact package — WQ-291.

Self-contained, cryptographically verifiable decision artifact generated at
the moment of governance decision. Exports externally storable, independently
verifiable artifact via Ed25519 signature + SHA-256 content hash.

Design authority: Architect structural design (WQ-291 role_handoff_schema).
"""

from __future__ import annotations

from .schema import CanonicalDecisionArtifact, build_canonical_artifact_bytes
from .generator import DecisionArtifactGenerator
from .store import DecisionArtifactStore, InMemoryDecisionArtifactStore
from .verifier import verify_artifact, VerificationResult
from .exporter import export_artifact
from .accountability import (
    AccountabilityBinding,
    AccountabilityLevel,
    generate_binding,
)
from .consent_record import (
    ConsentForm,
    ConsentRecord,
    ConsentStatus,
    compute_consent_content_hash,
    generate_consent_record,
)
from .truth_record import (
    EvidenceStatus,
    TruthRecord,
    TruthStatus,
    compute_truth_content_hash,
    generate_truth_record,
)
from .tca_receipt_mapper import build_tca_receipt
from .trust_receipt import (
    BoundaryState,
    TrustReceipt,
    compute_receipt_hash,
    generate_trust_receipt,
    reflect_trust_receipt,
)
from .replay_schema import (
    DeterminismMode,
    ReplayParams,
    ReplayResultRecord,
    ReplayVarianceExplanation,
)
from .replay_store import ReplayResultStore, InMemoryReplayResultStore
from .replay_engine import ArtifactReplayEngine
from .replay_exceptions import (
    ReplayError,
    DecisionArtifactNotFound,
    ReplayDependencyMissing,
    ReplayEngineError,
)
from .consistency import (
    ConsistencyContradiction,
    ConsistencyResult,
    ConsistencyChecker,
    check_pair,
    CONTRADICTION_INPUT_HASH_CONFLICT,
    CONTRADICTION_TEMPORAL_ORDERING,
    CONTRADICTION_RULE_SET_DIVERGENCE,
    SEVERITY_CRITICAL,
    SEVERITY_WARNING,
)
from .posture import (
    ResourcePressurePosture,
    SovereigntyPosture,
    build_posture_kwargs,
    build_resource_pressure_kwargs,
    build_sovereignty_kwargs,
)

__all__ = [
    "CanonicalDecisionArtifact",
    "build_canonical_artifact_bytes",
    "DecisionArtifactGenerator",
    "DecisionArtifactStore",
    "InMemoryDecisionArtifactStore",
    "verify_artifact",
    "VerificationResult",
    "export_artifact",
    "AccountabilityBinding",
    "AccountabilityLevel",
    "generate_binding",
    "ConsentForm",
    "ConsentRecord",
    "ConsentStatus",
    "compute_consent_content_hash",
    "generate_consent_record",
    "EvidenceStatus",
    "TruthRecord",
    "TruthStatus",
    "compute_truth_content_hash",
    "generate_truth_record",
    "BoundaryState",
    "TrustReceipt",
    "compute_receipt_hash",
    "generate_trust_receipt",
    "reflect_trust_receipt",
    "build_tca_receipt",
    # WQ-292
    "DeterminismMode",
    "ReplayParams",
    "ReplayResultRecord",
    "ReplayVarianceExplanation",
    "ReplayResultStore",
    "InMemoryReplayResultStore",
    "ArtifactReplayEngine",
    "ReplayError",
    "DecisionArtifactNotFound",
    "ReplayDependencyMissing",
    "ReplayEngineError",
    # WQ-320
    "ConsistencyContradiction",
    "ConsistencyResult",
    "ConsistencyChecker",
    "check_pair",
    "CONTRADICTION_INPUT_HASH_CONFLICT",
    "CONTRADICTION_TEMPORAL_ORDERING",
    "CONTRADICTION_RULE_SET_DIVERGENCE",
    "SEVERITY_CRITICAL",
    "SEVERITY_WARNING",
    # WQ-3255
    "SovereigntyPosture",
    "ResourcePressurePosture",
    "build_sovereignty_kwargs",
    "build_resource_pressure_kwargs",
    "build_posture_kwargs",
]
