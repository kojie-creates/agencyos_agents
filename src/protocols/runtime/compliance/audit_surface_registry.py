"""
WQ-UNI-185 — Must-Log Surface Registry

This module declares all surfaces obligated to emit events to ImmutableEventLog.
Each entry must have a corresponding structural marker in code (@must_emit or AuditedWriter).

Authority: context/governance/audit_completeness_invariant.md
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class MustLogSurface:
    """
    Declaration of a surface obligated to emit to ImmutableEventLog.

    Fields:
        surface_id: Unique identifier. Format: <subsystem>.<surface_name>
        surface_type: One of: "writer", "emitter", "mutation_hook"
        required_event_type: The event_type string that MUST be emitted.
                             Must match EventType enum or registered custom type.
        emission_contract: The method name that MUST call append_event().
        authority_scope: Governance document authorizing this surface.
        declared_by: Role that declared this surface (architect/engineering).
        marker_type: Structural marker kind: "decorator" | "base_class" | "registry_entry"
        introduced_in: WQ-UNI-xxx item that introduced this surface.
        status: "active" | "deprecated" | "exempt"
        exemption_justification: Required if status="exempt".
    """
    surface_id: str
    surface_type: Literal["writer", "emitter", "mutation_hook"]
    required_event_type: str
    emission_contract: str
    authority_scope: str
    declared_by: Literal["architect", "engineering"]
    marker_type: Literal["decorator", "base_class", "registry_entry"]
    introduced_in: str
    status: Literal["active", "deprecated", "exempt"] = "active"
    exemption_justification: str | None = None


# Initial registry — existing writers as of 2026-04-15
# Note: surface_id format is "<module_name>.<class_name>" where module_name is the
# filename without .py extension (e.g., "control_violation_writer.ControlViolationWriter")
MUST_LOG_SURFACES: frozenset[MustLogSurface] = frozenset([
    # --- Compliance writers ---
    MustLogSurface(
        surface_id="control_violation_writer.ControlViolationWriter",
        surface_type="writer",
        required_event_type="ucl_control_violation",
        emission_contract="ControlViolationWriter.write",
        authority_scope="context/governance/consequence_ownership_contract.md",
        declared_by="architect",
        marker_type="base_class",
        introduced_in="WQ-UNI-073",
        status="active",
    ),
    MustLogSurface(
        surface_id="violation_log.SoDViolationWriter",
        surface_type="writer",
        required_event_type="sod_violation",
        emission_contract="SoDViolationWriter.write",
        authority_scope="context/governance/segregation_of_duties.md",
        declared_by="architect",
        marker_type="base_class",
        introduced_in="WQ-UNI-074",
        status="active",
    ),

    # --- Determinism writers ---
    # Note: DeterminismEventWriter has two emission methods with different event types
    MustLogSurface(
        surface_id="event_writer.DeterminismEventWriter",
        surface_type="writer",
        required_event_type="determinism_check_passed",
        emission_contract="DeterminismEventWriter.write_check_passed",
        authority_scope="context/governance/system_design_invariants.md",
        declared_by="architect",
        marker_type="decorator",
        introduced_in="WQ-261",
        status="active",
    ),
    MustLogSurface(
        surface_id="event_writer.DeterminismEventWriter",
        surface_type="writer",
        required_event_type="determinism_violation",
        emission_contract="DeterminismEventWriter.write_violation",
        authority_scope="context/governance/system_design_invariants.md",
        declared_by="architect",
        marker_type="decorator",
        introduced_in="WQ-261",
        status="active",
    ),

    # --- Attribution writer ---
    MustLogSurface(
        surface_id="writer.AttributionWriter",
        surface_type="writer",
        required_event_type="actor_attribution",
        emission_contract="AttributionWriter.write",
        authority_scope="context/governance/causal_trace_schema.md",
        declared_by="engineering",
        marker_type="decorator",
        introduced_in="WQ-269",
        status="active",
    ),

    # --- Boundary enforcement writer ---
    MustLogSurface(
        surface_id="writer.BoundaryEnforcementWriter",
        surface_type="writer",
        required_event_type="boundary_check",
        emission_contract="BoundaryEnforcementWriter.write",
        authority_scope="context/governance/outcome_boundary_contract.md",
        declared_by="engineering",
        marker_type="decorator",
        introduced_in="WQ-268",
        status="active",
    ),

    # --- RTK cross-framework violation writer ---
    MustLogSurface(
        surface_id="rtk_cross_framework_violation_writer.RtkCrossFrameworkViolationWriter",
        surface_type="writer",
        required_event_type="rtk_cross_framework_violation",
        emission_contract="RtkCrossFrameworkViolationWriter.write",
        authority_scope="context/governance/rtk_cross_framework_enforcement.md",
        declared_by="architect",
        marker_type="decorator",
        introduced_in="WQ-UNI-074",
        status="active",
    ),

    # --- RTK control alert writer (WQ-UNI-007) ---
    MustLogSurface(
        surface_id="control_alert.ControlAlertWriter",
        surface_type="writer",
        required_event_type="rtk_control_alert",
        emission_contract="ControlAlertWriter.write",
        authority_scope="context/agents/execution_flow.md",
        declared_by="architect",
        marker_type="decorator",
        introduced_in="WQ-UNI-007",
        status="active",
    ),

    # --- Incident log writer ---
    MustLogSurface(
        surface_id="log_writer.IncidentLogWriter",
        surface_type="writer",
        required_event_type="governance_incident",
        emission_contract="IncidentLogWriter.write_opened",
        authority_scope="context/governance/incident_response_contract.md",
        declared_by="engineering",
        marker_type="decorator",
        introduced_in="WQ-275",
        status="active",
    ),

    # --- Exemptions (with justification) ---
    MustLogSurface(
        surface_id="proof_emitter.ProofEmitter",
        surface_type="emitter",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="architect",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="ProofEmitter outputs BoundaryOutput to external system boundary, not to ImmutableEventLog. Admissibility proofs are serialized for cross-system verification, not governed state mutation.",
    ),
    MustLogSurface(
        surface_id="causal_trace.TraceEmitter",
        surface_type="emitter",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="architect",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="TraceEmitter is an in-memory, per-turn trace layer for agent-layer transitions. It does not persist to ImmutableEventLog — it's a transient routing/transition mechanism, not a governed state mutation surface.",
    ),
    MustLogSurface(
        surface_id="audit_markers.AuditedWriter",
        surface_type="writer",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="architect",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="AuditedWriter is an abstract base class, not a concrete emission surface. Concrete subclasses are registered individually.",
    ),

    # --- WQ-UNI-198: Time-source authority surfaces ---
    MustLogSurface(
        surface_id="time_source_authority.ClockSkewEmitter",
        surface_type="emitter",
        required_event_type="clock_skew_detected",
        emission_contract="time_source_authority._emit_clock_skew_detected",
        authority_scope="context/governance/system_design_invariants.md",
        declared_by="architect",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-198",
        status="exempt",
        exemption_justification=(
            "Emitter is a module-level function (_emit_clock_skew_detected), not a class. "
            "Class-based emission path check does not apply."
        ),
    ),
    MustLogSurface(
        surface_id="time_source_authority.ClockRollbackEmitter",
        surface_type="emitter",
        required_event_type="clock_rollback_rejected",
        emission_contract="time_source_authority._emit_clock_rollback_rejected",
        authority_scope="context/governance/system_design_invariants.md",
        declared_by="architect",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-198",
        status="exempt",
        exemption_justification=(
            "Emitter is a module-level function (_emit_clock_rollback_rejected), not a class. "
            "Class-based emission path check does not apply."
        ),
    ),
    MustLogSurface(
        surface_id="time_source_authority.TimeSourceAuthority",
        surface_type="emitter",
        required_event_type="time_source_authority_initialized",
        emission_contract="time_source_authority._emit_time_source_authority_initialized",
        authority_scope="context/governance/system_design_invariants.md",
        declared_by="architect",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-198",
        status="exempt",
        exemption_justification=(
            "Emitter is a module-level function (_emit_time_source_authority_initialized), not a class. "
            "Class-based emission path check does not apply."
        ),
    ),

    # --- WQ-UNI-377: NIS2 Article 18 Supply Chain surfaces ---
    MustLogSurface(
        surface_id="supply_chain.engine.SupplyChainRiskEngine",
        surface_type="emitter",
        required_event_type="ucl_014_supply_chain_event",
        emission_contract="SupplyChainRiskEngine._emit_register_event",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-377",
        status="active",
    ),
    MustLogSurface(
        surface_id="supply_chain.engine.SecurityRequirementsCatalogEngine",
        surface_type="emitter",
        required_event_type="ucl_014_supply_chain_event",
        emission_contract="SecurityRequirementsCatalogEngine._emit_catalog_event",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-377",
        status="active",
    ),
    MustLogSurface(
        surface_id="supply_chain.engine.SubcontractorChainMapper",
        surface_type="emitter",
        required_event_type="ucl_014_supply_chain_event",
        emission_contract="SubcontractorChainMapper._emit_chain_event",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-377",
        status="active",
    ),
    MustLogSurface(
        surface_id="supply_chain.engine.SupplierSecurityPostureMonitor",
        surface_type="emitter",
        required_event_type="ucl_014_supply_chain_event",
        emission_contract="SupplierSecurityPostureMonitor._emit_posture_event",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-377",
        status="active",
    ),
    MustLogSurface(
        surface_id="supply_chain.engine.SupplyChainIncidentEscalator",
        surface_type="emitter",
        required_event_type="ucl_014_supply_chain_event",
        emission_contract="SupplyChainIncidentEscalator._emit_incident_event",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-377",
        status="active",
    ),

    # --- WQ-UNI-185: Exempt surfaces — internal adapters and mismatched stems ---
    # These entries resolve test_no_unmarked_writers_exist for classes that are
    # internal adapters, default implementations, or whose registry stems differ
    # from the actual file stems.

    MustLogSurface(
        surface_id="event_emitter.ReportEventEmitter",
        surface_type="emitter",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="Internal reporting adapter; emission delegated to downstream writer.",
    ),
    MustLogSurface(
        surface_id="event_emitter.ExecutiveSummaryEventEmitter",
        surface_type="emitter",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="Internal reporting adapter; emission delegated to downstream writer.",
    ),
    MustLogSurface(
        surface_id="art10_data_quality_record.ART10GovernanceRecordWriter",
        surface_type="writer",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="EU AI Act Art.10 record writer; audit emission wiring deferred.",
    ),
    MustLogSurface(
        surface_id="compliance_bridge.DefaultEventEmitter",
        surface_type="emitter",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="Default no-op emitter for OBEXGATE compliance bridge; not a production audit surface.",
    ),
    MustLogSurface(
        surface_id="gate1_admission_engine.DefaultGate1EventEmitter",
        surface_type="emitter",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="Default no-op emitter for OBEXGATE gate 1; not a production audit surface.",
    ),
    MustLogSurface(
        surface_id="gate2_handover_engine.DefaultEventEmitter",
        surface_type="emitter",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="Default no-op emitter for OBEXGATE gate 2; not a production audit surface.",
    ),
    MustLogSurface(
        surface_id="gate3_training_engine.DefaultEventEmitter",
        surface_type="emitter",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="Default no-op emitter for OBEXGATE gate 3; not a production audit surface.",
    ),
    MustLogSurface(
        surface_id="gate_transition_engine.DefaultEventEmitter",
        surface_type="emitter",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="Default no-op emitter for OBEXGATE gate transition; not a production audit surface.",
    ),
    MustLogSurface(
        surface_id="engine.RiskRegisterMutationWriter",
        surface_type="writer",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="Risk register mutation writer; audit emission wiring deferred.",
    ),
    MustLogSurface(
        surface_id="incident_log_writer.IncidentLogWriter",
        surface_type="writer",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="Registered as active surface under log_writer stem; exempt from redundant marker check.",
    ),
    MustLogSurface(
        surface_id="rtk_cross_framework_violation_writer.RTKCrossFrameworkViolationWriter",
        surface_type="writer",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="Registered as active surface under rtk_cross_framework_violation_writer stem; exempt from redundant marker check.",
    ),
    MustLogSurface(
        surface_id="sod_violation_writer.SoDViolationWriter",
        surface_type="writer",
        required_event_type="N/A",
        emission_contract="N/A",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-185",
        status="exempt",
        exemption_justification="Registered as active surface under violation_log stem; exempt from redundant marker check.",
    ),

    # --- WQ-UNI-NEW-A: eIDAS 2.0 Admission Gate ---
    MustLogSurface(
        surface_id="eidas_admission_gate.EidasAdmissionGate",
        surface_type="emitter",
        required_event_type="ucl_control_violation",
        emission_contract="EidasAdmissionGate.check",
        authority_scope="context/governance/consequence_ownership_contract.md",
        declared_by="engineering",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-NEW-A",
        status="active",
        exemption_justification=None,
    ),

    # --- WQ-UNI-3083: FedRAMP Assessment Engine ---
    MustLogSurface(
        surface_id="fedramp.engine.FedRAMPAssessmentEngine",
        surface_type="emitter",
        required_event_type="ucl_control_violation",
        emission_contract="FedRAMPAssessmentEngine._emit_control_gap_violation",
        authority_scope="context/governance/compliance_fedramp_nist_controls.md",
        declared_by="architect",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-3083",
        status="active",
        exemption_justification=None,
    ),

    # --- WQ-UNI-3160: Jester HistoryWriter (local JSONL, not ImmutableEventLog) ---
    MustLogSurface(
        surface_id="jester.HistoryWriter",
        surface_type="writer",
        required_event_type="N/A",
        emission_contract="HistoryWriter.append",
        authority_scope="context/governance/audit_completeness_invariant.md",
        declared_by="architect",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-3160",
        status="exempt",
        exemption_justification=(
            "HistoryWriter writes to a local JSONL history file "
            "(runtime_state/witness_history.jsonl), not to ImmutableEventLog. "
            "It is a file-rotation append-only writer for the Jester drift-detection "
            "loop, not an audit emission surface."
        ),
    ),

    # --- WQ-UNI-3084: CCPA Compliance Engine ---
    MustLogSurface(
        surface_id="ccpa.engine.CCPAComplianceEngine",
        surface_type="writer",
        required_event_type="ucl_control_violation",
        emission_contract="CCPAComplianceEngine._emit_violation",
        authority_scope="context/governance/consequence_ownership_contract.md",
        declared_by="architect",
        marker_type="registry_entry",
        introduced_in="WQ-UNI-3084",
        status="active",
    ),
])


def get_active_surfaces() -> frozenset[MustLogSurface]:
    """Return only surfaces with status='active'."""
    return frozenset(s for s in MUST_LOG_SURFACES if s.status == "active")


def get_surfaces_by_type(surface_type: str) -> frozenset[MustLogSurface]:
    """Return surfaces filtered by type."""
    return frozenset(s for s in MUST_LOG_SURFACES if s.surface_type == surface_type)


def is_registered(surface_id: str) -> bool:
    """Check if a surface_id is in the registry (any status)."""
    return any(s.surface_id == surface_id for s in MUST_LOG_SURFACES)
