"""
GDPR Art 20 Data Portability Enforcement Engine — WQ-UNI-401.

EVF instrument: gdpr-art20-v1

Modules:
  schema.py — Core data structures (PortabilityRequest, ExclusionRecord, etc.)
  state_machine.py — 8-state request lifecycle
  exclusion_filter.py — Art 20(3) exclusion algorithm
  export_formats.py — JSON and XML export generation
  attestation.py — HMAC-SHA256 attestation
  engine.py — Top-level orchestration engine

Regulatory basis: GDPR Art 20 (EU) 2016/679
"""

from src.protocols.runtime.compliance.gdpr.art20.schema import (
    ControllerIdentity,
    DataCategory,
    DataScope,
    DeliveryMethod,
    DeliveryRecord,
    ExclusionRecord,
    ExclusionSummary,
    ExclusionType,
    ExportFormat,
    LegalBasisVerification,
    LifecycleTransition,
    PortabilityAttestation,
    PortabilityRequest,
    PortabilityRequestSchema,
    ProcessingBasis,
    RequestStatus,
    VerificationMethod,
    VerificationRecord,
)
from src.protocols.runtime.compliance.gdpr.art20.state_machine import (
    InvalidStateTransitionError,
    PortabilityRequestLifecycle,
)
from src.protocols.runtime.compliance.gdpr.art20.exclusion_filter import (
    apply_art20_3_exclusions,
    compute_exclusion_summary,
    DataRecord,
    ExclusionFilterResult,
    OtherSubjectDataExclusionError,
)
from src.protocols.runtime.compliance.gdpr.art20.export_formats import (
    compute_export_digest,
    generate_json_export,
    generate_xml_export,
    verify_digest,
    verify_field_mapping_parity,
)
from src.protocols.runtime.compliance.gdpr.art20.attestation import (
    HMACVerificationError,
    PortabilityAttestationBuilder,
)
from src.protocols.runtime.compliance.gdpr.art20.engine import (
    Art20Engine,
    ConsentContractGatingError,
    DigestMismatchError,
    Art20EngineSubmitResult,
    Art20EngineVerifyResult,
    Art20EngineExtractResult,
    Art20EngineExcludeResult,
    Art20EngineConvertResult,
    Art20EngineDeliveryResult,
)

__all__ = [
    # schema
    "ControllerIdentity",
    "DataCategory",
    "DataScope",
    "DeliveryMethod",
    "DeliveryRecord",
    "ExclusionRecord",
    "ExclusionSummary",
    "ExclusionType",
    "ExportFormat",
    "LegalBasisVerification",
    "LifecycleTransition",
    "PortabilityAttestation",
    "PortabilityRequest",
    "PortabilityRequestSchema",
    "ProcessingBasis",
    "RequestStatus",
    "VerificationMethod",
    "VerificationRecord",
    # state_machine
    "InvalidStateTransitionError",
    "PortabilityRequestLifecycle",
    # exclusion_filter
    "apply_art20_3_exclusions",
    "compute_exclusion_summary",
    "DataRecord",
    "ExclusionFilterResult",
    "OtherSubjectDataExclusionError",
    # export_formats
    "compute_export_digest",
    "generate_json_export",
    "generate_xml_export",
    "verify_digest",
    "verify_field_mapping_parity",
    # attestation
    "HMACVerificationError",
    "PortabilityAttestationBuilder",
    # engine
    "Art20Engine",
    "ConsentContractGatingError",
    "DigestMismatchError",
    "Art20EngineSubmitResult",
    "Art20EngineVerifyResult",
    "Art20EngineExtractResult",
    "Art20EngineExcludeResult",
    "Art20EngineConvertResult",
    "Art20EngineDeliveryResult",
]
