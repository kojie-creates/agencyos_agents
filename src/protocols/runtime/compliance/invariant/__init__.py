# runtime/compliance/invariant/__init__.py
# INVARIANT enforcement package — governed artifact, do not modify without architectural review.

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    CriticalityTier,
    BypassQuestion,
    UCLCriticalityEntry,
    UCL_CRITICALITY_REGISTRY,
    get_tier,
    is_exception_eligible,
    get_tier1_controls,
    get_immediate_risks,
)

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    UnknownControlError,
    EnforcementGateError,
    EnforcementState,
    ViolationTier,
    ResolutionType,
    ConditionType,
    UnblockingCondition,
    EnforcementDecision,
    EnforcementGate,
)

from src.protocols.runtime.compliance.invariant.exception_registry import (
    JustificationType,
    ExceptionEscalationState,
    AttestationRecord,
    ExceptionAuthorityModel,
    ExceptionRegistry,
    ExceptionNotEligibleError,
    ExceptionAuthorizationError,
    ExceptionExhaustedError,
    JustificationFieldError,
)

from src.protocols.runtime.compliance.invariant.violation_control_map import (
    UnmappedRuleError,
    ViolationControlEntry,
    VIOLATION_CONTROL_MAP,
    get_mapping,
)

from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionEvaluationError,
    ConditionEvaluationResult,
    ConditionContext,
    ConditionEvaluator,
)

# WQ-UNI-288: Pillar 5 topology types
from src.protocols.runtime.compliance.invariant.topology import (
    CryptographicPhase,
    RegionClassification,
    JurisdictionTopology,
    ExecutionTopology,
)
from src.protocols.runtime.compliance.invariant.topology_registry import TopologyRegistry

from src.protocols.runtime.compliance.invariant.exception_analytics import (
    PatternFlag,
    ViolationPattern,
    ExceptionAnalyticsReport,
    ExceptionAnalyticsEngine,
)

from src.protocols.runtime.compliance.invariant.data_classification_registry import (
    DataClass,
    FieldClassification,
    HandlingRule,
    UnclassifiedPayloadFieldError,
    DataClassificationRegistry,
    get_handling_rule,
)

from src.protocols.runtime.compliance.invariant.redaction_layer import (
    RedactedField,
    RedactionResult,
    RedactionLayer,
)

from src.protocols.runtime.compliance.invariant.writers import (
    ControlViolationWriter,
    ControlViolationRecord,
    SoDViolationWriter,
    SoDViolationRecord,
    RTKCrossFrameworkViolationWriter,
    RTKCrossFrameworkViolationRecord,
    IncidentLogWriter,
    IncidentLogRecord,
)

# EU AI Act ART-10 Data Governance (WQ-UNI-086)
from src.protocols.runtime.compliance.invariant.art10_data_quality_record import (
    DataQualityCriteria,
    ART10GovernanceRecord,
    DataQualityCheckResult,
    ART10GovernanceRecordWriter,
    ART10_RECORD_WRITER,
    check_art10_data_quality,
)

# EU AI Act ART-11 Technical Documentation (WQ-UNI-087)
from src.protocols.runtime.compliance.invariant.art11_technical_documentation import (
    AnnexIVDocumentation,
    AnnexIVBuilder,
)

# EU AI Act ART-13 Transparency Disclosure (WQ-UNI-088)
from src.protocols.runtime.compliance.invariant.art13_transparency_disclosure import (
    TransparencyDisclosure,
    TransparencyDisclosureBuilder,
)

# WQ-UNI-3012-C: bandwidth admission policy
from src.protocols.runtime.compliance.invariant.bandwidth_admission import (
    SaturationDetector,
    VelocitySaturationState,
    select_admission_policy,
    emit_bandwidth_overflow,
    emit_bandwidth_override,
    BandwidthAdmissionResult,
    evaluate_admission,
)

__all__ = [
    # ucl_criticality_registry
    "CriticalityTier",
    "BypassQuestion",
    "UCLCriticalityEntry",
    "UCL_CRITICALITY_REGISTRY",
    "get_tier",
    "is_exception_eligible",
    "get_tier1_controls",
    "get_immediate_risks",
    # enforcement_gate
    "UnknownControlError",
    "EnforcementGateError",
    "EnforcementState",
    "ViolationTier",
    "ResolutionType",
    "ConditionType",
    "UnblockingCondition",
    "EnforcementDecision",
    "EnforcementGate",
    # exception_registry
    "JustificationType",
    "ExceptionEscalationState",
    "AttestationRecord",
    "ExceptionAuthorityModel",
    "ExceptionRegistry",
    "ExceptionNotEligibleError",
    "ExceptionAuthorizationError",
    "ExceptionExhaustedError",
    "JustificationFieldError",
    # violation_control_map
    "UnmappedRuleError",
    "ViolationControlEntry",
    "VIOLATION_CONTROL_MAP",
    "get_mapping",
    # condition_evaluator
    "ConditionEvaluationError",
    "ConditionEvaluationResult",
    "ConditionContext",
    "ConditionEvaluator",
    # exception_analytics
    "PatternFlag",
    "ViolationPattern",
    "ExceptionAnalyticsReport",
    "ExceptionAnalyticsEngine",
    # data_classification_registry (WQ-UNI-194)
    "DataClass",
    "FieldClassification",
    "HandlingRule",
    "UnclassifiedPayloadFieldError",
    "DataClassificationRegistry",
    "get_handling_rule",
    # redaction_layer (WQ-UNI-194)
    "RedactedField",
    "RedactionResult",
    "RedactionLayer",
    # writers (WQ-UNI-194)
    "ControlViolationWriter",
    "ControlViolationRecord",
    "SoDViolationWriter",
    "SoDViolationRecord",
    "RTKCrossFrameworkViolationWriter",
    "RTKCrossFrameworkViolationRecord",
    "IncidentLogWriter",
    "IncidentLogRecord",
    # art10_data_quality_record (WQ-UNI-086)
    "DataQualityCriteria",
    "ART10GovernanceRecord",
    "DataQualityCheckResult",
    "ART10GovernanceRecordWriter",
    "ART10_RECORD_WRITER",
    "check_art10_data_quality",
    # art11_technical_documentation (WQ-UNI-087)
    "AnnexIVDocumentation",
    "AnnexIVBuilder",
    # art13_transparency_disclosure (WQ-UNI-088)
    "TransparencyDisclosure",
    "TransparencyDisclosureBuilder",
    # bandwidth_admission (WQ-UNI-3012-C)
    "SaturationDetector",
    "VelocitySaturationState",
    "select_admission_policy",
    "emit_bandwidth_overflow",
    "emit_bandwidth_override",
    "BandwidthAdmissionResult",
    "evaluate_admission",
]
