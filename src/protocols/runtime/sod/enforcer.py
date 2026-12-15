"""
SoDEnforcer — Segregation of Duties enforcement point (WQ-271).

Responsibilities:
  - Accept an actor identity, an action, and the set of roles the actor
    currently holds.
  - Evaluate all injected SoDConstraints against that context.
  - On any match, produce a SoDViolationRecord and raise SoDViolationError.
  - If no constraint is violated, return None (clean path).

Design decisions:
- All constraints are constructor-injected. No constraint list is hardcoded
  here; the canonical default set is assembled by the caller (typically the
  bootstrap layer or a governance service).
- The enforcer is stateless with respect to individual checks. It holds only
  the immutable constraint list, so the same instance may be shared across
  requests.
- `actor_roles` is typed as a collection of SoDRole values. The caller is
  responsible for resolving the actor's roles from the authority layer before
  calling check(). The enforcer does not perform role lookup.
- `attempted_at` is generated inside check() so callers cannot supply a
  falsified timestamp.
- SoDViolationError carries the SoDViolationRecord so upstream handlers can
  log or surface the structured record without re-parsing a string message.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Collection, Optional, Sequence

from src.protocols.runtime.sod.schema import SoDConstraint, SoDRole, SoDViolationRecord

# Import control violation writer from WQ-UNI-169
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


class SoDViolationError(Exception):
    """
    Raised when an actor's action is blocked by a SoD constraint.

    Carries the structured SoDViolationRecord for upstream handling.
    """

    def __init__(self, violation: SoDViolationRecord) -> None:
        self.violation = violation
        super().__init__(
            f"SoD violation: actor '{violation.actor_id}' attempted '{violation.action}' "
            f"but holds conflicting role '{violation.conflicting_role.value}'"
        )


class SoDEnforcer:
    """
    Evaluates SoD constraints against an actor's current roles.

    Constructor args:
      constraints — ordered sequence of SoDConstraint rules to evaluate.
                    The first matching constraint triggers the violation.
                    Pass an empty sequence for a no-op enforcer (useful in
                    testing or environments where SoD is not yet active).
      control_writer — optional ControlViolationWriter for emitting
                    ControlViolationRecord alongside SoDViolationRecord.

    Usage:
      enforcer = SoDEnforcer(constraints=[
          SoDConstraint("approve_rule", SoDRole.RULE_AUTHOR),
          SoDConstraint("approve_override", SoDRole.OVERRIDE_REQUESTER),
          SoDConstraint("approve_policy", SoDRole.POLICY_EDITOR),
      ])

      # In governance service:
      violation = enforcer.check(actor_id, "approve_rule", actor_roles)
      # violation is None if clean; SoDViolationError is raised on conflict.
    """

    def __init__(
        self,
        constraints: Sequence[SoDConstraint],
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        # Freeze the constraint list at construction time.
        self._constraints: tuple[SoDConstraint, ...] = tuple(constraints)
        self._control_writer = control_writer

    def _emit_control_violation(
        self,
        sod_violation: SoDViolationRecord,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for SoD conflict (dual-record emission)."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-016",
            rule_id="sod-conflict",
            actor_id=sod_violation.actor_id,
            violation_type="sod_conflict_violation",
            detected_at=detected_at,
            blocked=sod_violation.blocked,  # Mirror the SoD blocked flag
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; SoD enforcer dual-record emission",
        )
        trace_id = f"sod-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )

    def check(
        self,
        actor_id: str,
        action: str,
        actor_roles: Collection[SoDRole],
    ) -> Optional[SoDViolationRecord]:
        """
        Evaluate all constraints for this (actor, action, roles) triple.

        Returns None if no constraint is violated.
        Raises SoDViolationError carrying the SoDViolationRecord on the
        first matched constraint.

        Args:
          actor_id    — unique identifier of the actor performing the action
          action      — the action being attempted (must match constraint.action)
          actor_roles — the roles the actor holds; resolved by the caller from
                        the authority layer before this call

        Raises:
          SoDViolationError — if any constraint matches
        """
        for constraint in self._constraints:
            if constraint.action == action and constraint.prohibited_if_role in actor_roles:
                attempted_at = datetime.now(timezone.utc).isoformat()
                violation = SoDViolationRecord(
                    actor_id=actor_id,
                    action=action,
                    conflicting_role=constraint.prohibited_if_role,
                    attempted_at=attempted_at,
                    blocked=True,
                )
                # Emit ControlViolationRecord alongside SoDViolationRecord (dual-record)
                if self._control_writer:
                    self._emit_control_violation(violation, attempted_at)
                raise SoDViolationError(violation)
        return None
