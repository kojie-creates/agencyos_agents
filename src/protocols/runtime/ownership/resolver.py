"""
Ownership Resolver — WQ-UNI-3058.

Runtime-verified ownership resolution before EVF releases the gate.
Resolves (system_id, action_type, context) to a verified
(consequence_owner, accountable_role, ownership_basis, resolved_at).

If resolution fails, fires ownership_unresolvable event and escalates
via role_to_human_escalation transport.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.ownership.registry import OwnershipRecord, OwnershipRegistry
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


@dataclass(frozen=True)
class OwnershipResolution:
    """Result of a successful ownership resolution."""

    system_id: str
    action_type: str
    context_key: str
    consequence_owner: str
    accountable_role: str
    ownership_basis: str
    resolved_at: str
    trace_id: str


class OwnershipResolutionError(Exception):
    """Raised when ownership resolution fails and escalation is required."""


class OwnershipResolver:
    """Resolves ownership at runtime before EVF gate release.

    Usage:
        resolver = OwnershipResolver(registry, event_log)
        try:
            result = resolver.resolve(system_id, action_type, context_key)
        except OwnershipResolutionError:
            # Action held; escalation fired
            pass
    """

    def __init__(
        self,
        registry: OwnershipRegistry,
        event_log: ImmutableEventLog,
        *,
        ai_system_id: str = "obexgate",
        region: str = "EU",
        jurisdiction: str = "EU",
    ) -> None:
        self._registry = registry
        self._log = event_log
        self._ai_system_id = ai_system_id
        self._region = region
        self._jurisdiction = jurisdiction

    def resolve(
        self,
        system_id: str,
        action_type: str,
        context_key: str,
        *,
        trace_id: str | None = None,
    ) -> OwnershipResolution:
        """Resolve ownership. Raises OwnershipResolutionError if no binding.

        On failure:
        1. Fires ownership_unresolvable event to Witness log
        2. Raises OwnershipResolutionError (caller should hold action)
        """
        effective_trace_id = trace_id or str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        record = self._registry.resolve(system_id, action_type, context_key)
        if record is None:
            self._log.append_event(
                trace_id=effective_trace_id,
                turn_number=0,
                sequence=0,
                event_type=EventType.ownership_unresolvable.value,
                payload={
                    "system_id": system_id,
                    "action_type": action_type,
                    "context_key": context_key,
                    "reason": "no_ownership_binding",
                },
                region=self._region,
                jurisdiction=self._jurisdiction,
                ai_system_id=self._ai_system_id,
            )
            raise OwnershipResolutionError(
                f"No ownership binding for {system_id}/{action_type}/{context_key}"
            )

        # Fire ownership_resolved event
        self._log.append_event(
            trace_id=effective_trace_id,
            turn_number=0,
            sequence=0,
            event_type=EventType.ownership_resolved.value,
            payload={
                "system_id": system_id,
                "action_type": action_type,
                "context_key": context_key,
                "consequence_owner": record.consequence_owner,
                "accountable_role": record.accountable_role,
                "ownership_basis": record.ownership_basis,
                "resolved_at": record.resolved_at,
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id=self._ai_system_id,
        )

        return OwnershipResolution(
            system_id=system_id,
            action_type=action_type,
            context_key=context_key,
            consequence_owner=record.consequence_owner,
            accountable_role=record.accountable_role,
            ownership_basis=record.ownership_basis,
            resolved_at=record.resolved_at,
            trace_id=effective_trace_id,
        )
