"""
ActorIdGate — WQ-UNI-239 (GAP-207-2 CI gate foundation).

A CI gate that enforces actor_id presence on governed governance events.
This is the first gate in the ci_gates/ directory (WQ-UNI-185 CI gate foundation).

Scope: All events with event_type in GovernedEventContract.GOVERNANCE_EVENT_CATEGORIES.
  - governance_decision
  - enforcement_decision
  - governance_incident
  - ucl_control_violation
  - sod_violation
  - appeal_filed
  - human_override
  - override_applied

Failure modes:
  1. MISSING_ACTOR_ID      — actor_id absent from payload
  2. INVALID_ACTOR_ID_FORMAT — actor_id present but not a non-empty string

Waiver path: GovernanceEventContractError can be caught at call site ONLY if:
  - calling code passes allow_waiver=True
  - event is explicitly allowlisted in the waiver registry
  - waiver is time-limited (expires_at field)

Retroactivity: existing events without actor_id are NOT invalidated.
Gate applies only to NEW events after activation date 2026-04-20T00:00:00Z.

Architect design: team/handoffs/WQ-UNI-239_architect_design.md

Relationship to WQ-UNI-185:
  This ticket (WQ-UNI-239) establishes the ci_gates/ directory structure
  and ActorIdGate as the FOUNDATION. WQ-UNI-185 will add additional gates
  under ci_gates/ in future tickets. This ticket does not complete WQ-UNI-185 —
  it creates the infrastructure WQ-UNI-185 will use.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.invariant.governance_event_contract import (
    GovernedEventContract,
    GovernanceEventContractError,
    get_waiver_registry,
    ACTIVATION_DATE,
)


class ActorIdGate:
    """
    CI gate that enforces actor_id on governed governance events.

    This gate is a thin wrapper around GovernedEventContract that provides
    a clear CI-gate identity and the specific failure modes for actor_id.

    Usage::

        gate = ActorIdGate()
        gate.check(event_type="governance_decision", payload={"actor_id": "user_123"})
        # Passes — actor_id is present and non-empty

        gate.check(event_type="governance_decision", payload={})
        # Raises GovernanceEventContractError(MISSING_ACTOR_ID)

        gate.check(
            event_type="governance_decision",
            payload={"actor_id": "  "},  # whitespace only
        )
        # Raises GovernanceEventContractError(INVALID_ACTOR_ID_FORMAT)

    Integration point: Wire into AuditedWriter._emit() to validate before emission.
    """

    def __init__(
        self,
        *,
        contract: Optional[GovernedEventContract] = None,
        activation_date: Optional[datetime] = None,
        waiver_registry: Optional["WaiverRegistry"] = None,
    ) -> None:
        if contract is not None:
            self._contract = contract
        else:
            from src.protocols.runtime.compliance.invariant.governance_event_contract import (
                WaiverRegistry,
            )

            self._contract = GovernedEventContract(
                waiver_registry=waiver_registry or get_waiver_registry(),
                activation_date=activation_date or ACTIVATION_DATE,
            )

    def check(
        self,
        event_type: str,
        payload: dict,
        *,
        allow_waiver: bool = False,
        now: Optional[datetime] = None,
    ) -> None:
        """
        Validate that a governed governance event has a valid actor_id.

        Args:
            event_type:   The event type string.
            payload:      The event payload dict — must contain "actor_id".
            allow_waiver: If True, an active waiver suppresses the error.
            now:         Optional datetime; defaults to UTC now.

        Raises:
            GovernanceEventContractError: If actor_id is missing or invalid
                                          and no active waiver applies.
        """
        self._contract.validate(
            event_type=event_type,
            payload=payload,
            allow_waiver=allow_waiver,
            now=now,
        )

    def is_governed(self, event_type: str) -> bool:
        """
        Return True if event_type is governed by this gate.

        Args:
            event_type: The event type string to check.

        Returns:
            True if the event type is governed by ActorIdGate.
        """
        return self._contract._is_governed_event(event_type)