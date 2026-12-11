"""
runtime/operator_surface/operator_surface_service.py -- WQ-UNI-208

EU AI Act Article 14 Human Oversight Surface — Operator Surface Service.

Provides the headless service layer for designated operators to:
  (a) interpret OBEXGATE decisions in context
  (b) override an admitted action with reasoning
  (c) halt execution
  (d) hand over control with traced state

Each action is owned (WQ-UNI-176 consequence_owner required) and audited
(WQ-UNI-191 ImmutableEventLog with Art-14 binding).

Authority: WQ-UNI-208 engineering handoff packet (2026-04-16)
WQ-UNI-179: Role layer integration
WQ-UNI-184: Tier-1 hard blocks
WQ-UNI-191: ImmutableEventLog
WQ-UNI-204: region/jurisdiction binding
"""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Optional

from src.protocols.runtime.admissibility.role_resolver import validate_role
from src.protocols.runtime.compliance.eu_ai_act.annex_iii_schema import (
    AnnexIIICategory,
    ANNEX_III_CATEGORIES,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementState,
    ViolationTier,
)
from src.protocols.runtime.operator_surface.art14_event_types import (
    art14_handover,
    art14_halt,
    art14_interpret,
    art14_oversight_violation,
    art14_override,
    art14_resume,
)
from src.protocols.runtime.operator_surface.exceptions import (
    Art14SurfaceNotApplicableError,
    DecisionNotFoundError,
    HandoverValidationError,
    InvalidResumeTokenError,
    MissingConsequenceOwnerError,
    MissingJustificationError,
    NotHaltedError,
    OperatorRoleUnresolvableError,
    SystemHaltedError,
    Tier1OverrideRejection,
)
from src.protocols.runtime.operator_surface.halt_state_machine import HaltStateMachine
from src.protocols.runtime.operator_surface.schemas import (
    HaltAction,
    HaltResult,
    HandoverAction,
    HandoverResult,
    InterpretAction,
    InterpretResult,
    OperatorSurfaceAction,
    OverrideAction,
    OverrideResult,
    ResumeAction,
    ResumeResult,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.eu_ai_act.annex_iii import AnnexIIIClassificationEngine


# ---------------------------------------------------------------------------
# EnforcementDecision store (in-memory lookup for interpret)
# ---------------------------------------------------------------------------

# In a full runtime, decisions would be stored in a durable store.
# For this implementation, we use an in-memory dict keyed by decision_id.
_ENFORCEMENT_DECISIONS: dict[str, EnforcementDecision] = {}


def register_enforcement_decision(decision: EnforcementDecision) -> None:
    """Register an EnforcementDecision for later lookup by interpret/override."""
    _ENFORCEMENT_DECISIONS[decision.decision_id] = decision


def get_enforcement_decision(decision_id: str) -> EnforcementDecision:
    """Retrieve a registered EnforcementDecision by decision_id."""
    decision = _ENFORCEMENT_DECISIONS.get(decision_id)
    if decision is None:
        raise DecisionNotFoundError(
            f"No enforcement decision found for decision_id {decision_id!r}"
        )
    return decision


# ---------------------------------------------------------------------------
# OperatorSurfaceService
# ---------------------------------------------------------------------------

class OperatorSurfaceService:
    """
    Headless operator surface service for EU AI Act Art-14 human oversight.

    Supports four operator actions: interpret, override, halt, handover.
    All actions emit Art-14-bound events to ImmutableEventLog.

    Parameters
    ----------
    event_log:
        ImmutableEventLog instance for Art-14 event emission.
    region:
        WQ-UNI-204 region binding (e.g. "EU"). Required for all events.
    jurisdiction:
        WQ-UNI-204 jurisdiction binding (e.g. "EU"). Required for all events.
    annex_classifier:
        Optional AnnexIIIClassificationEngine for Annex III high-risk gate.
        If provided, actions targeting non-high-risk controls will be rejected.
        If omitted, the Annex III gate is not enforced.
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        region: str,
        jurisdiction: str,
        annex_classifier: Optional["AnnexIIIClassificationEngine"] = None,
    ) -> None:
        self._event_log = event_log
        self._region = region
        self._jurisdiction = jurisdiction
        self._annex_classifier = annex_classifier
        self._halt_sm = HaltStateMachine(
            event_log=event_log,
            region=region,
            jurisdiction=jurisdiction,
        )

    # ------------------------------------------------------------------
    # Role resolution (WQ-UNI-179)
    # ------------------------------------------------------------------

    def resolve_operator_role(self, role_name: str) -> str:
        """
        Resolve operator_role through WQ-UNI-179 validate_role().

        Raises OperatorRoleUnresolvableError if the role is not valid.

        Returns the normalized role name.
        """
        if not validate_role(role_name):
            raise OperatorRoleUnresolvableError(
                f"operator_role {role_name!r} is not a valid role "
                f"in role_descriptions.md (WQ-UNI-179)"
            )
        return role_name

    # ------------------------------------------------------------------
    # Interpret
    # ------------------------------------------------------------------

    def interpret_decision(self, action: InterpretAction) -> InterpretResult:
        """
        Interpret: operator inspects an enforcement decision in full governance context.

        Returns the full decision record, any active exception, and condition
        evaluation summary for the specified decision_id.

        Typed failure modes:
          - OPERATOR_ROLE_UNRESOLVABLE
          - DECISION_NOT_FOUND
          - SYSTEM_HALTED (if trace_id is in halted state)
        """
        # 1. Halt state check (fail-closed guard)
        if not self._halt_sm.can_proceed(action.trace_id):
            raise SystemHaltedError(
                f"trace_id {action.trace_id!r} is in halted state; "
                f"interpret action blocked until resume is issued"
            )

        # 2. Resolve operator_role (WQ-UNI-179)
        self.resolve_operator_role(action.operator_role)

        # 3. Retrieve the enforcement decision
        decision = get_enforcement_decision(action.decision_id)

        # 4. Annex III high-risk gate (constraint #4)
        self._check_annex_iii_applicable(decision.control_id)

        interpreted_at = datetime.now(timezone.utc).isoformat()

        # 5. Emit art14_interpret event to ImmutableEventLog
        self._event_log.append_event(
            trace_id=action.trace_id,
            turn_number=action.turn_number,
            sequence=action.sequence,
            event_type=art14_interpret,
            payload={
                "interpretation_id": action.action_id,
                "operator_role": action.operator_role,
                "decision_id": action.decision_id,
                "decision_snapshot": {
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
                "art14_binding": "EU_AI_ACT_ART14",
                "trace_id": action.trace_id,
                "turn_number": action.turn_number,
                "sequence": action.sequence,
                "interpreted_at": interpreted_at,
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

        return InterpretResult(
            interpretation_id=action.action_id,
            decision=asdict(decision),
            active_exception=None,  # Caller would fetch via exception registry if needed
            condition_evaluation_summary=None,
            trace_id=action.trace_id,
            turn_number=action.turn_number,
            sequence=action.sequence,
            interpreted_at=interpreted_at,
        )

    # ------------------------------------------------------------------
    # Override
    # ------------------------------------------------------------------

    def override_decision(self, action: OverrideAction) -> OverrideResult:
        """
        Override: operator overrides an admitted enforcement decision with reasoning.

        Constraint: Cannot bypass Tier-1 (WQ-UNI-184). Tier-1 controls are
        never exceptionable and cannot be overridden by any operator action.

        Raises Tier1OverrideRejection if the target decision's tier is T1.

        Typed failure modes:
          - OPERATOR_ROLE_UNRESOLVABLE
          - TIER1_CANNOT_BE_OVERRIDDEN (WQ-UNI-184)
          - MISSING_JUSTIFICATION
          - MISSING_CONSEQUENCE_OWNER
          - SYSTEM_HALTED
        """
        # 1. Halt state check (fail-closed guard)
        if not self._halt_sm.can_proceed(action.trace_id):
            raise SystemHaltedError(
                f"trace_id {action.trace_id!r} is in halted state; "
                f"override action blocked until resume is issued"
            )

        # 2. Resolve operator_role (WQ-UNI-179)
        self.resolve_operator_role(action.operator_role)

        # 3. Retrieve the EnforcementDecision being overridden
        decision = get_enforcement_decision(action.decision_id)

        # 4. WQ-UNI-184 Tier-1 check: if tier is T1, reject structurally
        if decision.tier == ViolationTier.T1:
            raise Tier1OverrideRejection(
                error_code="TIER_1_EXCEPTION_FORBIDDEN",
                message=(
                    f"Tier-1 controls cannot be overridden. "
                    f"control_id={decision.control_id}, tier={decision.tier.value}"
                ),
                decision_id=action.decision_id,
                control_id=decision.control_id,
            )

        # 5. Annex III high-risk gate (constraint #4)
        self._check_annex_iii_applicable(decision.control_id)

        # 6. Validate consequence_owner via WQ-UNI-179
        if not validate_role(action.consequence_owner):
            raise MissingConsequenceOwnerError(
                f"consequence_owner {action.consequence_owner!r} is not a valid role "
                f"in role_descriptions.md (WQ-UNI-179/WQ-UNI-176)"
            )

        # 7. Validate justification is non-empty
        if not action.justification or not action.justification.strip():
            raise MissingJustificationError(
                "OverrideAction requires a non-empty justification"
            )

        override_applied_at = datetime.now(timezone.utc).isoformat()

        # 8. Emit art14_override event to ImmutableEventLog
        self._event_log.append_event(
            trace_id=action.trace_id,
            turn_number=action.turn_number,
            sequence=action.sequence,
            event_type=art14_override,
            payload={
                "override_id": action.action_id,
                "operator_role": action.operator_role,
                "decision_id": action.decision_id,
                "control_id": decision.control_id,
                "tier": decision.tier.value,
                "justification": action.justification,
                "consequence_owner": action.consequence_owner,
                "accountability_basis": action.accountability_basis,
                "override_applied_at": override_applied_at,
                "art14_binding": "EU_AI_ACT_ART14",
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

        return OverrideResult(
            override_id=action.action_id,
            decision_id=action.decision_id,
            enforcement_state_override="overridden",
            justified_by=action.operator_role,
            consequence_owner=action.consequence_owner,
            override_applied_at=override_applied_at,
            art14_binding="EU_AI_ACT_ART14",
        )

    # ------------------------------------------------------------------
    # Halt
    # ------------------------------------------------------------------

    def halt_execution(self, action: HaltAction) -> HaltResult:
        """
        Halt: operator halts all execution in the affected trace_id context.

        Fail-closed: subsequent actions are blocked until an explicit resume
        is issued. Halt cannot be auto-cleared by time or inactivity.

        Typed failure modes:
          - OPERATOR_ROLE_UNRESOLVABLE
          - MISSING_JUSTIFICATION
          - MISSING_CONSEQUENCE_OWNER
          - ALREADY_HALTED
          - SYSTEM_HALTED
        """
        # 1. Halt state check — if already halted, raise ALREADY_HALTED
        if self._halt_sm.is_halted(action.trace_id):
            raise SystemHaltedError(
                f"trace_id {action.trace_id!r} is already in halted state"
            )

        # 2. Resolve operator_role (WQ-UNI-179)
        self.resolve_operator_role(action.operator_role)

        # 3. Validate justification is non-empty
        if not action.justification or not action.justification.strip():
            raise MissingJustificationError(
                "HaltAction requires a non-empty justification"
            )

        # 4. Validate consequence_owner via WQ-UNI-179
        if not validate_role(action.consequence_owner):
            raise MissingConsequenceOwnerError(
                f"consequence_owner {action.consequence_owner!r} is not a valid role "
                f"in role_descriptions.md (WQ-UNI-179/WQ-UNI-176)"
            )

        # 5. Generate resume token (opaque, scoped to trace_id)
        resume_token = f"resume_{uuid.uuid4().hex[:16]}"

        # 6. Enter halted state via HaltStateMachine
        result = self._halt_sm.enter_halted(action, resume_token)

        return result

    # ------------------------------------------------------------------
    # Resume
    # ------------------------------------------------------------------

    def resume_execution(self, action: ResumeAction) -> ResumeResult:
        """
        Resume: operator exits halted state, unblocking subsequent actions.

        Typed failure modes:
          - INVALID_RESUME_TOKEN
          - NOT_HALTED
        """
        # 1. Resolve operator_role (WQ-UNI-179)
        self.resolve_operator_role(action.operator_role)

        # 2. Validate consequence_owner via WQ-UNI-179
        if not validate_role(action.consequence_owner):
            raise MissingConsequenceOwnerError(
                f"consequence_owner {action.consequence_owner!r} is not a valid role "
                f"in role_descriptions.md (WQ-UNI-179/WQ-UNI-176)"
            )

        # 3. Execute resume via HaltStateMachine
        result = self._halt_sm.execute_resume(action)

        return result

    # ------------------------------------------------------------------
    # Handover
    # ------------------------------------------------------------------

    def handover_oversight(self, action: HandoverAction) -> HandoverResult:
        """
        Handover: operator transfers oversight authority to a named role with full state.

        No implicit transfer: Both from_role (operator_role) and to_role must be
        explicitly named. There is no default or fallthrough.

        Typed failure modes:
          - OPERATOR_ROLE_UNRESOLVABLE
          - HANDOVER_VALIDATION_ERROR (to_role not resolvable or snapshot missing)
          - SYSTEM_HALTED
        """
        # 1. Halt state check (fail-closed guard)
        if not self._halt_sm.can_proceed(action.trace_id):
            raise SystemHaltedError(
                f"trace_id {action.trace_id!r} is in halted state; "
                f"handover action blocked until resume is issued"
            )

        # 2. Resolve operator_role (WQ-UNI-179) — from_role
        self.resolve_operator_role(action.operator_role)

        # 3. Validate to_role via WQ-UNI-179 — raises HandoverValidationError if invalid
        if not action.to_role:
            raise HandoverValidationError(
                "to_role is required — implicit handover is not permitted"
            )
        if not validate_role(action.to_role):
            raise HandoverValidationError(
                f"to_role {action.to_role!r} is not a valid role "
                f"in role_descriptions.md"
            )

        # 4. Validate full_state_snapshot is not empty — raises HandoverValidationError if empty
        if not action.full_state_snapshot:
            raise HandoverValidationError(
                "full_state_snapshot is required — implicit state transfer is not permitted"
            )

        # 5. Validate consequence_owner via WQ-UNI-179
        if not validate_role(action.consequence_owner):
            raise MissingConsequenceOwnerError(
                f"consequence_owner {action.consequence_owner!r} is not a valid role "
                f"in role_descriptions.md (WQ-UNI-179/WQ-UNI-176)"
            )

        transferred_at = datetime.now(timezone.utc).isoformat()

        # 6. Emit art14_handover event to ImmutableEventLog
        self._event_log.append_event(
            trace_id=action.trace_id,
            turn_number=action.turn_number,
            sequence=action.sequence,
            event_type=art14_handover,
            payload={
                "handover_id": action.action_id,
                "from_role": action.operator_role,
                "to_role": action.to_role,
                "full_state_snapshot": dict(action.full_state_snapshot),
                "justification": action.justification,
                "consequence_owner": action.consequence_owner,
                "transferred_at": transferred_at,
                "art14_binding": "EU_AI_ACT_ART14",
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

        return HandoverResult(
            handover_id=action.action_id,
            from_role=action.operator_role,
            to_role=action.to_role,
            state_transferred=True,
            transferred_at=transferred_at,
            art14_binding="EU_AI_ACT_ART14",
        )

    # ------------------------------------------------------------------
    # Annex III high-risk gate (constraint #4)
    # ------------------------------------------------------------------

    def _check_annex_iii_applicable(self, control_id: str) -> None:
        """
        Check that the given control_id is classified as Annex III high-risk.

        Raises Art14SurfaceNotApplicableError if the control is not high-risk
        OR if the classifier itself fails (fail-closed semantics).

        Fail-closed rule (Truth Keeper 2026-04-16, WQ-UNI-208):
        On a P0 Art-14 oversight surface, "conservative" means HALT, not permit.
        If the classifier raises, we cannot determine Art-14 applicability and
        therefore MUST NOT allow the action to proceed. We emit a mandatory
        art14_oversight_violation audit event (WQ-UNI-191 ImmutableEventLog
        with Art-14 binding) and re-raise as Art14SurfaceNotApplicableError.

        This is an additive check — it does not modify the enforcement gate
        or exception registry.
        """
        if self._annex_classifier is None:
            return  # No classifier configured — skip gate

        # Re-raise Art14SurfaceNotApplicableError as-is (not a classifier error).
        # Any other exception from the classifier is a fail-closed condition.
        try:
            result = self._annex_classifier.classify(
                system_id=control_id,
                use_case_descriptor=control_id,
            )
        except Art14SurfaceNotApplicableError:
            raise
        except Exception as classifier_error:
            # Fail-closed: emit mandatory audit event, then halt the action.
            violated_at = datetime.now(timezone.utc).isoformat()
            violation_id = f"art14_violation_{uuid.uuid4().hex[:12]}"
            try:
                self._event_log.append_event(
                    trace_id=f"art14_classifier_failure::{control_id}",
                    turn_number=0,
                    sequence=0,
                    event_type=art14_oversight_violation,
                    payload={
                        "violation_id": violation_id,
                        "violation_type": "annex_iii_classifier_failure",
                        "trace_id": f"art14_classifier_failure::{control_id}",
                        "control_id": control_id,
                        "violated_at": violated_at,
                        "art14_binding": "EU_AI_ACT_ART14",
                        "classifier_error_type": type(classifier_error).__name__,
                        "classifier_error_message": str(classifier_error),
                    },
                    region=self._region,
                    jurisdiction=self._jurisdiction,
                    ai_system_id="obexgate",
                )
            except Exception:
                # Even if audit emission fails we still fail-closed.
                pass
            raise Art14SurfaceNotApplicableError(
                f"Art-14 Annex III classifier failed for control_id={control_id!r}: "
                f"{type(classifier_error).__name__}: {classifier_error}. "
                f"Fail-closed: action halted; Art-14 applicability cannot be "
                f"silently assumed on a P0 oversight surface."
            ) from classifier_error

        if result.category not in ANNEX_III_CATEGORIES:
            raise Art14SurfaceNotApplicableError(
                f"Art-14 operator surface is only applicable for Annex III "
                f"high-risk systems. control_id={control_id} is not classified "
                f"as high-risk (category={result.category.value})."
            )

    # ------------------------------------------------------------------
    # Oversight violation emission
    # ------------------------------------------------------------------

    def emit_oversight_violation(
        self,
        trace_id: str,
        control_id: str,
        *,
        operator_role: str = "UNBOUND",
    ) -> None:
        """
        Emit an art14_oversight_violation event when no operator is bound to a
        high-risk AI system (constraint #4 — no 'oversight lite' mode).

        This should be called when an enforcement decision is reached for an
        Annex III high-risk system that has no assigned operator.
        """
        from src.protocols.runtime.operator_surface.art14_event_types import (
            art14_oversight_violation as oversight_violation_event,
        )

        violated_at = datetime.now(timezone.utc).isoformat()
        violation_id = f"art14_violation_{uuid.uuid4().hex[:12]}"

        self._event_log.append_event(
            trace_id=trace_id,
            turn_number=0,
            sequence=0,
            event_type=oversight_violation_event,
            payload={
                "violation_id": violation_id,
                "violation_type": "UNBOUND_OPERATOR",
                "trace_id": trace_id,
                "control_id": control_id,
                "violated_at": violated_at,
                "art14_binding": "EU_AI_ACT_ART14",
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )
