"""
WQ-UNI-3110 — ComplianceOrchestrator package.

Sibling-of-EnforcementGate orchestrator that fan-outs from a runtime decision
to applicable regulatory engines selected via a three-stage filter
(tenant opt-in × jurisdiction match × applicability predicate), aggregates
verdicts into a blocking-class result, and emits exactly one
`compliance_orchestration_decision` event to the Witness ledger.

Public surface (kept narrow on purpose):

    ComplianceOrchestrator
    EngineDescriptor
    EngineSelector
    ComplianceDecisionContext
    TenantComplianceConfig
    AggregatedComplianceResult
    FrameworkDecision
    FrameworkVerdict
    PRECEDENCE_RANK
    precedence_key
    JURISDICTION_REGISTRY
    load_tenant_config
    register_orchestration_event_type
    build_orchestration_event_payload
    UCL_050_CONTROL_ID
"""

from src.protocols.runtime.compliance.orchestrator.decision_context import (
    AggregatedComplianceResult,
    ComplianceDecisionContext,
    FrameworkDecision,
    FrameworkVerdict,
    PRECEDENCE_RANK,
    TenantComplianceConfig,
    load_tenant_config,
    precedence_key,
)
from src.protocols.runtime.compliance.orchestrator.engine_selector import (
    EngineDescriptor,
    EngineSelector,
)
from src.protocols.runtime.compliance.orchestrator.jurisdiction_registry import (
    JURISDICTION_REGISTRY,
    jurisdictions_for,
)
from src.protocols.runtime.compliance.orchestrator.orchestration_event import (
    UCL_050_CONTROL_ID,
    build_orchestration_event_payload,
    register_orchestration_event_type,
)
from src.protocols.runtime.compliance.orchestrator.compliance_orchestrator import (
    ComplianceOrchestrator,
)

__all__ = (
    "AggregatedComplianceResult",
    "ComplianceDecisionContext",
    "ComplianceOrchestrator",
    "EngineDescriptor",
    "EngineSelector",
    "FrameworkDecision",
    "FrameworkVerdict",
    "JURISDICTION_REGISTRY",
    "PRECEDENCE_RANK",
    "TenantComplianceConfig",
    "UCL_050_CONTROL_ID",
    "build_orchestration_event_payload",
    "jurisdictions_for",
    "load_tenant_config",
    "precedence_key",
    "register_orchestration_event_type",
)
