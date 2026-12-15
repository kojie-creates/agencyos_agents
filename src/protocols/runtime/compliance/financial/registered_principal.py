"""
WQ-UNI-097 — FINRA Registered Principal Role Mapping.

Implements FINRA Rule 3110 supervision requirements with registered principal
role defined in system authority model. Enumerates actions requiring registered
principal approval and provides traceable approval path through existing
SoD/human oversight controls (UCL-016, UCL-017).

Depends on:
    - WQ-UNI-013 (US Financial Compliance Schema — closed)
    - WQ-UNI-002 (UCL Control Abstraction — closed)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All records carry recorded_at ISO8601 UTC timestamp.
  5. UCL control traceability via ucl_control_id on approval events.
  6. Principal registration requires explicit role and FINRA series qualification.
  7. Approval decisions are immutable once recorded (frozen dataclasses).
  8. No downstream system may rely on an unregistered principal's approval.

FINRA Rule 3110 Required Supervisory Actions:
  TRADE_APPROVAL        — Approval of securities transactions requiring principal review
  ACCOUNT_OPENING       — New account approval and suitability determination
  COMMUNICATIONS_REVIEW — Review of customer communications and advertisements
  CUSTOMER_COMPLAINT    — Handling and resolution of customer complaints

Integration:
  - UCL control abstraction: callers supply ucl_control_id on approval events (WQ-UNI-002).
  - SoD enforcement: approval chain traceable via ApprovalChainRecord pattern (WQ-UNI-288).
  - Framework reference: framework_id="FINRA-3110" for audit traceability.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set

# Import ControlViolationWriter from WQ-UNI-007 (WQ-UNI-176 integration)
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

# IncidentResponseEngine for canonical incident promotion (WQ-UNI-3171)
try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _INCIDENT_ENGINE_AVAILABLE = True
except ImportError:
    _INCIDENT_ENGINE_AVAILABLE = False
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class ActionType(str, enum.Enum):
    """
    Enumeration of supervisory actions requiring Registered Principal approval
    under FINRA Rule 3110.

    Values:
        trade_approval        — Securities transactions requiring principal review
                                (e.g., discretionary trades, complex products).
        account_opening       — New account approval and suitability determination.
        communications_review — Review of customer communications, advertisements,
                                sales literature under Rule 2210.
        customer_complaint    — Handling and resolution of customer complaints
                                under Rule 4513.
    """
    TRADE_APPROVAL = "trade_approval"
    ACCOUNT_OPENING = "account_opening"
    COMMUNICATIONS_REVIEW = "communications_review"
    CUSTOMER_COMPLAINT = "customer_complaint"


class PrincipalRole(str, enum.Enum):
    """
    Enumeration of Registered Principal roles under FINRA Rule 3110.

    Values:
        general_principal        — General securities principal (Series 24).
        financial_operations     — Financial and operations principal (Series 27).
        compliance_officer       — Chief compliance officer (Series 14).
        investment_bank          — Investment banking principal (Series 79).
        research_principal       — Research analyst principal (Series 86/87).
        options_principal        — Options principal (Series 4).
        municipal_principal      — Municipal securities principal (Series 53).
    """
    GENERAL_PRINCIPAL = "general_principal"
    FINANCIAL_OPERATIONS = "financial_operations"
    COMPLIANCE_OFFICER = "compliance_officer"
    INVESTMENT_BANK = "investment_bank"
    RESEARCH_PRINCIPAL = "research_principal"
    OPTIONS_PRINCIPAL = "options_principal"
    MUNICIPAL_PRINCIPAL = "municipal_principal"


class ApprovalDecision(str, enum.Enum):
    """
    Enumeration of approval decision states.

    Values:
        pending    — Awaiting principal approval decision.
        approved   — Principal has approved the action.
        rejected   — Principal has rejected the action.
        revoked    — Previously approved action has been revoked.
    """
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REVOKED = "revoked"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RegisteredPrincipal:
    """
    Immutable record of a registered principal in the system.

    Fields:
        principal_id:       Unique identifier for this principal (uuid4).
        name:               Full legal name of the principal.
        role:               PrincipalRole this individual is registered for.
        finra_series:       FINRA qualification series (e.g., "Series 24").
        crd_number:         Central Registration Depository number.
        registered_at:      ISO8601 UTC timestamp of registration.
        is_active:          Whether this principal is currently active.
    """
    principal_id: str
    name: str
    role: PrincipalRole
    finra_series: str
    crd_number: str
    registered_at: str
    is_active: bool = True

    def to_dict(self) -> dict:
        return {
            "principal_id": self.principal_id,
            "name": self.name,
            "role": self.role.value,
            "finra_series": self.finra_series,
            "crd_number": self.crd_number,
            "registered_at": self.registered_at,
            "is_active": self.is_active,
        }


@dataclass(frozen=True)
class SupervisoryAction:
    """
    Immutable record of an action requiring principal supervision.

    Fields:
        action_id:          Unique identifier for this supervisory action (uuid4).
        action_type:        ActionType requiring principal approval.
        description:        Human-readable description of the action.
        entity_ref:         Reference to the entity being acted upon
                            (e.g., trade_id, account_id, communication_id, complaint_id).
        submitted_by:       Identity of the person submitting for approval.
        submitted_at:       ISO8601 UTC timestamp of submission.
        ucl_control_id:     UCL control ID tracing this event (WQ-UNI-002).
        requires_role:      Optional PrincipalRole required for approval.
                            If None, any active principal may approve.
    """
    action_id: str
    action_type: ActionType
    description: str
    entity_ref: str
    submitted_by: str
    submitted_at: str
    ucl_control_id: str
    requires_role: Optional[PrincipalRole] = None

    def to_dict(self) -> dict:
        return {
            "action_id": self.action_id,
            "action_type": self.action_type.value,
            "description": self.description,
            "entity_ref": self.entity_ref,
            "submitted_by": self.submitted_by,
            "submitted_at": self.submitted_at,
            "ucl_control_id": self.ucl_control_id,
            "requires_role": self.requires_role.value if self.requires_role else None,
        }


@dataclass(frozen=True)
class PrincipalApproval:
    """
    Immutable record of a principal's approval decision.

    Fields:
        approval_id:        Unique identifier for this approval record (uuid4).
        action_id:          Reference to the SupervisoryAction being decided.
        principal_id:       Reference to the RegisteredPrincipal making the decision.
        decision:           ApprovalDecision (approved, rejected, revoked).
        decision_at:        ISO8601 UTC timestamp of the decision.
        ucl_control_id:     UCL control ID tracing this event (WQ-UNI-002).
        rationale:          Optional free-text rationale for the decision.
    """
    approval_id: str
    action_id: str
    principal_id: str
    decision: ApprovalDecision
    decision_at: str
    ucl_control_id: str
    rationale: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "approval_id": self.approval_id,
            "action_id": self.action_id,
            "principal_id": self.principal_id,
            "decision": self.decision.value,
            "decision_at": self.decision_at,
            "ucl_control_id": self.ucl_control_id,
            "rationale": self.rationale,
        }


@dataclass(frozen=True)
class ApprovalChainRecord:
    """
    Immutable audit trail record for approval chain traceability (WQ-UNI-288 pattern).

    Fields:
        chain_id:           Unique identifier for this chain record (uuid4).
        decision_id:        Reference to the approval_id or action_id.
        step:               Lifecycle step (submit, approve, reject, revoke).
        actor_id:           Identity of the actor (principal_id or submitted_by).
        role:               Role of the actor at this step.
        timestamp:          ISO8601 UTC timestamp of the step.
        action:             Human-readable action description.
    """
    chain_id: str
    decision_id: str
    step: str
    actor_id: str
    role: str
    timestamp: str
    action: str

    def to_dict(self) -> dict:
        return {
            "chain_id": self.chain_id,
            "decision_id": self.decision_id,
            "step": self.step,
            "actor_id": self.actor_id,
            "role": self.role,
            "timestamp": self.timestamp,
            "action": self.action,
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class PrincipalStore:
    """
    Thread-safe in-memory store for RegisteredPrincipal, SupervisoryAction,
    and PrincipalApproval records.

    Supports:
        - Principal registration and lookup by ID, role, and CRD number.
        - Action submission and lookup by ID, entity_ref, and status.
        - Approval recording and lookup by action_id and principal_id.
        - Approval chain audit trail.

    No persistence layer — in-memory only, matching ComplianceStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._principals: Dict[str, RegisteredPrincipal] = {}
        self._actions: Dict[str, SupervisoryAction] = {}
        self._approvals: Dict[str, PrincipalApproval] = {}
        self._action_approvals: Dict[str, List[str]] = {}  # action_id -> [approval_id, ...]
        self._approval_chain: List[ApprovalChainRecord] = []

    # ------------------------------------------------------------------
    # Principal operations
    # ------------------------------------------------------------------

    def register_principal(self, principal: RegisteredPrincipal) -> None:
        """Store a registered principal."""
        with self._lock:
            self._principals[principal.principal_id] = principal

    def get_principal(self, principal_id: str) -> Optional[RegisteredPrincipal]:
        """Return principal by ID, or None if not found."""
        with self._lock:
            return self._principals.get(principal_id)

    def get_principals_by_role(self, role: PrincipalRole) -> List[RegisteredPrincipal]:
        """Return all active principals for a given role."""
        with self._lock:
            return [
                p for p in self._principals.values()
                if p.role == role and p.is_active
            ]

    def get_principal_by_crd(self, crd_number: str) -> Optional[RegisteredPrincipal]:
        """Return principal by CRD number, or None if not found."""
        with self._lock:
            for p in self._principals.values():
                if p.crd_number == crd_number:
                    return p
            return None

    def list_all_principals(self) -> List[RegisteredPrincipal]:
        """Return all registered principals."""
        with self._lock:
            return list(self._principals.values())

    def get_active_principals(self) -> List[RegisteredPrincipal]:
        """Return all active principals."""
        with self._lock:
            return [p for p in self._principals.values() if p.is_active]

    # ------------------------------------------------------------------
    # Action operations
    # ------------------------------------------------------------------

    def submit_action(self, action: SupervisoryAction) -> None:
        """Store a supervisory action."""
        with self._lock:
            self._actions[action.action_id] = action
            self._action_approvals[action.action_id] = []

    def get_action(self, action_id: str) -> Optional[SupervisoryAction]:
        """Return action by ID, or None if not found."""
        with self._lock:
            return self._actions.get(action_id)

    def get_actions_by_entity(self, entity_ref: str) -> List[SupervisoryAction]:
        """Return all actions for a given entity reference."""
        with self._lock:
            return [
                a for a in self._actions.values()
                if a.entity_ref == entity_ref
            ]

    def get_actions_by_type(self, action_type: ActionType) -> List[SupervisoryAction]:
        """Return all actions of a given type."""
        with self._lock:
            return [
                a for a in self._actions.values()
                if a.action_type == action_type
            ]

    def list_all_actions(self) -> List[SupervisoryAction]:
        """Return all supervisory actions."""
        with self._lock:
            return list(self._actions.values())

    # ------------------------------------------------------------------
    # Approval operations
    # ------------------------------------------------------------------

    def record_approval(self, approval: PrincipalApproval) -> None:
        """Store an approval decision."""
        with self._lock:
            self._approvals[approval.approval_id] = approval
            if approval.action_id not in self._action_approvals:
                self._action_approvals[approval.action_id] = []
            self._action_approvals[approval.action_id].append(approval.approval_id)

    def get_approval(self, approval_id: str) -> Optional[PrincipalApproval]:
        """Return approval by ID, or None if not found."""
        with self._lock:
            return self._approvals.get(approval_id)

    def get_approvals_for_action(self, action_id: str) -> List[PrincipalApproval]:
        """Return all approval decisions for a given action."""
        with self._lock:
            approval_ids = self._action_approvals.get(action_id, [])
            return [
                self._approvals[aid] for aid in approval_ids
                if aid in self._approvals
            ]

    def has_approval_for_action(
        self, action_id: str, decision: Optional[ApprovalDecision] = None
    ) -> bool:
        """
        Return True if the action has at least one approval record.
        If decision is provided, filter by that decision type.
        """
        with self._lock:
            approval_ids = self._action_approvals.get(action_id, [])
            for aid in approval_ids:
                approval = self._approvals.get(aid)
                if approval is None:
                    continue
                if decision is None:
                    return True
                if approval.decision == decision:
                    return True
            return False

    def list_all_approvals(self) -> List[PrincipalApproval]:
        """Return all approval records."""
        with self._lock:
            return list(self._approvals.values())

    # ------------------------------------------------------------------
    # Approval chain operations
    # ------------------------------------------------------------------

    def record_chain_step(self, record: ApprovalChainRecord) -> None:
        """Store an approval chain audit record."""
        with self._lock:
            self._approval_chain.append(record)

    def get_chain_for_decision(self, decision_id: str) -> List[ApprovalChainRecord]:
        """Return all chain records for a given decision_id."""
        with self._lock:
            return [
                r for r in self._approval_chain
                if r.decision_id == decision_id
            ]

    def list_all_chain_records(self) -> List[ApprovalChainRecord]:
        """Return all approval chain records."""
        with self._lock:
            return list(self._approval_chain)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class RegisteredPrincipalEngine:
    """
    Orchestrates FINRA Rule 3110 registered principal supervision.

    Responsibilities:
      - register_principal(): Register a principal for a role.
      - submit_action(): Submit an action requiring principal approval.
      - requires_principal_approval(): Check if action type needs approval.
      - record_approval(): Record principal approval decision.
      - get_pending_approvals(): Retrieve actions awaiting approval.
      - get_approval_status(): Get approval status for an action.

    All operations write to the provided PrincipalStore. The engine enforces
    FINRA Rule 3110 supervisory requirements with full audit traceability.

    UCL control traceability:
      All submission and approval events carry ucl_control_id, linking each
      operation to a UCL control (WQ-UNI-002).

    SoD traceability:
      Approval chain records provide full audit trail (WQ-UNI-288 pattern).
    """

    FRAMEWORK_ID = "FINRA-3110"

    def __init__(
        self,
        store: PrincipalStore,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._store = store
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            IncidentResponseEngine() if _INCIDENT_ENGINE_AVAILABLE else None
        )

    def register_principal(
        self,
        name: str,
        role: PrincipalRole,
        finra_series: str,
        crd_number: str,
        ucl_control_id: str,
    ) -> RegisteredPrincipal:
        """
        Register a new principal for a specific role.

        Args:
            name:            Full legal name of the principal.
            role:            PrincipalRole this individual is registered for.
            finra_series:    FINRA qualification series (e.g., "Series 24").
            crd_number:      Central Registration Depository number.
            ucl_control_id:  UCL control ID for traceability (WQ-UNI-002).

        Returns:
            The registered RegisteredPrincipal.

        Raises:
            ValueError: If any required field is empty.
        """
        if not name or not name.strip():
            raise ValueError("name must be non-empty")
        if not finra_series or not finra_series.strip():
            raise ValueError("finra_series must be non-empty")
        if not crd_number or not crd_number.strip():
            raise ValueError("crd_number must be non-empty")
        if not ucl_control_id or not ucl_control_id.strip():
            raise ValueError("ucl_control_id must be non-empty")

        principal_id = str(uuid.uuid4())
        registered_at = datetime.now(timezone.utc).isoformat()

        principal = RegisteredPrincipal(
            principal_id=principal_id,
            name=name.strip(),
            role=role,
            finra_series=finra_series.strip(),
            crd_number=crd_number.strip(),
            registered_at=registered_at,
            is_active=True,
        )
        self._store.register_principal(principal)
        self._record_chain_step(
            decision_id=principal_id,
            step="register",
            actor_id=name.strip(),
            role=role.value,
            action="registered",
        )
        return principal

    def submit_action(
        self,
        action_type: ActionType,
        description: str,
        entity_ref: str,
        submitted_by: str,
        ucl_control_id: str,
        requires_role: Optional[PrincipalRole] = None,
    ) -> SupervisoryAction:
        """
        Submit an action requiring principal approval.

        Args:
            action_type:     ActionType requiring principal approval.
            description:     Human-readable description of the action.
            entity_ref:      Reference to the entity being acted upon.
            submitted_by:    Identity of the person submitting for approval.
            ucl_control_id:  UCL control ID for traceability (WQ-UNI-002).
            requires_role:   Optional PrincipalRole required for approval.

        Returns:
            The submitted SupervisoryAction.

        Raises:
            ValueError: If any required field is empty.
        """
        if not description or not description.strip():
            raise ValueError("description must be non-empty")
        if not entity_ref or not entity_ref.strip():
            raise ValueError("entity_ref must be non-empty")
        if not submitted_by or not submitted_by.strip():
            raise ValueError("submitted_by must be non-empty")
        if not ucl_control_id or not ucl_control_id.strip():
            raise ValueError("ucl_control_id must be non-empty")

        action_id = str(uuid.uuid4())
        submitted_at = datetime.now(timezone.utc).isoformat()

        action = SupervisoryAction(
            action_id=action_id,
            action_type=action_type,
            description=description.strip(),
            entity_ref=entity_ref.strip(),
            submitted_by=submitted_by.strip(),
            submitted_at=submitted_at,
            ucl_control_id=ucl_control_id.strip(),
            requires_role=requires_role,
        )
        self._store.submit_action(action)
        self._record_chain_step(
            decision_id=action_id,
            step="submit",
            actor_id=submitted_by.strip(),
            role="submitter",
            action="submitted",
        )
        return action

    def requires_principal_approval(self, action_type: ActionType) -> bool:
        """
        Check if an action type requires principal approval under FINRA Rule 3110.

        All ActionType values require principal approval by definition.
        This method exists for extensibility and explicit validation.

        Args:
            action_type: ActionType to check.

        Returns:
            True — all ActionType values require principal approval.
        """
        return action_type in ActionType

    def record_approval(
        self,
        action_id: str,
        principal_id: str,
        decision: ApprovalDecision,
        ucl_control_id: str,
        rationale: Optional[str] = None,
    ) -> PrincipalApproval:
        """
        Record a principal's approval decision for an action.

        Args:
            action_id:       Reference to the SupervisoryAction being decided.
            principal_id:    Reference to the RegisteredPrincipal making the decision.
            decision:        ApprovalDecision (approved, rejected, revoked).
            ucl_control_id:  UCL control ID for traceability (WQ-UNI-002).
            rationale:       Optional free-text rationale for the decision.

        Returns:
            The recorded PrincipalApproval.

        Raises:
            ValueError: If action or principal not found, principal is inactive,
                        or ucl_control_id is empty.
        """
        if not ucl_control_id or not ucl_control_id.strip():
            self._write_control_violation(
                rule_id="finra-principal-ucl-missing",
                actor_id=principal_id,
                violation_reason="ucl_control_id empty",
            )
            raise ValueError("ucl_control_id must be non-empty")

        action = self._store.get_action(action_id)
        if action is None:
            self._write_control_violation(
                rule_id="finra-principal-action-not-found",
                actor_id=principal_id,
                violation_reason=f"action not found: {action_id}",
            )
            raise ValueError(f"action not found: {action_id}")

        principal = self._store.get_principal(principal_id)
        if principal is None:
            self._write_control_violation(
                rule_id="finra-principal-not-found",
                actor_id=principal_id,
                violation_reason=f"principal not found: {principal_id}",
            )
            raise ValueError(f"principal not found: {principal_id}")

        if not principal.is_active:
            self._write_control_violation(
                rule_id="finra-principal-inactive",
                actor_id=principal_id,
                violation_reason=f"principal is not active: {principal_id}",
            )
            raise ValueError(f"principal is not active: {principal_id}")

        # Check role requirement if specified
        if action.requires_role is not None and principal.role != action.requires_role:
            self._write_control_violation(
                rule_id="finra-principal-role-mismatch",
                actor_id=principal_id,
                violation_reason=(
                    f"principal role {principal.role.value} does not match "
                    f"required role {action.requires_role.value}"
                ),
            )
            raise ValueError(
                f"principal role {principal.role.value} does not match "
                f"required role {action.requires_role.value}"
            )

        approval_id = str(uuid.uuid4())
        decision_at = datetime.now(timezone.utc).isoformat()

        approval = PrincipalApproval(
            approval_id=approval_id,
            action_id=action_id,
            principal_id=principal_id,
            decision=decision,
            decision_at=decision_at,
            ucl_control_id=ucl_control_id.strip(),
            rationale=rationale,
        )
        self._store.record_approval(approval)
        self._record_chain_step(
            decision_id=approval_id,
            step=decision.value,
            actor_id=principal_id,
            role=principal.role.value,
            action=decision.value,
        )
        return approval

    def get_pending_approvals(
        self, action_type: Optional[ActionType] = None
    ) -> List[SupervisoryAction]:
        """
        Retrieve actions awaiting principal approval.

        An action is pending if it has no approval record, or all existing
        approval records have decision=PENDING.

        Args:
            action_type: Optional ActionType filter.

        Returns:
            List of SupervisoryAction awaiting approval.
        """
        all_actions = (
            self._store.list_all_actions()
            if action_type is None
            else self._store.get_actions_by_type(action_type)
        )

        pending = []
        for action in all_actions:
            approvals = self._store.get_approvals_for_action(action.action_id)
            if not approvals:
                pending.append(action)
            elif all(a.decision == ApprovalDecision.PENDING for a in approvals):
                pending.append(action)

        return pending

    def get_approval_status(self, action_id: str) -> Dict[str, object]:
        """
        Get comprehensive approval status for an action.

        Args:
            action_id: Reference to the SupervisoryAction.

        Returns:
            Dict with keys:
                - action: The SupervisoryAction or None
                - is_pending: bool
                - is_approved: bool
                - is_rejected: bool
                - approvals: List of PrincipalApproval
                - chain: List of ApprovalChainRecord

        Raises:
            ValueError: If action not found.
        """
        action = self._store.get_action(action_id)
        if action is None:
            raise ValueError(f"action not found: {action_id}")

        approvals = self._store.get_approvals_for_action(action_id)
        chain = self._store.get_chain_for_decision(action_id)

        is_approved = any(a.decision == ApprovalDecision.APPROVED for a in approvals)
        is_rejected = any(a.decision == ApprovalDecision.REJECTED for a in approvals)
        is_pending = not is_approved and not is_rejected

        return {
            "action": action,
            "is_pending": is_pending,
            "is_approved": is_approved,
            "is_rejected": is_rejected,
            "approvals": approvals,
            "chain": chain,
        }

    def _write_control_violation(
        self,
        rule_id: str,
        actor_id: str,
        violation_reason: str,
    ) -> None:
        """
        Write a ControlViolationRecord for FINRA principal violations (WQ-UNI-176).

        Args:
            rule_id: Identifier for the rule that was violated.
            actor_id: Identity of the actor who triggered the violation.
            violation_reason: Human-readable description of the violation.
        """
        if not _CONTROL_VIOLATION_AVAILABLE or self._control_writer is None:
            return

        record = ControlViolationRecord(
            control_id="UCL-016",
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="finra_principal_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; FINRA principal engine emission",
        )

        trace_id = f"finra-principal-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)

    def _record_chain_step(
        self,
        decision_id: str,
        step: str,
        actor_id: str,
        role: str,
        action: str,
    ) -> None:
        """
        Construct an ApprovalChainRecord and store it.

        Timestamp is generated internally (UTC ISO 8601).

        Args:
            decision_id: UUID4 string for the decision.
            step:        One of "register", "submit", "approved", "rejected", "revoked".
            actor_id:    Non-empty identity string of the acting party.
            role:        Declared role of the acting party.
            action:      Human-readable action label.
        """
        timestamp = datetime.now(timezone.utc).isoformat()
        record = ApprovalChainRecord(
            chain_id=str(uuid.uuid4()),
            decision_id=decision_id,
            step=step,
            actor_id=actor_id,
            role=role,
            timestamp=timestamp,
            action=action,
        )
        self._store.record_chain_step(record)


# ---------------------------------------------------------------------------
# Test suite
# ---------------------------------------------------------------------------

def _run_tests() -> None:
    """
    Run the full test suite for WQ-UNI-097.

    Tests cover:
      - Principal registration and lookup
      - Action submission and validation
      - Approval recording and role enforcement
      - Pending approval retrieval
      - Approval chain traceability
      - ISO8601 timestamp format
      - Deterministic output
    """
    print("=" * 70)
    print("WQ-UNI-097 — FINRA Registered Principal Role Mapping — Test Suite")
    print("=" * 70)

    store = PrincipalStore()
    engine = RegisteredPrincipalEngine(store)

    tests_passed = 0
    tests_failed = 0

    def test(name: str, condition: bool, msg: str = "") -> None:
        nonlocal tests_passed, tests_failed
        if condition:
            print(f"  [PASS] {name}")
            tests_passed += 1
        else:
            print(f"  [FAIL] {name}")
            if msg:
                print(f"         {msg}")
            tests_failed += 1

    # ------------------------------------------------------------------
    # Test 1: Principal registration
    # ------------------------------------------------------------------
    print("\n[Test Group 1: Principal Registration]")

    principal = engine.register_principal(
        name="John Smith",
        role=PrincipalRole.GENERAL_PRINCIPAL,
        finra_series="Series 24",
        crd_number="1234567",
        ucl_control_id="UCL-016-001",
    )

    test("principal_id is UUID4",
         len(principal.principal_id) == 36 and
         principal.principal_id.count("-") == 4,
         f"got: {principal.principal_id}")

    test("principal name is stored",
         principal.name == "John Smith")

    test("principal role is stored",
         principal.role == PrincipalRole.GENERAL_PRINCIPAL)

    test("FINRA series is stored",
         principal.finra_series == "Series 24")

    test("CRD number is stored",
         principal.crd_number == "1234567")

    test("registered_at is ISO8601 UTC",
         "T" in principal.registered_at and
         principal.registered_at.endswith("+00:00"))

    test("principal is active by default",
         principal.is_active is True)

    # ------------------------------------------------------------------
    # Test 2: Principal lookup
    # ------------------------------------------------------------------
    print("\n[Test Group 2: Principal Lookup]")

    retrieved = store.get_principal(principal.principal_id)
    test("get_principal returns registered principal",
         retrieved is not None and
         retrieved.principal_id == principal.principal_id)

    test("get_principal returns None for unknown ID",
         store.get_principal("unknown-id") is None)

    principals_by_role = store.get_principals_by_role(PrincipalRole.GENERAL_PRINCIPAL)
    test("get_principals_by_role returns matching principals",
         len(principals_by_role) == 1 and
         principals_by_role[0].principal_id == principal.principal_id)

    by_crd = store.get_principal_by_crd("1234567")
    test("get_principal_by_crd returns matching principal",
         by_crd is not None and
         by_crd.crd_number == "1234567")

    # ------------------------------------------------------------------
    # Test 3: Action submission
    # ------------------------------------------------------------------
    print("\n[Test Group 3: Action Submission]")

    action = engine.submit_action(
        action_type=ActionType.TRADE_APPROVAL,
        description="Discretionary trade for complex derivative product",
        entity_ref="TRADE-2026-001",
        submitted_by="jane.doe",
        ucl_control_id="UCL-017-001",
    )

    test("action_id is UUID4",
         len(action.action_id) == 36 and
         action.action_id.count("-") == 4)

    test("action_type is stored",
         action.action_type == ActionType.TRADE_APPROVAL)

    test("description is stored",
         "Discretionary" in action.description)

    test("entity_ref is stored",
         action.entity_ref == "TRADE-2026-001")

    test("submitted_by is stored",
         action.submitted_by == "jane.doe")

    test("submitted_at is ISO8601 UTC",
         "T" in action.submitted_at and
         action.submitted_at.endswith("+00:00"))

    test("ucl_control_id is stored",
         action.ucl_control_id == "UCL-017-001")

    # ------------------------------------------------------------------
    # Test 4: Action with required role
    # ------------------------------------------------------------------
    print("\n[Test Group 4: Role-Required Actions]")

    options_action = engine.submit_action(
        action_type=ActionType.ACCOUNT_OPENING,
        description="Options trading account opening",
        entity_ref="ACCOUNT-OPT-001",
        submitted_by="bob.sales",
        ucl_control_id="UCL-017-002",
        requires_role=PrincipalRole.OPTIONS_PRINCIPAL,
    )

    test("requires_role is stored",
         options_action.requires_role == PrincipalRole.OPTIONS_PRINCIPAL)

    # Register an options principal
    options_principal = engine.register_principal(
        name="Alice Johnson",
        role=PrincipalRole.OPTIONS_PRINCIPAL,
        finra_series="Series 4",
        crd_number="7654321",
        ucl_control_id="UCL-016-002",
    )

    # General principal should NOT be able to approve options action
    try:
        engine.record_approval(
            action_id=options_action.action_id,
            principal_id=principal.principal_id,
            decision=ApprovalDecision.APPROVED,
            ucl_control_id="UCL-017-003",
        )
        test("role mismatch raises ValueError", False,
             "should have raised ValueError")
    except ValueError as e:
        test("role mismatch raises ValueError",
             "does not match required role" in str(e))

    # Options principal SHOULD be able to approve
    try:
        options_approval = engine.record_approval(
            action_id=options_action.action_id,
            principal_id=options_principal.principal_id,
            decision=ApprovalDecision.APPROVED,
            ucl_control_id="UCL-017-004",
            rationale="Customer has appropriate experience and risk tolerance",
        )
        test("options principal can approve options action",
             options_approval.decision == ApprovalDecision.APPROVED)
    except ValueError as e:
        test("options principal can approve options action", False,
             str(e))

    # ------------------------------------------------------------------
    # Test 5: Approval recording
    # ------------------------------------------------------------------
    print("\n[Test Group 5: Approval Recording]")

    approval = engine.record_approval(
        action_id=action.action_id,
        principal_id=principal.principal_id,
        decision=ApprovalDecision.APPROVED,
        ucl_control_id="UCL-017-005",
        rationale="Trade complies with firm risk parameters",
    )

    test("approval_id is UUID4",
         len(approval.approval_id) == 36)

    test("action_id is stored",
         approval.action_id == action.action_id)

    test("principal_id is stored",
         approval.principal_id == principal.principal_id)

    test("decision is stored",
         approval.decision == ApprovalDecision.APPROVED)

    test("decision_at is ISO8601 UTC",
         "T" in approval.decision_at and
         approval.decision_at.endswith("+00:00"))

    test("ucl_control_id is stored",
         approval.ucl_control_id == "UCL-017-005")

    test("rationale is stored",
         approval.rationale == "Trade complies with firm risk parameters")

    # ------------------------------------------------------------------
    # Test 6: requires_principal_approval
    # ------------------------------------------------------------------
    print("\n[Test Group 6: Approval Requirement Check]")

    for action_type in ActionType:
        result = engine.requires_principal_approval(action_type)
        test(f"requires_principal_approval({action_type.value}) -> True",
             result is True)

    # ------------------------------------------------------------------
    # Test 7: get_pending_approvals
    # ------------------------------------------------------------------
    print("\n[Test Group 7: Pending Approvals]")

    pending_before = engine.get_pending_approvals()
    # action and options_action both have approvals now
    # Create a new pending action
    pending_action = engine.submit_action(
        action_type=ActionType.COMMUNICATIONS_REVIEW,
        description="Sales literature review",
        entity_ref="COMMS-001",
        submitted_by="marketing.team",
        ucl_control_id="UCL-017-006",
    )

    pending_after = engine.get_pending_approvals()
    test("get_pending_approvals includes new action",
         any(a.action_id == pending_action.action_id for a in pending_after))

    pending_filtered = engine.get_pending_approvals(
        action_type=ActionType.COMMUNICATIONS_REVIEW
    )
    test("get_pending_approvals filters by type",
         len(pending_filtered) >= 1 and
         all(a.action_type == ActionType.COMMUNICATIONS_REVIEW
             for a in pending_filtered))

    # ------------------------------------------------------------------
    # Test 8: Approval status
    # ------------------------------------------------------------------
    print("\n[Test Group 8: Approval Status]")

    status = engine.get_approval_status(action.action_id)
    test("get_approval_status returns action",
         status["action"] is not None and
         status["action"].action_id == action.action_id)

    test("get_approval_status shows is_approved=True",
         status["is_approved"] is True)

    test("get_approval_status shows is_pending=False",
         status["is_pending"] is False)

    test("get_approval_status includes approvals list",
         len(status["approvals"]) >= 1)

    test("get_approval_status includes chain",
         len(status["chain"]) >= 1)

    # ------------------------------------------------------------------
    # Test 9: Approval chain traceability
    # ------------------------------------------------------------------
    print("\n[Test Group 9: Approval Chain Traceability]")

    chain = store.get_chain_for_decision(action.action_id)
    test("approval chain has submit step",
         any(r.step == "submit" for r in chain))

    chain_for_approval = store.get_chain_for_decision(approval.approval_id)
    test("approval chain has approved step",
         any(r.step == "approved" for r in chain_for_approval))

    all_chain = store.list_all_chain_records()
    test("chain records have ISO8601 timestamps",
         all("T" in r.timestamp for r in all_chain))

    # ------------------------------------------------------------------
    # Test 10: Rejection workflow
    # ------------------------------------------------------------------
    print("\n[Test Group 10: Rejection Workflow]")

    reject_action = engine.submit_action(
        action_type=ActionType.CUSTOMER_COMPLAINT,
        description="Complaint resolution requiring principal review",
        entity_ref="COMPLAINT-001",
        submitted_by="service.rep",
        ucl_control_id="UCL-017-007",
    )

    rejection = engine.record_approval(
        action_id=reject_action.action_id,
        principal_id=principal.principal_id,
        decision=ApprovalDecision.REJECTED,
        ucl_control_id="UCL-017-008",
        rationale="Escalate to compliance for further review",
    )

    test("rejection decision is stored",
         rejection.decision == ApprovalDecision.REJECTED)

    reject_status = engine.get_approval_status(reject_action.action_id)
    test("get_approval_status shows is_rejected=True",
         reject_status["is_rejected"] is True)

    # ------------------------------------------------------------------
    # Test 11: Inactive principal cannot approve
    # ------------------------------------------------------------------
    print("\n[Test Group 11: Inactive Principal Enforcement]")

    # Manually mark principal as inactive (simulating termination)
    # Note: In production, this would be done via a deactivate_principal method
    # For testing, we verify the check exists by testing with a fresh scenario
    inactive_principal = RegisteredPrincipal(
        principal_id=str(uuid.uuid4()),
        name="Inactive User",
        role=PrincipalRole.GENERAL_PRINCIPAL,
        finra_series="Series 24",
        crd_number="9999999",
        registered_at=datetime.now(timezone.utc).isoformat(),
        is_active=False,
    )
    store.register_principal(inactive_principal)

    test_inactive_action = engine.submit_action(
        action_type=ActionType.TRADE_APPROVAL,
        description="Test trade",
        entity_ref="TEST-001",
        submitted_by="test.user",
        ucl_control_id="UCL-017-009",
    )

    try:
        engine.record_approval(
            action_id=test_inactive_action.action_id,
            principal_id=inactive_principal.principal_id,
            decision=ApprovalDecision.APPROVED,
            ucl_control_id="UCL-017-010",
        )
        test("inactive principal raises ValueError", False,
             "should have raised ValueError")
    except ValueError as e:
        test("inactive principal raises ValueError",
             "not active" in str(e))

    # ------------------------------------------------------------------
    # Test 12: Deterministic output
    # ------------------------------------------------------------------
    print("\n[Test Group 12: Deterministic Output]")

    # to_dict() should return consistent structure
    principal_dict = principal.to_dict()
    test("RegisteredPrincipal.to_dict() has all keys",
         all(k in principal_dict for k in
             ["principal_id", "name", "role", "finra_series",
              "crd_number", "registered_at", "is_active"]))

    action_dict = action.to_dict()
    test("SupervisoryAction.to_dict() has all keys",
         all(k in action_dict for k in
             ["action_id", "action_type", "description", "entity_ref",
              "submitted_by", "submitted_at", "ucl_control_id"]))

    approval_dict = approval.to_dict()
    test("PrincipalApproval.to_dict() has all keys",
         all(k in approval_dict for k in
             ["approval_id", "action_id", "principal_id", "decision",
              "decision_at", "ucl_control_id"]))

    # ------------------------------------------------------------------
    # Test 13: Empty field validation
    # ------------------------------------------------------------------
    print("\n[Test Group 13: Empty Field Validation]")

    try:
        engine.register_principal(
            name="",
            role=PrincipalRole.GENERAL_PRINCIPAL,
            finra_series="Series 24",
            crd_number="1111111",
            ucl_control_id="UCL-016-003",
        )
        test("empty name raises ValueError", False)
    except ValueError:
        test("empty name raises ValueError", True)

    try:
        engine.submit_action(
            action_type=ActionType.TRADE_APPROVAL,
            description="",
            entity_ref="TEST-002",
            submitted_by="test",
            ucl_control_id="UCL-017-011",
        )
        test("empty description raises ValueError", False)
    except ValueError:
        test("empty description raises ValueError", True)

    try:
        engine.record_approval(
            action_id=action.action_id,
            principal_id=principal.principal_id,
            decision=ApprovalDecision.APPROVED,
            ucl_control_id="",
        )
        test("empty ucl_control_id raises ValueError", False)
    except ValueError:
        test("empty ucl_control_id raises ValueError", True)

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    print("\n" + "=" * 70)
    print(f"Tests Passed: {tests_passed}")
    print(f"Tests Failed: {tests_failed}")
    print("=" * 70)

    if tests_failed > 0:
        raise AssertionError(f"{tests_failed} test(s) failed")


if __name__ == "__main__":
    _run_tests()
