"""
AuthorizationLog -- append-only authorization decision event writer (WQ-321).

Responsibilities:
  - Accept an AuthorizationDecision and write it as an
    authorization_decision event to the ImmutableEventLog.
  - Carry no authorization logic; this module is purely a persistence adapter.

Design decisions:
  - ImmutableEventLog is constructor-injected. The writer holds no log path and
    creates no log file itself. This preserves testability and allows the same
    log instance to receive events from multiple subsystems.
  - The event_type string "authorization_decision" is a canonical event type.
  - trace_id and turn_number are required by EventRecord (see
    runtime/state/immutable_event_log.py). Callers must supply a causal
    trace context; the writer does not fabricate trace identity.
  - The payload mirrors AuthorizationDecision fields verbatim plus the source
    module for downstream filtering.
  - Follows the same pattern as SoDViolationWriter (runtime/sod/violation_log.py).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.protocols.runtime.authorization.schema import AuthorizationDecision

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


class AuthorizationLog:
    """
    Writes authorization decision events to an ImmutableEventLog.

    Constructor args:
      event_log -- a fully constructed ImmutableEventLog instance. The writer
                   holds a reference but does not own the log lifecycle.

    Usage:
      auth_log = AuthorizationLog(event_log=log)
      auth_log.log(
          decision=decision,
          trace_id="trace_abc123",
          turn_number=4,
      )

    The resulting EventRecord written to the log will have:
      event_type = "authorization_decision"
      payload    = {
          "actor_id": ...,
          "action": ...,
          "roles": [...],
          "allowed": ...,
          "reason": ...,
          "timestamp": ...,
          "matched_rules": [...],
          "source": "runtime.authorization",
      }
    """

    EVENT_TYPE = "authorization_decision"

    def __init__(self, event_log: "ImmutableEventLog") -> None:
        self._log = event_log

    def log(
        self,
        decision: AuthorizationDecision,
        trace_id: str,
        turn_number: int,
        sequence: int = 0,
        *,
        region: str,
        jurisdiction: str,
    ) -> str:
        """
        Append an authorization_decision event to the ImmutableEventLog.

        Args:
          decision    -- the AuthorizationDecision produced by ActionAuthorizer.authorize()
          trace_id    -- causal trace identifier from the enclosing operation
          turn_number -- turn number from the enclosing causal trace context
          sequence    -- sequence number within the turn (default 0 for
                         authorization events that are not trace events)

        Returns:
          The event_id of the written event record.
        """
        payload = {
            "actor_id": decision.actor_id,
            "action": decision.action.value,
            "roles": [r.value for r in decision.roles],
            "allowed": decision.allowed,
            "reason": decision.reason,
            "timestamp": decision.timestamp,
            "matched_rules": list(decision.matched_rules),
            "source": "runtime.authorization",
        }
        return self._log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=self.EVENT_TYPE,
            payload=payload,
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="obexgate",
        )