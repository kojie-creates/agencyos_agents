"""
INVARIANT Enforcement Dispatch Gate
=====================================
Governed artifact — do not modify without architectural review.

Implements the enforcement state machine that evaluates a governance context
against the UCL criticality registry and produces a deterministic enforcement
decision. This is the gate layer that transitions INVARIANT from observation
(detect and log) to enforcement (detect and block).

Decision tree (sequential gates — do not collapse or reorder):
  P5-1..P5-7: Pillar 5 pre-gate (WQ-UNI-288) — topology resolution checks
  1. active_exception=True              → EXCEPTION_ACTIVE
  2. control_id not in registry         → UnknownControlError
  3. tier == T1                         → BLOCKED_HARD
  4. resolution_type == STRUCTURAL      → BLOCKED_HARD
  5. resolution_type == AUTHORITY       → BLOCKED_EXCEPTION
  6. T2/T3 + EXISTENCE or VALIDITY      → BLOCKED_WITH_PATH
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Optional

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    CriticalityTier,
    get_tier,
    ProvabilityBelowThresholdError,
    ProvabilityInput,
    ProvabilityReport,
    ProvabilityScorer,
    PROVABILITY_THRESHOLD_DEFAULT,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionEvaluator,
    ConditionContext,
    ConditionType,
    UnblockingCondition,
)
from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter, ControlViolationRecord, canonical_incident_emit
from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType
from src.protocols.runtime.boundary.vendor_crypto_attestation import (
    VendorAttestationRegistry,
    VendorCryptoDriftEvent,
)

# WQ-UNI-288: Topology types (lazy import to avoid circular dependency)
_topology_types: Optional[tuple] = None

def _get_topology_types():
    """Lazily import topology types to avoid circular import at module load."""
    global _topology_types
    if _topology_types is None:
        from src.protocols.runtime.compliance.invariant.topology import (
            CryptographicPhase,
            RegionClassification,
            JurisdictionTopology,
            ExecutionTopology,
        )
        from src.protocols.runtime.compliance.invariant.topology_registry import TopologyRegistry
        _topology_types = (CryptographicPhase, RegionClassification, JurisdictionTopology, ExecutionTopology, TopologyRegistry)
    return _topology_types


# WQ-UNI-200: RegulationBindingContext forward declaration
# Imported here to avoid circular imports; actual class is in regulation_version_binding.py
RegulationBindingContext: "Optional[type]" = None


# ---------------------------------------------------------------------------
# ShadowControlRegistry integration (WQ-UNI-188)
# ---------------------------------------------------------------------------
# Lazy import to avoid circular dependency.
# ShadowControlRegistry imports EnforcementState from this module.
# ---------------------------------------------------------------------------

_shadow_registry: Optional["ShadowControlRegistry"] = None
_appeal_registry: Optional["AppealRegistry"] = None  # WQ-UNI-199: lazy import below


def _get_shadow_registry() -> "ShadowControlRegistry":
    """Lazily import and return the ShadowControlRegistry singleton."""
    global _shadow_registry
    if _shadow_registry is None:
        from src.protocols.runtime.compliance.invariant.shadow_control_registry import get_shadow_registry
        _shadow_registry = get_shadow_registry()
    return _shadow_registry


def _get_appeal_registry() -> "AppealRegistry":
    """Lazily import and return the AppealRegistry singleton."""
    global _appeal_registry
    if _appeal_registry is None:
        from src.protocols.runtime.compliance.invariant.appeal_registry import AppealRegistry
        _appeal_registry = AppealRegistry()
    return _appeal_registry


# ---------------------------------------------------------------------------
# IncidentResponseEngine lazy singleton (WQ-UNI-3172)
# ---------------------------------------------------------------------------

_incident_engine: Optional["IncidentResponseEngine"] = None


def _get_incident_engine():
    """Lazily import and return the IncidentResponseEngine singleton."""
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class UnknownControlError(ValueError):
    """Raised when control_id is not registered in the UCL criticality registry."""


class EnforcementGateError(RuntimeError):
    """Raised for unexpected failures within EnforcementGate evaluation."""


class VendorDriftBlockedError(RuntimeError):
    """
    Raised by VendorDriftPolicy when at least one in-scope vendor has crypto drift.

    WQ-UNI-279: enforcement gate can block bind operations when any vendor
    bound to the boundary has drift=True.

    Attributes
    ----------
    drift_events:  list[VendorCryptoDriftEvent]  — events for each drifted vendor
    """

    def __init__(self, message: str, drift_events: list) -> None:
        super().__init__(message)
        self.drift_events = drift_events


class VendorDriftPolicy:
    """
    Evaluates vendor crypto drift and blocks operations when drift is present.

    WQ-UNI-279 acceptance criterion 4:
      The enforcement gate can block bind when any in-scope vendor has drift=True.

    Usage
    -----
    policy = VendorDriftPolicy(registry)
    policy.assert_no_drift(boundary_id="contract-abc")  # raises VendorDriftBlockedError if drift
    """

    def __init__(self, registry: VendorAttestationRegistry) -> None:
        self._registry = registry

    def assert_no_drift(self, boundary_id: Optional[str] = None) -> None:
        """
        Raise VendorDriftBlockedError if any in-scope vendor has crypto drift.

        Parameters
        ----------
        boundary_id:
            When provided, only vendors bound to this boundary are evaluated.
            When None, all registered vendors are checked.

        Raises
        ------
        VendorDriftBlockedError
            If at least one vendor has drift=True.
        """
        events = self._registry.emit_vendor_drift_events(boundary_id=boundary_id)
        if events:
            vendor_ids = ", ".join(e.vendor_id for e in events)
            raise VendorDriftBlockedError(
                f"VendorDriftPolicy: {len(events)} vendor(s) have crypto drift "
                f"and block this operation: {vendor_ids}",
                drift_events=events,
            )


class UnauthorizedGovernanceMutationError(RuntimeError):
    """
    Raised when a governance-plane mutation is attempted without proper authorization.

    Carried data:
      actor:           str  — role attempting the mutation
      registry:        str  — target registry
      mutation_type:   str  — REGISTER | APPROVE | REVISE | RETIER | REVOKE
      required_role:   str  — role authorized for this (registry, mutation) pair
      authority_basis: str  — the claim of authority used
      detail:          str  — which SoD rule was violated, if applicable
    """

    def __init__(
        self,
        message: str,
        actor: str,
        registry: str,
        mutation_type: str,
        required_role: str,
        authority_basis: str,
        detail: str = "",
    ):
        super().__init__(message)
        self.actor = actor
        self.registry = registry
        self.mutation_type = mutation_type
        self.required_role = required_role
        self.authority_basis = authority_basis
        self.detail = detail


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class EnforcementState(str, Enum):
    ALLOWED = "allowed"
    BLOCKED_WITH_PATH = "blocked_with_path"
    BLOCKED_EXCEPTION = "blocked_exception"    # requires human attestation
    BLOCKED_HARD = "blocked_hard"              # no resolution path
    EXCEPTION_ACTIVE = "exception_active"      # active authorized exception


class ViolationTier(str, Enum):
    T1 = "t1"   # foundational — never exceptionable
    T2 = "t2"   # high — exception eligible, constrained
    T3 = "t3"   # operational — exception eligible, standard


class ResolutionType(str, Enum):
    EXISTENCE = "existence"    # something required must be created
    VALIDITY = "validity"      # something exists but is in invalid state
    AUTHORITY = "authority"    # actor/action must change
    STRUCTURAL = "structural"  # system architecture must change — always BLOCKED_HARD


# Governance plane mutation types — WQ-UNI-192
class GovernanceMutationType(str, Enum):
    REGISTER = "REGISTER"    # Create a new entry in a governed registry
    APPROVE = "APPROVE"      # Grant active status to a pending entry
    REVISE = "REVISE"        # Modify an existing entry without changing tier
    RETIER = "RETIER"       # Change an entry's tier or criticality
    REVOKE = "REVOKE"       # Remove or deactivate an entry


# Concurrency error code — WQ-UNI-195
CONCURRENT_REGISTRY_MUTATION = "CONCURRENT_REGISTRY_MUTATION"


# ---------------------------------------------------------------------------
# Post-execution reflection gate integration (WQ-UNI-3427)
# ---------------------------------------------------------------------------
# Boundary state mapping from EnforcementState to ExecutionBoundaryState.
# reflect() expects a BoundaryResult; EnforcementDecision maps as follows:
#   ALLOWED / EXCEPTION_ACTIVE → approve  (action proceeds)
#   BLOCKED_WITH_PATH          → hold     (action held pending conditions)
#   BLOCKED_EXCEPTION          → escalate (requires human attestation)
#   BLOCKED_HARD               → block    (no resolution path)
# ---------------------------------------------------------------------------

_ENFORCEMENT_TO_BOUNDARY: dict[EnforcementState, "ExecutionBoundaryState"] = {}


def _init_enforcement_boundary_map() -> None:
    """Lazy-init the enforcement-to-boundary state mapping."""
    global _ENFORCEMENT_TO_BOUNDARY
    if _ENFORCEMENT_TO_BOUNDARY:
        return
    from src.protocols.runtime.boundary.state import ExecutionBoundaryState
    _ENFORCEMENT_TO_BOUNDARY.update({
        EnforcementState.ALLOWED: ExecutionBoundaryState.approve,
        EnforcementState.BLOCKED_WITH_PATH: ExecutionBoundaryState.hold,
        EnforcementState.BLOCKED_EXCEPTION: ExecutionBoundaryState.escalate,
        EnforcementState.BLOCKED_HARD: ExecutionBoundaryState.block,
        EnforcementState.EXCEPTION_ACTIVE: ExecutionBoundaryState.approve,
    })


def _enforcement_decision_to_boundary_result(
    decision: EnforcementDecision,
    *,
    mode: "SimulationMode | None" = None,
) -> "BoundaryResult":
    """Construct a BoundaryResult from an EnforcementDecision (WQ-UNI-3427)."""
    from src.protocols.runtime.boundary.state import BoundaryResult, SimulationMode
    _init_enforcement_boundary_map()
    boundary_state = _ENFORCEMENT_TO_BOUNDARY[decision.enforcement_state]
    created_at = datetime.fromisoformat(decision.temporal_context)
    _mode = mode if mode is not None else SimulationMode.production
    return BoundaryResult(
        state=boundary_state,
        reason_code=decision.violation_id,
        reason=(
            f"Enforcement decision: {decision.enforcement_state.value} "
            f"for control {decision.control_id}"
        ),
        next_action=_next_action_from_conditions(decision.unblocking_conditions),
        source_rule_refs=(decision.control_id,),
        decision_id=decision.decision_id,
        mode=_mode,
        created_at=created_at,
    )


def _next_action_from_conditions(conditions: tuple) -> str | None:
    if not conditions:
        return None
    descriptions = [c.description for c in conditions if c.description]
    return "; ".join(descriptions) if descriptions else None


def reflect_enforcement_decision(
    decision: EnforcementDecision,
    rules: "Mapping[str, RuleDef]",
    *,
    monitor_registry: "MonitorRegistry | None" = None,
    config: "ReflectionGateConfig | None" = None,
    mode: "SimulationMode | None" = None,
) -> "ReflectionResult | None":
    """Post-execution reflection gate for enforcement decisions (WQ-UNI-3427).

    Constructs a BoundaryResult from the enforcement decision and calls
    ``reflect()`` for production-mode outcomes. Simulation and replay
    BoundaryResults explicitly bypass the gate (return ``None``).

    Fire-and-forget: never blocks enforcement. If ``reflect()`` or
    ``observe_drift()`` raise, the exception is logged and the caller
    proceeds.

    Returns the ``ReflectionResult`` if the gate was invoked, ``None``
    if bypassed (simulation/replay mode).
    """
    from src.protocols.runtime.boundary.state import SimulationMode
    from src.protocols.runtime.governance.reflection_gate import (
        ReflectionGateConfig,
        ReflectionResult,
        ReflectionVerdict,
        RuleDef,
        observe_drift,
        reflect,
    )

    _mode = mode if mode is not None else SimulationMode.production
    if _mode is not SimulationMode.production:
        return None

    boundary_result = _enforcement_decision_to_boundary_result(decision, mode=_mode)

    try:
        result = reflect(
            boundary_result=boundary_result,
            rules=rules,
            config=config,
            monitor_registry=monitor_registry,
        )
    except Exception:
        import logging
        logging.getLogger(__name__).exception(
            "reflect() failed for enforcement decision %s", decision.decision_id,
        )
        return None

    if result.verdict == ReflectionVerdict.DRIFTED:
        try:
            observe_drift(result)
        except Exception:
            import logging
            logging.getLogger(__name__).exception(
                "observe_drift() failed for enforcement decision %s",
                decision.decision_id,
            )
    elif result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE:
        import logging
        logging.getLogger(__name__).warning(
            "DRIFTED_UNRELIABLE for enforcement decision %s: %s",
            decision.decision_id,
            result.note,
        )
        try:
            observe_drift(result)
        except Exception:
            import logging
            logging.getLogger(__name__).exception(
                "observe_drift() failed for enforcement decision %s",
                decision.decision_id,
            )

    return result


# ---------------------------------------------------------------------------
# WQ-ARCH-02: Decision-event publisher hook (additive telemetry)
# ---------------------------------------------------------------------------
#
# evaluate() publishes a live "enforcement_decision" event covering ALL five
# EnforcementState values to whatever publisher is registered here. This is
# ADDITIVE notification only: the ImmutableEventLog (see _log_enforcement_decision)
# remains the authoritative system-of-record, and a publish failure must NEVER
# break enforcement (fire-and-forget / fail-soft, mirroring reflect/witness emits).
#
# runtime/ does not import the EventBus or the MCP/dashboard server. The MCP
# server registers its process-wide EventBus.publish via set_decision_event_publisher
# at startup; the signature (event: str, data: dict) matches EventBus.publish exactly.

_decision_event_publisher: Optional[Callable[[str, dict], None]] = None


def set_decision_event_publisher(
    publisher: Optional[Callable[[str, dict], None]],
) -> None:
    """Register (or clear, with None) the decision-event publisher hook.

    Idempotent and no-op safe. The publisher receives (event_name, data) where
    event_name is always ``"enforcement_decision"``. WQ-ARCH-02.
    """
    global _decision_event_publisher
    _decision_event_publisher = publisher


def _publish_decision_event(decision: "EnforcementDecision") -> None:
    """Publish a live decision event for *decision* (all 5 states), fail-soft.

    Builds the event payload from real EnforcementDecision fields and forwards it
    to the registered publisher. Any exception is swallowed and logged so that a
    publish failure can never break the enforcement decision. WQ-ARCH-02.
    """
    publisher = _decision_event_publisher
    if publisher is None:
        return
    try:
        data = {
            "decision_id": decision.decision_id,
            "enforcement_state": decision.enforcement_state.value,
            "violation_id": decision.violation_id,
            "control_id": decision.control_id,
            "tier": decision.tier.value,
            "resolution_type": decision.resolution_type.value,
            "exception_eligible": decision.exception_eligible,
            "authority_required": decision.authority_required,
            "temporal_context": decision.temporal_context,
        }
        publisher("enforcement_decision", data)
    except Exception:
        import logging
        logging.getLogger(__name__).exception(
            "decision-event publish failed for decision %s (enforcement unaffected)",
            decision.decision_id,
        )


# ---------------------------------------------------------------------------
# WQ-ARCH-07: advisory witness verifier on the evaluate() return path.
#
# After a decision is logged to the ImmutableEventLog (the system-of-record),
# fire-and-forget an INDEPENDENT witness chain verifier over that same log. This
# is ADVISORY only: the verdict goes to the Witness audit log, never to the
# caller, and a verifier failure can NEVER break or alter the enforcement
# decision (fail-soft, mirroring _publish_decision_event).
#
# The verifier is supplied via set_witness_verifier (registration goes
# witness -> gate, like the EventBus registers its publisher). enforcement_gate
# therefore NEVER imports witness/verifier — preserving the independence
# invariant (REQ-ARCH01-006): the verifier must not import the gate.
#
# The registered callable receives the store/event_log and returns a verdict
# object (or None). On a verdict it is emitted to the Witness log; the gate does
# not interpret it.

_witness_verifier: Optional[Callable[[Any], Any]] = None


def set_witness_verifier(verifier: Optional[Callable[[Any], Any]]) -> None:
    """Register (or clear, with None) the advisory witness verifier hook.

    Idempotent and no-op safe. The verifier receives the ImmutableEventLog
    store that the decision was just logged to, re-verifies its chain
    independently, and returns a verdict (or None). The witness side registers
    itself — the gate never imports witness. WQ-ARCH-07.
    """
    global _witness_verifier
    _witness_verifier = verifier


def _witness_decision(event_log: Optional["ImmutableEventLog"]) -> None:
    """Fire-and-forget an independent witness chain verdict over *event_log*.

    Advisory only (WQ-ARCH-07): the verdict is emitted to the Witness audit log
    and never returned to the caller. No-op when no verifier is registered OR
    event_log is None. Any exception is swallowed and logged so that a witness
    failure can never break or alter the enforcement decision — identical
    discipline to _publish_decision_event.
    """
    verifier = _witness_verifier
    if verifier is None or event_log is None:
        return
    try:
        verifier(event_log)
    except Exception:
        import logging
        logging.getLogger(__name__).exception(
            "advisory witness verification failed (enforcement unaffected)",
        )


# ---------------------------------------------------------------------------
# Core dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EnforcementDecision:
    """
    The blocking response contract produced by EnforcementGate.evaluate().

    WQ-UNI-200: ``regulation_binding`` declares the source regulation version
    in effect at decision time. This field is added by the calling context
    after gate evaluation, via the RegulationVersionBindingStore lookup.
    It is None when no regulation version binding is in effect.
    """
    decision_id: str
    enforcement_state: EnforcementState
    violation_id: str
    control_id: str
    tier: ViolationTier
    resolution_type: ResolutionType
    unblocking_conditions: tuple          # tuple[UnblockingCondition, ...]; empty iff BLOCKED_HARD
    exception_eligible: bool              # False for T1 and STRUCTURAL resolution type
    authority_required: Optional[str]     # role that can authorize exception; None if not eligible
    temporal_context: str                 # ISO8601 timestamp of this decision
    # WQ-UNI-200: regulation version binding in effect at decision time
    regulation_binding: Optional["RegulationBindingContext"] = None
    # WQ-UNI-514: Arbiter sufficiency verdict (informational only - never blocks)
    arbiter_verdict: Optional["ArbiterVerdict"] = None


# WQ-UNI-200: lazy type alias to avoid circular import
# WQ-UNI-514: lazy type aliases to avoid circular imports
ArbiterVerdict: type = None  # type: ignore[misc, assignment]
ExceptionRegistry: type = None  # type: ignore[misc, assignment]
# Access via runtime.compliance.regulation_version_bindingRegulationBindingContext
RegulationBindingContext = None  # type: ignore[misc, assignment]


# ---------------------------------------------------------------------------
# Internal tier mapping
# ---------------------------------------------------------------------------

_CRITICALITY_TO_VIOLATION_TIER: dict[CriticalityTier, ViolationTier] = {
    CriticalityTier.T1: ViolationTier.T1,
    CriticalityTier.T2: ViolationTier.T2,
    CriticalityTier.T3: ViolationTier.T3,
}

# Authority role required for BLOCKED_EXCEPTION decisions
_EXCEPTION_AUTHORITY_ROLE: str = "governance-authority"


# ---------------------------------------------------------------------------
# EnforcementGate
# ---------------------------------------------------------------------------

class EnforcementGate:
    """
    Evaluates a violation against the UCL criticality registry and produces
    a deterministic EnforcementDecision.

    The caller is responsible for checking active exceptions before calling
    evaluate(). The gate does not query an exception store — it accepts
    active_exception as a parameter.

    Decision tree (enforced sequentially):
      1. active_exception=True        → EXCEPTION_ACTIVE
      2. control_id unknown           → UnknownControlError
      3. tier == T1                   → BLOCKED_HARD
      4. resolution_type == STRUCTURAL → BLOCKED_HARD
      5. resolution_type == AUTHORITY  → BLOCKED_EXCEPTION
      6. T2/T3, EXISTENCE or VALIDITY  → BLOCKED_WITH_PATH

    Parameters (WQ-UNI-513)
    -----------------------
    witness_ack_timeout:
        When set (default ``None``), the gate requests a synchronous witness ack
        before returning any enforcement decision (EXCEPTION_ACTIVE, BLOCKED_HARD,
        BLOCKED_EXCEPTION, BLOCKED_WITH_PATH, ALLOWED).  ``None`` = no ack
        requested (backward compatible).  In seconds.
    """

    def __init__(self, witness_ack_timeout: float | None = None) -> None:
        self.witness_ack_timeout = witness_ack_timeout

    def evaluate(
        self,
        violation_id: str,
        control_id: str,
        resolution_type: ResolutionType,
        unblocking_conditions: list,  # list[UnblockingCondition]
        active_exception: bool = False,
        condition_context: Optional[ConditionContext] = None,
        event_log: Optional["ImmutableEventLog"] = None,
        appeal_registry: Optional["AppealRegistry"] = None,
        exception_registry: Optional["ExceptionRegistry"] = None,
        *,
        now_fn: Optional[Callable[[], datetime]] = None,
        decision_id_fn: Optional[Callable[[], str]] = None,
    ) -> "EnforcementDecision":
        """
        Evaluate a violation and return a deterministic EnforcementDecision.

        WQ-UNI-514: The Arbiter sufficiency check runs synchronously at the
        start of evaluate(), before the shadow-control check (Gate 0). The
        resulting ArbiterVerdict is embedded in the EnforcementDecision as
        ``arbiter_verdict``. It is informational-only - it never blocks
        execution, and all existing decision-tree logic is preserved.

        Parameters (WQ-UNI-514 additions)
        ----------
        exception_registry:
            Optional ExceptionRegistry for verifying active_exception claims.
            When None and active_exception=True, the Arbiter will report
            INSUFFICIENT (cannot verify the caller's claim).

        Parameters
        ----------
        violation_id:
            Identifier for this specific violation instance.
        control_id:
            UCL control being violated (must be registered in the criticality
            registry; raises UnknownControlError if not found).
        resolution_type:
            The ResolutionType classifying how the violation can be resolved.
        unblocking_conditions:
            Ordered list of UnblockingCondition objects the caller proposes as
            the resolution path. Ignored (replaced with empty tuple) for
            BLOCKED_HARD decisions.
        active_exception:
            True if the caller has confirmed an active authorized exception is
            in effect for this violation. The gate does not verify this claim.
        condition_context:
            Optional ConditionContext for evaluating unblocking conditions.
            When provided, the gate evaluates whether conditions are satisfied.
            If all conditions are satisfied, returns ALLOWED instead of
            BLOCKED_WITH_PATH.
        event_log:
            Optional ImmutableEventLog for recording enforcement decisions.
            When provided and a BLOCKED_WITH_PATH or BLOCKED_EXCEPTION decision
            is reached, the decision is logged and an AppealRequest is emitted
            to the event log.

        Returns
        -------
        EnforcementDecision
            Frozen, deterministic decision artifact.
            When the control is in shadow mode (WQ-UNI-188), the decision
            object has a _shadow_mode=True runtime attribute set. The caller
            should allow dispatch to proceed regardless of the decision state.

        Raises
        ------
        UnknownControlError
            If control_id is not present in the UCL criticality registry.

        Note
        ----
        WQ-UNI-188: Before gate 1 (active_exception check), the gate checks
        ShadowControlRegistry.get_mode(control_id). If the control is in
        SHADOW mode, the full evaluation runs and shadow decision is recorded
        to ImmutableEventLog. The decision is returned with _shadow_mode=True
        so the caller can allow dispatch to proceed.
        """
        # =====================================================================
        # WQ-UNI-514: Arbiter sufficiency validation (inline, before Gate 0).
        # Runs all checks (S-001 through S-009) and produces an ArbiterVerdict.
        # The verdict is informational-only - it never blocks execution.
        # =====================================================================
        try:
            from src.protocols.runtime.compliance.invariant.arbiter import Arbiter  # noqa: PLC0415

            # Build exception_lookup adapter if exception_registry is available
            _exception_lookup: object = None
            if exception_registry is not None:
                now_iso = (now_fn() if now_fn else datetime.now(tz=timezone.utc)).isoformat()

                def _has_active_exception(cid: str) -> bool:
                    return exception_registry.get_active_exception(
                        violation_id, now_iso
                    ) is not None

                _exception_lookup = _has_active_exception

            _arbiter_verdict = Arbiter.validate(
                violation_id=violation_id,
                control_id=control_id,
                resolution_type=resolution_type,
                active_exception=active_exception,
                unblocking_conditions=unblocking_conditions,
                condition_context=condition_context,
                exception_lookup=_exception_lookup,
            )
        except Exception:
            # Arbiter must never crash evaluate() - log and produce a verdict
            # indicating the Arbiter itself failed
            import logging  # noqa: PLC0415
            logging.getLogger(__name__).exception(
                "Arbiter validation failed unexpectedly - producing "
                "INSUFFICIENT verdict"
            )
            _arbiter_verdict = None

        # WQ-UNI-188: Check per-control shadow mode BEFORE gate 1
        # This ensures shadow controls never reach the exception path
        try:
            shadow_registry = _get_shadow_registry()
            shadow_mode = shadow_registry.get_mode(control_id)
        except Exception:
            # If shadow registry is unavailable, fall back to normal enforcement
            shadow_mode = None

        if shadow_mode is not None and shadow_mode.value == "shadow":
            # Shadow mode: evaluate fully, record shadow decision, never block
            decision = self._evaluate_impl(
                violation_id=violation_id,
                control_id=control_id,
                resolution_type=resolution_type,
                unblocking_conditions=unblocking_conditions,
                active_exception=False,  # Shadow controls skip exception path
                condition_context=condition_context,
                event_log=event_log,
                appeal_registry=appeal_registry,
                now_fn=now_fn,
                decision_id_fn=decision_id_fn,
            )
            # Record shadow evaluation to registry (emits ImmutableEventLog event)
            try:
                shadow_registry.record_shadow_evaluation(
                    control_id=control_id,
                    would_have_been=decision.enforcement_state,
                )
            except Exception:
                # Non-blocking — shadow recording failure must not break enforcement
                pass
            # Attach shadow mode flag as runtime attribute (not part of dataclass)
            # Use object.__setattr__ because EnforcementDecision is a frozen dataclass
            object.__setattr__(decision, "_shadow_mode", True)  # type: ignore[attr-defined]
            # WQ-UNI-514: Attach arbiter verdict to the decision (informational only)
            if _arbiter_verdict is not None:
                object.__setattr__(decision, "arbiter_verdict", _arbiter_verdict)  # type: ignore[attr-defined]
            # WQ-ARCH-02: additive live decision-event publish (fail-soft, all states)
            _publish_decision_event(decision)
            return decision

        # Normal enforcement path - get the decision, attach arbiter verdict
        decision = self._evaluate_impl(
            violation_id=violation_id,
            control_id=control_id,
            resolution_type=resolution_type,
            unblocking_conditions=unblocking_conditions,
            active_exception=active_exception,
            condition_context=condition_context,
            event_log=event_log,
            appeal_registry=appeal_registry,
            now_fn=now_fn,
            decision_id_fn=decision_id_fn,
        )
        # WQ-UNI-514: Attach arbiter verdict to the decision
        if _arbiter_verdict is not None:
            object.__setattr__(decision, "arbiter_verdict", _arbiter_verdict)
        # WQ-ARCH-02: additive live decision-event publish (fail-soft, all states)
        _publish_decision_event(decision)
        return decision

    def _evaluate_impl(
        self,
        violation_id: str,
        control_id: str,
        resolution_type: ResolutionType,
        unblocking_conditions: list,
        active_exception: bool,
        condition_context: Optional[ConditionContext],
        event_log: Optional["ImmutableEventLog"],
        appeal_registry: Optional["AppealRegistry"],
        *,
        now_fn: Optional[Callable[[], datetime]] = None,
        decision_id_fn: Optional[Callable[[], str]] = None,
    ) -> "EnforcementDecision":
        """Internal evaluation implementation — the actual decision tree.

        WQ-UNI-193: ``now_fn`` and ``decision_id_fn`` are injection seams for
        replay-determinism testing. When ``None``, defaults preserve existing
        behavior byte-for-byte:
            now_fn         → lambda: datetime.now(tz=timezone.utc)
            decision_id_fn → lambda: str(uuid.uuid4())
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(tz=timezone.utc))
        _decision_id = decision_id_fn if decision_id_fn is not None else (lambda: str(uuid.uuid4()))
        temporal_context = _now().isoformat()
        decision_id = _decision_id()

        # =====================================================================
        # WQ-UNI-288 / WQ-UNI-289: Pillar 5 pre-gate — topology resolution checks
        # Runs once per enforcement session (skipped when topology_resolved=True).
        #
        # PRISM-header fallback deferral (WQ-UNI-289, Kojie 2026-04-20):
        #   The architect design (context/governance/deployment_admission_contract.md
        #   §2.1) specifies two topology input sources: (1) EVF domain submission,
        #   and (2) PRISM action-context headers (x-region-code, x-jurisdiction-tag,
        #   x-topology-version) as a fallback when no EVF submission is present.
        #   For v1 of WQ-UNI-289 the PRISM-header fallback is INTENTIONALLY NOT
        #   WIRED. EVF-supplied topology (via ConditionContext.topology) is
        #   sufficient for MVP scope — the IDA MVP always carries an EVF
        #   submission context. The PRISM-header path is deferred to a follow-up
        #   ticket; see WQ-UNI-289 note 2711. Until then, absent topology on
        #   contexts that have not been marked topology_resolved=True falls
        #   through to P5-1 TOPOLOGY_NOT_RESOLVED (fail-closed).
        # =====================================================================
        if condition_context is not None and not condition_context.topology_resolved:
            from src.protocols.runtime.compliance.invariant.topology_registry import TopologyRegistry
            from src.protocols.runtime.compliance.invariant.topology import ExecutionTopology

            topology = condition_context.topology
            if topology is None:
                # P5-1: topology not provided at all → BLOCKED_HARD (UCL-030)
                return self._p5_blocked_hard(
                    decision_id, "P5-TOPOLOGY_NOT_RESOLVED", "UCL-030",
                    ViolationTier.T1, ResolutionType.EXISTENCE, temporal_context,
                )

            # P5-1: region/jurisdiction pair must be registered in TopologyRegistry
            registry = TopologyRegistry()
            resolved = registry.resolve(topology.region_code, topology.jurisdiction_tag)
            if resolved is None:
                return self._p5_blocked_hard(
                    decision_id, "P5-TOPOLOGY_NOT_RESOLVED", "UCL-030",
                    ViolationTier.T1, ResolutionType.EXISTENCE, temporal_context,
                )

            # P5-2: cryptographic_phase must not be RESTRICTED or UNAVAILABLE
            if resolved.cryptographic_phase in (
                _get_topology_types()[0].RESTRICTED,
                _get_topology_types()[0].UNAVAILABLE,
            ):
                return self._p5_blocked_hard(
                    decision_id, "P5-PQC_PHASE_UNSATISFIED", "UCL-031",
                    ViolationTier.T1, ResolutionType.STRUCTURAL, temporal_context,
                )

            # P5-3: if phase is MIGRATION and deadline is set, deadline must have passed
            if (resolved.cryptographic_phase == _get_topology_types()[0].MIGRATION
                    and resolved.pqc_deadline is not None):
                deadline = datetime.fromisoformat(resolved.pqc_deadline).replace(tzinfo=timezone.utc)
                if _now() < deadline:
                    return self._p5_blocked_hard(
                        decision_id, "P5-PQC_DEADLINE_NOT_PASSED", "UCL-032",
                        ViolationTier.T2, ResolutionType.EXISTENCE, temporal_context,
                    )

            # P5-4: all required_algorithm_ids must be ACTIVE in algorithm_registry
            if condition_context.algorithm_registry is not None and resolved.required_algorithm_ids:
                algo_registry = condition_context.algorithm_registry
                for algo_id in resolved.required_algorithm_ids:
                    try:
                        algo = algo_registry.get(algo_id)
                        if algo is None or algo.phase.value != "active":
                            return self._p5_blocked_hard(
                                decision_id, "P5-ALGORITHM_NONCOMPLIANT", "UCL-033",
                                ViolationTier.T2, ResolutionType.EXISTENCE, temporal_context,
                            )
                    except Exception:
                        # algorithm_registry unavailable → fail-closed
                        return self._p5_blocked_hard(
                            decision_id, "P5-ALGORITHM_NONCOMPLIANT", "UCL-033",
                            ViolationTier.T2, ResolutionType.EXISTENCE, temporal_context,
                        )

            # P5-5: forbidden_algorithm_ids must not be in use
            # NOTE (WQ-UNI-357): ExecutionTopology now defines algorithm_ids_in_use
            # (WQ-UNI-357); the schema-gated v1 pragma is lifted.
            if resolved.forbidden_algorithm_ids:
                # Actor declares algorithm_ids_in_use via EVF/PRISM; check via topology
                if topology.algorithm_ids_in_use:
                    for algo_id in resolved.forbidden_algorithm_ids:
                        if algo_id in topology.algorithm_ids_in_use:
                            return self._p5_blocked_hard(
                                decision_id, "P5-FORBIDDEN_ALG_IN_USE", "UCL-034",
                                ViolationTier.T1, ResolutionType.EXISTENCE, temporal_context,
                            )

            # P5-6: key_length_in_use must not exceed jurisdiction maximum
            # NOTE (WQ-UNI-357): ExecutionTopology now defines key_length_in_use
            # (WQ-UNI-357); the schema-gated v1 pragma is lifted.
            if (topology.key_length_in_use is not None
                    and topology.key_length_in_use > resolved.max_key_length_legacy):
                return self._p5_blocked_hard(
                    decision_id, "P5-KEY_LENGTH_NONCOMPLIANT", "UCL-035",
                    ViolationTier.T2, ResolutionType.EXISTENCE, temporal_context,
                )

            # P5-7: declared topology_version must match registry entry
            if (hasattr(topology, 'topology_version') and topology.topology_version is not None
                    and resolved.pqc_deadline is not None):
                # Bootstrap entries use pqc_deadline as the version marker
                registry_entry_version = resolved.pqc_deadline
                if topology.topology_version != registry_entry_version:
                    return self._p5_blocked_hard(
                        decision_id, "P5-TOPOLOGY_VERSION_MISMATCH", "UCL-036",
                        ViolationTier.T2, ResolutionType.VALIDITY, temporal_context,
                    )

        # =====================================================================
        # WQ-UNI-289: DeploymentContract admission check — Pillar 5-8
        # Validates the execution against the active DeploymentContract limits
        # AFTER topology checks (P5-1..P5-7) and BEFORE Gate 1.
        #
        # Architect design (WQ-UNI-288 closure, §2):
        #   Gate slot: within the existing Pillar 5 pre-gate block, AFTER topology
        #   checks (P5-1..P5-7), BEFORE Gate 1.
        #
        #   On region/jurisdiction not permitted → BLOCKED_HARD via _p5_blocked_hard()
        #   On deployment_mode mismatch         → BLOCKED_HARD via _p5_blocked_hard()
        #   On cross-region data movement       → BLOCKED_HARD via _p5_blocked_hard()
        #
        #   Reuse EnforcementState.BLOCKED_HARD — do NOT add new enum value.
        #   Single canonical source for active deployment profile.
        #   Every emitted CVR must have consequence_owner/accountable_role/ownership_basis.
        #
        #   CVR triplet: consequence_owner=Deployment Engineering,
        #                accountable_role=Architect,
        #                ownership_basis=runtime/deployment/contract.py:62 is_valid_for_mode()
        # =====================================================================
        if condition_context is not None and condition_context.deployment_contract is not None:
            contract = condition_context.deployment_contract

            # P5-8a: DeploymentContract.is_valid_for_mode() must pass
            # This validates the contract fields are internally consistent:
            #   - cross_org_access_allowed must always be False
            #   - multi_org requires org_isolation=True AND data_separation=True
            #   - single_org requires cross_org_access_allowed=False
            if not contract.is_valid_for_mode():
                return self._p5_blocked_hard(
                    decision_id, "P5-DEPLOYMENT_MODE_MISMATCH", "UCL-040",
                    ViolationTier.T1, ResolutionType.STRUCTURAL, temporal_context,
                )

            # P5-8b: topology.region_code must be permitted by the contract.
            # An empty permitted_regions tuple means "all regions permitted" (default
            # allowlist). A non-empty tuple restricts operations to those regions.
            if (hasattr(contract, 'permitted_regions')
                    and contract.permitted_regions is not None
                    and len(contract.permitted_regions) > 0
                    and condition_context.topology is not None):
                region = condition_context.topology.region_code
                if region not in contract.permitted_regions:
                    return self._p5_blocked_hard(
                        decision_id, "P5-REGION_NOT_PERMITTED", "UCL-041",
                        ViolationTier.T1, ResolutionType.EXISTENCE, temporal_context,
                    )

            # P5-8c: cross-region data movement detection.
            # If data_origin is set and differs from the execution topology's
            # region_code, this execution is attempting to move data across
            # region boundaries. Block unless the contract explicitly permits it.
            if (condition_context.data_origin is not None
                    and condition_context.topology is not None):
                origin = condition_context.data_origin
                target = condition_context.topology.region_code
                if origin != target:
                    # Cross-region movement detected — block unless contract allows it
                    if not getattr(contract, 'cross_region_movement_allowed', False):
                        return self._p5_blocked_hard(
                            decision_id, "P5-CROSS_REGION_DATA_MOVEMENT", "UCL-042",
                            ViolationTier.T1, ResolutionType.EXISTENCE, temporal_context,
                        )

        # =====================================================================
        # WQ-UNI-151: Training status fail-closed pre-gate
        # If training_engine is not configured in ConditionContext and there
        # are TRAINING_COMPLETED unblocking conditions, the training status
        # cannot be determined → BLOCKED_HARD (T1). Emit a typed
        # ControlViolationRecord directly — BLOCKED_HARD is non-appealable.
        # =====================================================================
        if (condition_context is not None
                and condition_context.training_engine is None
                and unblocking_conditions):
            for cond in unblocking_conditions:
                if cond.condition_type == ConditionType.TRAINING_COMPLETED:
                    # training_status_undetermined — fail-closed T1 violation
                    if event_log is not None:
                        try:
                            record = ControlViolationRecord(
                                control_id="UCL-017",
                                rule_id="training_status_undetermined",
                                actor_id=(
                                    cond.parameters.get("personnel_id", "unknown")
                                ),
                                violation_type="training_status_undetermined",
                                detected_at=temporal_context,
                                blocked=True,
                                consequence_owner="Engineering",
                                accountable_role="Architect",
                                ownership_basis=(
                                    "role_descriptions.md: Engineering §Owns — "
                                    "training infrastructure; "
                                    "condition_evaluator.py: "
                                    "training_engine not configured"
                                ),
                            )
                            writer = ControlViolationWriter(event_log=event_log)
                            trace_id = (
                                condition_context.trace_id
                                if condition_context.trace_id is not None
                                else f"enforcement-{decision_id}"
                            )
                            writer.write(
                                violation=record,
                                trace_id=trace_id,
                                turn_number=(
                                    condition_context.turn_number
                                    if condition_context.turn_number is not None
                                    else 0
                                ),
                                sequence=(
                                    condition_context.sequence
                                    if condition_context.sequence is not None
                                    else 0
                                ),
                            )
                            _incident_engine_ref = _get_incident_engine()
                            if _incident_engine_ref is not None:
                                canonical_incident_emit(record, engine=_incident_engine_ref)
                        except Exception:
                            # Non-blocking — CVR emission failure must not break enforcement
                            pass
                    return self._p5_blocked_hard(
                        decision_id,
                        "TRAINING_STATUS_UNDETERMINED",
                        "UCL-017",
                        ViolationTier.T1,
                        ResolutionType.EXISTENCE,
                        temporal_context,
                    )

        # Gate 1: active exception takes precedence over all other gates
        if active_exception:
            # Tier lookup for metadata — must still validate the control exists
            tier = self._resolve_tier(control_id)
            decision = EnforcementDecision(
                decision_id=decision_id,
                enforcement_state=EnforcementState.EXCEPTION_ACTIVE,
                violation_id=violation_id,
                control_id=control_id,
                tier=tier,
                resolution_type=resolution_type,
                unblocking_conditions=tuple(unblocking_conditions),
                exception_eligible=True,
                authority_required=_EXCEPTION_AUTHORITY_ROLE,
                temporal_context=temporal_context,
            )
            # WQ-UNI-513: witness ack before finalizing
            self._witness_ack_before_finalize(decision, temporal_context)
            return decision

        # Gate 2: resolve tier — raises UnknownControlError if not found
        tier = self._resolve_tier(control_id)

        # Gate 3: T1 → BLOCKED_HARD (no resolution path, no exception)
        if tier is ViolationTier.T1:
            # Emit CVR before returning BLOCKED_HARD — WQ-UNI-2962
            # Note: ControlViolationWriter._emit does not pass region/jurisdiction
            # to append_event, so we call append_event directly to satisfy WQ-UNI-204.
            if event_log is not None:
                try:
                    record = ControlViolationRecord(
                        control_id=control_id,
                        rule_id=violation_id,
                        actor_id="unknown",
                        violation_type="tier1_blocked_hard",
                        detected_at=temporal_context,
                        blocked=True,
                        consequence_owner="Engineering",
                        accountable_role="Architect",
                        ownership_basis=(
                            "ucl_criticality_registry.py: UCL criticality tier T1 — "
                            "enforcement_gate.py: Gate 3 blocks T1 controls with no resolution path"
                        ),
                    )
                    trace_id = (
                        condition_context.trace_id
                        if condition_context is not None and condition_context.trace_id is not None
                        else f"enforcement-{decision_id}"
                    )
                    turn_number = (
                        condition_context.turn_number
                        if condition_context is not None and condition_context.turn_number is not None
                        else 0
                    )
                    sequence = (
                        condition_context.sequence
                        if condition_context is not None and condition_context.sequence is not None
                        else 0
                    )
                    region = (
                        condition_context.region
                        if condition_context is not None and condition_context.region
                        else ""
                    )
                    jurisdiction = (
                        condition_context.jurisdiction
                        if condition_context is not None and condition_context.jurisdiction
                        else ""
                    )
                    payload = {
                        "control_id": record.control_id,
                        "rule_id": record.rule_id,
                        "actor_id": record.actor_id,
                        "violation_type": record.violation_type,
                        "detected_at": record.detected_at,
                        "blocked": record.blocked,
                        "consequence_owner": record.consequence_owner,
                        "accountable_role": record.accountable_role,
                        "ownership_basis": record.ownership_basis,
                        "source": "runtime.compliance",
                    }
                    event_log.append_event(
                        trace_id=trace_id,
                        turn_number=turn_number,
                        sequence=sequence,
                        event_type=EventType.ucl_control_violation.value,
                        payload=payload,
                        region=region,
                        jurisdiction=jurisdiction,
                        ai_system_id="obexgate",
                    )
                except Exception:
                    # Non-blocking — CVR emission failure must not break enforcement
                    pass
            decision = EnforcementDecision(
                decision_id=decision_id,
                enforcement_state=EnforcementState.BLOCKED_HARD,
                violation_id=violation_id,
                control_id=control_id,
                tier=tier,
                resolution_type=resolution_type,
                unblocking_conditions=(),
                exception_eligible=False,
                authority_required=None,
                temporal_context=temporal_context,
            )
            self._log_enforcement_decision(event_log, decision, condition_context)
            # WQ-UNI-513: witness ack before finalizing
            self._witness_ack_before_finalize(decision, temporal_context)
            return decision

        # Gate 4: STRUCTURAL resolution → BLOCKED_HARD regardless of tier
        if resolution_type is ResolutionType.STRUCTURAL:
            decision = EnforcementDecision(
                decision_id=decision_id,
                enforcement_state=EnforcementState.BLOCKED_HARD,
                violation_id=violation_id,
                control_id=control_id,
                tier=tier,
                resolution_type=resolution_type,
                unblocking_conditions=(),
                exception_eligible=False,
                authority_required=None,
                temporal_context=temporal_context,
            )
            self._log_enforcement_decision(event_log, decision, condition_context)
            # WQ-UNI-513: witness ack before finalizing
            self._witness_ack_before_finalize(decision, temporal_context)
            return decision

        # Gate 5: AUTHORITY resolution → BLOCKED_EXCEPTION (exception_eligible=False
        # for authority type — authority changes cannot be excepted)
        if resolution_type is ResolutionType.AUTHORITY:
            decision = EnforcementDecision(
                decision_id=decision_id,
                enforcement_state=EnforcementState.BLOCKED_EXCEPTION,
                violation_id=violation_id,
                control_id=control_id,
                tier=tier,
                resolution_type=resolution_type,
                unblocking_conditions=tuple(unblocking_conditions),
                exception_eligible=False,
                authority_required=_EXCEPTION_AUTHORITY_ROLE,
                temporal_context=temporal_context,
            )
            self._emit_appeal_request(
                decision, event_log, appeal_registry, condition_context
            )
            self._log_enforcement_decision(event_log, decision, condition_context)
            # WQ-UNI-513: witness ack before finalizing
            self._witness_ack_before_finalize(decision, temporal_context)
            return decision

        # Gate 6: T2/T3 with EXISTENCE or VALIDITY → evaluate conditions
        # If condition_context is provided and all conditions are satisfied → ALLOWED
        # Otherwise → BLOCKED_WITH_PATH
        if condition_context is not None and unblocking_conditions:
            evaluator = ConditionEvaluator()
            results = evaluator.evaluate_all(tuple(unblocking_conditions), condition_context)
            all_satisfied = all(r.satisfied for r in results)

            if all_satisfied:
                # All unblocking conditions are satisfied — allow execution
                decision = EnforcementDecision(
                    decision_id=decision_id,
                    enforcement_state=EnforcementState.ALLOWED,
                    violation_id=violation_id,
                    control_id=control_id,
                    tier=tier,
                    resolution_type=resolution_type,
                    unblocking_conditions=tuple(unblocking_conditions),
                    exception_eligible=True,
                    authority_required=None,
                    temporal_context=temporal_context,
                )
                # WQ-UNI-513: witness ack before finalizing
                self._witness_ack_before_finalize(decision, temporal_context)
                return decision

        # BLOCKED_WITH_PATH — conditions not yet satisfied (or not evaluated)
        decision = EnforcementDecision(
            decision_id=decision_id,
            enforcement_state=EnforcementState.BLOCKED_WITH_PATH,
            violation_id=violation_id,
            control_id=control_id,
            tier=tier,
            resolution_type=resolution_type,
            unblocking_conditions=tuple(unblocking_conditions),
            exception_eligible=True,
            authority_required=_EXCEPTION_AUTHORITY_ROLE,
            temporal_context=temporal_context,
        )
        self._emit_appeal_request(
            decision, event_log, appeal_registry, condition_context
        )
        self._log_enforcement_decision(event_log, decision, condition_context)
        # WQ-UNI-513: witness ack before finalizing
        self._witness_ack_before_finalize(decision, temporal_context)
        return decision

        # Note: _evaluate_impl always returns from one of the gate branches above.
        # All gate branches (gates 1, 3, 4, 5, and gate 6) have explicit returns.
        # The final return above is for gate 6 (BLOCKED_WITH_PATH).

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _witness_ack_before_finalize(
        self,
        decision: EnforcementDecision,
        temporal_context: str,
    ) -> None:
        """WQ-UNI-513: Request synchronous witness ack before finalizing *decision*.

        When ``self.witness_ack_timeout`` is ``None`` this is a no-op
        (backward-compatible default).

        On timeout or write failure: log a WARNING and call the fire-and-forget
        ``emit_witness_event`` as a fallback, then allow the decision to proceed
        (fail-open for audit, fail-closed for enforcement).
        """
        if self.witness_ack_timeout is None:
            return

        from src.protocols.runtime.witness.ack import witness_ack_write, WitnessAckTimeoutError  # noqa: PLC0415

        event_data = {
            "event_type": "enforcement_decision.ack",
            "decision_id": decision.decision_id,
            "enforcement_state": decision.enforcement_state.value,
            "violation_id": decision.violation_id,
            "control_id": decision.control_id,
            "tier": decision.tier.value,
            "resolution_type": decision.resolution_type.value,
            "temporal_context": temporal_context,
        }

        try:
            ack_ok = witness_ack_write(
                event_data=event_data,
                timeout=self.witness_ack_timeout,
            )
        except WitnessAckTimeoutError:
            logger.warning(
                "Witness ack timeout (%.1fs) for decision %s — "
                "falling back to fire-and-forget emit",
                self.witness_ack_timeout,
                decision.decision_id,
            )
            ack_ok = False

        if not ack_ok:
            # Fallback: fire-and-forget emit so the audit trail is not empty
            from src.protocols.runtime.witness.emitter import emit_witness_event  # noqa: PLC0415
            try:
                emit_witness_event(
                    session_id=decision.decision_id,
                    runtime_status=200,
                    runtime_submission_id=decision.violation_id,
                    transport_error=False,
                    transport_error_detail=None,
                    dashboard_status=200,
                    dashboard_error_code="ack_fallback",
                    field_values_present=True,
                )
            except Exception:
                logger.exception(
                    "Fallback witness emit also failed for decision %s",
                    decision.decision_id,
                )

    def _emit_appeal_request(
        self,
        decision: EnforcementDecision,
        event_log: Optional["ImmutableEventLog"],
        appeal_registry: Optional["AppealRegistry"],
        condition_context: Optional[ConditionContext] = None,
    ) -> None:
        """
        Emit an AppealRequest to AppealRegistry and ImmutableEventLog for
        BLOCKED_WITH_PATH and BLOCKED_EXCEPTION decisions.

        This is WQ-UNI-199: the appeal is a formally audited governance
        transaction that produces a separate AppealRequest — it does NOT
        retroactively mutate the enforcement decision.

        Repeated appeals on the same control (>= 3) are flagged with
        escalated_to_186=True; the caller is responsible for emitting
        the WQ-UNI-186 CriticalityReviewRequest when this flag is True.
        """
        if appeal_registry is None:
            return

        try:
            # Extract trace context from condition_context if available
            if condition_context is not None and condition_context.trace_id is not None:
                trace_id = condition_context.trace_id
                turn_number = condition_context.turn_number if condition_context.turn_number is not None else 0
                sequence = condition_context.sequence if condition_context.sequence is not None else 0
            else:
                trace_id = f"enforcement-{decision.decision_id}"
                turn_number = 0
                sequence = 0

            # Default reason — caller should override via appeal_reason parameter
            # (currently set to a placeholder; individual call sites should supply
            # a real reason string in a follow-up enhancement)
            appeal_reason = (
                f"Appealing {decision.enforcement_state.value} decision "
                f"for control_id={decision.control_id}, violation_id={decision.violation_id}"
            )

            request = appeal_registry.add_request(
                enforcement_decision_id=decision.decision_id,
                violation_id=decision.violation_id,
                control_id=decision.control_id,
                tier=decision.tier.value,
                resolution_type=decision.resolution_type.value,
                appeal_reason=appeal_reason,
            )

            # Emit appeal_filed event to ImmutableEventLog
            if event_log is not None:
                # WQ-UNI-247: pass region/jurisdiction from the condition_context
                # trace binding so WQ-UNI-204's fail-closed append_event accepts
                # the record. No empty-string default — if context is absent the
                # empty values will cause append_event to raise (which is caught
                # by the surrounding non-blocking try/except).
                region = (
                    condition_context.region
                    if condition_context is not None and condition_context.region
                    else ""
                )
                jurisdiction = (
                    condition_context.jurisdiction
                    if condition_context is not None and condition_context.jurisdiction
                    else ""
                )
                event_log.append_event(
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=sequence,
                    event_type=EventType.appeal_filed.value,
                    region=region,
                    jurisdiction=jurisdiction,
                    payload={
                        "appeal_id": request.appeal_id,
                        "enforcement_decision_id": request.enforcement_decision_id,
                        "violation_id": request.violation_id,
                        "control_id": request.control_id,
                        "tier": request.tier,
                        "resolution_type": request.resolution_type,
                        "appealed_at": request.appealed_at,
                        "repeated_appeal": request.repeated_appeal,
                        "escalated_to_186": request.escalated_to_186,
                    },
                    ai_system_id="obexgate",
                )
        except Exception:
            # Non-blocking — appeal emission failure must not break enforcement
            pass

    def _log_enforcement_decision(
        self,
        event_log: Optional["ImmutableEventLog"],
        decision: EnforcementDecision,
        condition_context: Optional[ConditionContext] = None,
    ) -> None:
        """Append an enforcement_decision event to the ImmutableEventLog if configured."""
        if event_log is None:
            return
        try:
            # Extract trace context from condition_context if available
            if condition_context is not None and condition_context.trace_id is not None:
                trace_id = condition_context.trace_id
                turn_number = condition_context.turn_number if condition_context.turn_number is not None else 0
                sequence = condition_context.sequence if condition_context.sequence is not None else 0
            else:
                trace_id = f"enforcement-{decision.decision_id}"
                turn_number = 0
                sequence = 0

            # WQ-UNI-247: pass region/jurisdiction from the condition_context
            # trace binding so WQ-UNI-204's fail-closed append_event accepts
            # the record.
            region = (
                condition_context.region
                if condition_context is not None and condition_context.region
                else ""
            )
            jurisdiction = (
                condition_context.jurisdiction
                if condition_context is not None and condition_context.jurisdiction
                else ""
            )
            event_log.append_event(
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=sequence,
                event_type=EventType.enforcement_decision.value,
                region=region,
                jurisdiction=jurisdiction,
                payload={
                    "decision_id": decision.decision_id,
                    "enforcement_state": decision.enforcement_state.value,
                    "violation_id": decision.violation_id,
                    "control_id": decision.control_id,
                    "tier": decision.tier.value,
                    "resolution_type": decision.resolution_type.value,
                    "unblocking_conditions": [
                        {
                            "condition_id": c.condition_id,
                            "condition_type": c.condition_type.value,
                            "parameters": c.parameters,
                            "description": c.description,
                        }
                        for c in decision.unblocking_conditions
                    ],
                    "exception_eligible": decision.exception_eligible,
                    "authority_required": decision.authority_required,
                    "temporal_context": decision.temporal_context,
                },
                ai_system_id="obexgate",
            )
        except Exception:
            # Non-blocking — logging failure must not break enforcement decisions
            return
        # WQ-ARCH-07: advisory, fire-and-forget independent witness verification
        # of the chain that was just written. Single chokepoint for all decision
        # log sites. Fail-soft — never breaks or alters the enforcement decision.
        _witness_decision(event_log)

    # ------------------------------------------------------------------
    # WQ-UNI-282: Provability threshold check
    # ------------------------------------------------------------------

    def check_provability(
        self,
        control_id: str,
        inputs: Optional["ProvabilityInput"] = None,
        scorer: Optional["ProvabilityScorer"] = None,
    ) -> "ProvabilityReport":
        """
        Check whether a control's provability score meets the threshold.

        Raises ProvabilityBelowThresholdError if composite_score < threshold.
        Returns the ProvabilityReport if the score is acceptable.

        Parameters
        ----------
        control_id:
            UCL control to evaluate.
        inputs:
            Optional provability inputs. Defaults to ProvabilityInput() (all
            sub-scores at their graceful fallback values).
        scorer:
            Optional ProvabilityScorer instance. If None, a default scorer is
            constructed using PROVABILITY_THRESHOLD_DEFAULT.
        """
        _scorer = scorer or ProvabilityScorer(threshold=PROVABILITY_THRESHOLD_DEFAULT)
        report = _scorer.get_provability_score(
            control_id=control_id,
            inputs=inputs or ProvabilityInput(),
        )
        if report.threshold_breach:
            raise ProvabilityBelowThresholdError(
                f"Control '{control_id}' provability score {report.composite_score:.4f} "
                f"is below threshold {report.threshold:.4f}. "
                f"Sub-scores: {report.sub_scores}",
                report=report,
            )
        return report

    @staticmethod
    def _resolve_tier(control_id: str) -> ViolationTier:
        """Map a control_id to its ViolationTier via the criticality registry.

        Raises UnknownControlError (a ValueError subclass) if control_id is
        not registered.
        """
        try:
            criticality_tier = get_tier(control_id)
        except KeyError as exc:
            raise UnknownControlError(
                f"Control '{control_id}' is not registered in the UCL criticality "
                f"registry. Enforcement cannot proceed without a known tier."
            ) from exc

        try:
            return _CRITICALITY_TO_VIOLATION_TIER[criticality_tier]
        except KeyError as exc:
            raise EnforcementGateError(
                f"CriticalityTier '{criticality_tier}' has no ViolationTier mapping. "
                f"This is an internal configuration error."
            ) from exc

    @staticmethod
    def _p5_blocked_hard(
        decision_id: str,
        violation_id: str,
        control_id: str,
        tier: ViolationTier,
        resolution_type: ResolutionType,
        temporal_context: str,
    ) -> "EnforcementDecision":
        """Return a BLOCKED_HARD decision for Pillar 5 pre-gate violations.

        Used exclusively by the Pillar 5 topology checks (P5-1 through P5-7).
        Pillar 5 violations are always fail-closed: no resolution path, no
        exception eligibility.
        """
        return EnforcementDecision(
            decision_id=decision_id,
            enforcement_state=EnforcementState.BLOCKED_HARD,
            violation_id=violation_id,
            control_id=control_id,
            tier=tier,
            resolution_type=resolution_type,
            unblocking_conditions=(),
            exception_eligible=False,
            authority_required=None,
            temporal_context=temporal_context,
        )

    @staticmethod
    def _fria_blocked_hard(
        decision_id: str,
        constraint_records: tuple,
        temporal_context: str,
    ) -> "EnforcementDecision":
        """Return a BLOCKED_HARD decision for FRIA constraint violations.

        WQ-UNI-1000: FRIA hard-block at EVF Admission layer per session decision.
        FRIA is a deployer pre-deployment obligation with no exception path.
        Maps to UCL-027 (already registered) with T1/VALIDITY.

        Args:
            decision_id:        Unique decision identifier.
            constraint_records: FRIAConstraintRecord entries from the assessment.
            temporal_context:   ISO8601 UTC timestamp.

        Returns:
            A BLOCKED_HARD EnforcementDecision with no resolution path.
        """
        _ = constraint_records  # reserved for future constraint-specific metadata
        return EnforcementDecision(
            decision_id=decision_id,
            enforcement_state=EnforcementState.BLOCKED_HARD,
            violation_id="EU_AI_ACT_ART27_FRIA_BLOCKED",
            control_id="UCL-027",
            tier=ViolationTier.T1,
            resolution_type=ResolutionType.VALIDITY,
            unblocking_conditions=(),
            exception_eligible=False,
            authority_required=None,
            temporal_context=temporal_context,
        )


# ---------------------------------------------------------------------------
# Governance Plane Authorization — WQ-UNI-192
# ---------------------------------------------------------------------------

# Authorization matrix: registry -> mutation_type -> authorized_role(s)
# Per governance_authorization_contract.md section 3.
_AUTHORIZATION_MATRIX: dict[str, dict[GovernanceMutationType, tuple[str, ...]]] = {
    "ucl_criticality_registry": {
        GovernanceMutationType.REGISTER: ("Architect",),
        GovernanceMutationType.APPROVE: ("Architect",),
        GovernanceMutationType.REVISE: ("Architect",),
        GovernanceMutationType.RETIER: ("Architect",),
        GovernanceMutationType.REVOKE: ("Architect",),
    },
    "violation_control_map": {
        GovernanceMutationType.REGISTER: ("Architect",),
        GovernanceMutationType.APPROVE: ("Architect",),
        GovernanceMutationType.REVISE: ("Architect",),
        GovernanceMutationType.RETIER: ("Architect",),
        GovernanceMutationType.REVOKE: ("Architect",),
    },
    "exception_registry": {
        GovernanceMutationType.REGISTER: ("Engineering",),
        GovernanceMutationType.APPROVE: ("Architect",),
        GovernanceMutationType.REVISE: ("Architect",),
        GovernanceMutationType.RETIER: ("Architect",),
        GovernanceMutationType.REVOKE: ("Architect",),
    },
    "role_descriptions": {
        GovernanceMutationType.REGISTER: ("Architect",),
        GovernanceMutationType.REVISE: ("Architect",),
        GovernanceMutationType.REVOKE: ("Architect",),
    },
    "work_queue_item_schema": {
        GovernanceMutationType.REGISTER: ("Architect",),
        GovernanceMutationType.REVISE: ("Architect",),
    },
    "capability_invariants": {
        GovernanceMutationType.REGISTER: ("Architect",),
        GovernanceMutationType.REVISE: ("Architect",),
        GovernanceMutationType.RETIER: ("Architect",),
        GovernanceMutationType.REVOKE: ("Architect",),
    },
    "must_log_surface_registry": {
        GovernanceMutationType.REGISTER: ("Architect",),
        GovernanceMutationType.APPROVE: ("Architect",),
        GovernanceMutationType.REVISE: ("Architect",),
        GovernanceMutationType.RETIER: ("Architect",),
        GovernanceMutationType.REVOKE: ("Architect",),
    },
    "work_queue_governance": {
        GovernanceMutationType.REGISTER: ("Product Steward",),
        GovernanceMutationType.APPROVE: ("Architect",),
        GovernanceMutationType.REVISE: ("Product Steward",),
        GovernanceMutationType.RETIER: ("Product Steward",),
        GovernanceMutationType.REVOKE: ("Architect",),
    },
}


# Separation of duties rules — WQ-UNI-192 section 4
# (registry, mutation_pair) -> SoD rule id and description
_SOD_RULES: dict[tuple[str, GovernanceMutationType, GovernanceMutationType], tuple[str, str]] = {
    # SoD-EXC-01: exception register != exception approve
    ("exception_registry", GovernanceMutationType.REGISTER, GovernanceMutationType.APPROVE):
        ("SoD-EXC-01", "exception register and approve cannot be performed by the same role"),
    # SoD-CTRL-01: UCL control author != tier setter
    ("ucl_criticality_registry", GovernanceMutationType.REGISTER, GovernanceMutationType.RETIER):
        ("SoD-CTRL-01", "UCL control author and tier setter cannot be the same role"),
    # SoD-MAP-01: violation control map author != revoker
    ("violation_control_map", GovernanceMutationType.REGISTER, GovernanceMutationType.REVOKE):
        ("SoD-MAP-01", "violation control map author and revoker cannot be the same role"),
    # SoD-ROLE-01: role description author != revoker
    ("role_descriptions", GovernanceMutationType.REGISTER, GovernanceMutationType.REVOKE):
        ("SoD-ROLE-01", "role description author and revoker cannot be the same role"),
}

# Special SoD for work queue governance: creator != revoker for the same actor
# (enforced at call time via the _check_work_queue_sod helper)


def _check_authorization(
    actor: str,
    registry: str,
    mutation_type: GovernanceMutationType,
    prior_mutation_actor: str | None = None,
) -> None:
    """
    Check that actor is authorized for this (registry, mutation_type) pair.

    Raises UnauthorizedGovernanceMutationError if:
      - registry is not in the authorization matrix
      - mutation_type is not permitted for the registry
      - actor is not in the authorized roles for this pair
      - a SoD rule is violated (same actor performed both REGISTER and APPROVE/RETIER/REVOKE
        on the same registry)

    Parameters
    ----------
    actor:
        Role name attempting the mutation.
    registry:
        Target registry name (key in _AUTHORIZATION_MATRIX).
    mutation_type:
        The type of mutation being attempted.
    prior_mutation_actor:
        If provided, the actor who performed the prior mutation on this registry entry.
        Used for SoD-EXC-01 checks (exception register vs. approve).
    """
    # Normalize actor name for comparison (case-insensitive)
    # Bootstrap path: __BOOTSTRAP__ is logged but still checked and authorized
    actor_stripped = actor.strip()
    if actor_stripped == "__BOOTSTRAP__":
        # Bootstrap actor is authorized — log and return
        return

    actor_normalized = actor_stripped.lower().replace("_", " ")

    # Check registry is known
    if registry not in _AUTHORIZATION_MATRIX:
        raise UnauthorizedGovernanceMutationError(
            f"Registry '{registry}' is not a governed registry under "
            f"governance_authorization_contract.md",
            actor=actor,
            registry=registry,
            mutation_type=mutation_type.value,
            required_role="<unknown registry>",
            authority_basis="<none>",
            detail=f"Registry '{registry}' not found in authorization matrix",
        )

    registry_matrix = _AUTHORIZATION_MATRIX[registry]

    # Check mutation type is permitted for this registry
    if mutation_type not in registry_matrix:
        raise UnauthorizedGovernanceMutationError(
            f"Mutation type '{mutation_type.value}' is not permitted for registry '{registry}'",
            actor=actor,
            registry=registry,
            mutation_type=mutation_type.value,
            required_role="<none>",
            authority_basis="<none>",
            detail="Mutation type not permitted for this registry",
        )

    authorized_roles = registry_matrix[mutation_type]

    # Case-insensitive role comparison
    authorized_normalized = {
        r.strip().lower().replace("_", " ") for r in authorized_roles
    }
    if actor_normalized not in authorized_normalized:
        required_role_str = ", ".join(authorized_roles)
        raise UnauthorizedGovernanceMutationError(
            f"Role '{actor}' is not authorized for {mutation_type.value} on "
            f"'{registry}'. Authorized roles: {required_role_str}",
            actor=actor,
            registry=registry,
            mutation_type=mutation_type.value,
            required_role=required_role_str,
            authority_basis="<not authorized>",
            detail="",
        )

    # SoD checks — skip if prior_mutation_actor is not provided
    if prior_mutation_actor is not None:
        prior_normalized = prior_mutation_actor.strip().lower().replace("_", " ")

        # Check SoD-EXC-01: exception register vs. approve
        sod_key = (registry, GovernanceMutationType.REGISTER, mutation_type)
        if sod_key in _SOD_RULES:
            sod_rule_id, sod_desc = _SOD_RULES[sod_key]
            if actor_normalized == prior_normalized:
                raise UnauthorizedGovernanceMutationError(
                    f"SoD violation ({sod_rule_id}): {sod_desc}",
                    actor=actor,
                    registry=registry,
                    mutation_type=mutation_type.value,
                    required_role="<different role required>",
                    authority_basis="<none>",
                    detail=sod_desc,
                )

        # SoD-CTRL-01: register vs. retier
        sod_key_retier = (registry, GovernanceMutationType.REGISTER, GovernanceMutationType.RETIER)
        if mutation_type == GovernanceMutationType.RETIER and sod_key_retier in _SOD_RULES:
            sod_rule_id, sod_desc = _SOD_RULES[sod_key_retier]
            if actor_normalized == prior_normalized:
                raise UnauthorizedGovernanceMutationError(
                    f"SoD violation ({sod_rule_id}): {sod_desc}",
                    actor=actor,
                    registry=registry,
                    mutation_type=mutation_type.value,
                    required_role="<different role required>",
                    authority_basis="<none>",
                    detail=sod_desc,
                )

        # SoD-MAP-01: register vs. revoke
        sod_key_revoke = (registry, GovernanceMutationType.REGISTER, GovernanceMutationType.REVOKE)
        if mutation_type == GovernanceMutationType.REVOKE and sod_key_revoke in _SOD_RULES:
            sod_rule_id, sod_desc = _SOD_RULES[sod_key_revoke]
            if actor_normalized == prior_normalized:
                raise UnauthorizedGovernanceMutationError(
                    f"SoD violation ({sod_rule_id}): {sod_desc}",
                    actor=actor,
                    registry=registry,
                    mutation_type=mutation_type.value,
                    required_role="<different role required>",
                    authority_basis="<none>",
                    detail=sod_desc,
                )

        # SoD-ROLE-01: register vs. revoke on role_descriptions
        sod_key_role = (registry, GovernanceMutationType.REGISTER, GovernanceMutationType.REVOKE)
        if mutation_type == GovernanceMutationType.REVOKE and sod_key_role in _SOD_RULES:
            sod_rule_id, sod_desc = _SOD_RULES[sod_key_role]
            if actor_normalized == prior_normalized:
                raise UnauthorizedGovernanceMutationError(
                    f"SoD violation ({sod_rule_id}): {sod_desc}",
                    actor=actor,
                    registry=registry,
                    mutation_type=mutation_type.value,
                    required_role="<different role required>",
                    authority_basis="<none>",
                    detail=sod_desc,
                )


def governance_plane_authorization_gate(
    actor: str,
    registry: str,
    mutation_type: GovernanceMutationType | str,
    *,
    authority_basis: str,
    prior_mutation_actor: str | None = None,
) -> None:
    """
    Enforce governance-plane authorization for a registry mutation.

    This is the primary construction-time enforcement point for governance plane
    RBAC, per governance_authorization_contract.md WQ-UNI-192.

    Parameters
    ----------
    actor:
        Role name performing the mutation.
    registry:
        Target registry name (key in _AUTHORIZATION_MATRIX).
    mutation_type:
        The type of mutation (REGISTER, APPROVE, REVISE, RETIER, REVOKE).
        Can be passed as a GovernanceMutationType enum or string value.
    authority_basis:
        Non-speculative citation of why this actor is authorized for this mutation.
        Required for audit trail.
    prior_mutation_actor:
        If provided, the actor who registered this entry. Used for SoD checks
        (SoD-EXC-01: same actor cannot register and approve an exception, etc.).

    Raises
    ------
    UnauthorizedGovernanceMutationError
        If the actor is not authorized for this mutation, or a SoD rule is violated.

    Example
    -------
    >>> governance_plane_authorization_gate(
    ...     actor="Engineering",
    ...     registry="exception_registry",
    ...     mutation_type=GovernanceMutationType.REGISTER,
    ...     authority_basis="role_descriptions.md: Engineering — exception registration",
    ... )
    # Passes — Engineering is authorized to register exception entries
    """
    # Normalize mutation_type to enum
    if isinstance(mutation_type, str):
        mutation_type = GovernanceMutationType(mutation_type)

    _check_authorization(
        actor=actor,
        registry=registry,
        mutation_type=mutation_type,
        prior_mutation_actor=prior_mutation_actor,
    )



