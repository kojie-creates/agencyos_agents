"""
Runtime Authorization Integrity Engine -- WQ-UNI-079.

Ensures all runtime actions are explicitly authorized before execution proceeds.
No implicit execution paths are permitted. Authorization failure results in a
hard failure state: the wrapped callable is never invoked.

Design decisions:
- AuthorizationIntegrityEngine wraps ActionAuthorizer and AuthorizationLog.
  It is the enforcement layer, not the evaluation layer. Evaluation is
  delegated to ActionAuthorizer; logging is delegated to AuthorizationLog.
- Constructor-injected: ActionAuthorizer, AuthorizationLog, trace_id, turn_number.
  The engine holds no mutable state; the same instance may be shared across requests.
- enforce() accepts an actor, action, roles, and a callable. Authorization is
  checked first via ActionAuthorizer.check() (raises AuthorizationError on deny).
  The decision is logged. The callable is invoked only after a successful check.
  If authorization is denied, AuthorizationError propagates to the caller — the
  callable never executes.
- enforce_action() is a check-only variant: no callable, returns the decision.
  Raises AuthorizationError on deny, returns AuthorizationDecision on allow.
- All decisions (allow and deny) are logged immutably via AuthorizationLog.
  Logging happens in all cases — the log call precedes the callable invocation
  so that even a crashing callable has its authorization decision on record.
- authorize_only() returns a decision without raising, for callers that want
  to inspect the decision before deciding whether to proceed.
- Deny-by-default: ActionAuthorizer returns denied if no allow rule matches.
- Authorization is re-evaluated on every enforce() call (continuous validation).
  There is no cached authorization state. This satisfies the "authorization must
  be continuously validated" requirement.
- No downstream system may invoke a callable through this engine without a
  successful explicit authorization check. Implicit execution paths do not exist
  in this design: enforce() has no code path that reaches fn() without passing
  through ActionAuthorizer.check().

Dependencies:
  - runtime/authorization/authorizer.py (ActionAuthorizer -- WQ-321)
  - runtime/authorization/log.py (AuthorizationLog -- WQ-321)
  - runtime/authorization/schema.py (types -- WQ-321)

Related closed tickets:
  - WQ-UNI-028: Agent Accountability Mapping (closed)
  - WQ-UNI-037: Applicability Rule Schema Enforcement (closed)
"""

from __future__ import annotations

from typing import Any, Callable, Collection, Optional, TypeVar

from src.protocols.runtime.authorization.authorizer import ActionAuthorizer
from src.protocols.runtime.authorization.log import AuthorizationLog
from src.protocols.runtime.authorization.schema import (
    AuthorizationAction,
    AuthorizationDecision,
    AuthorizationError,
    AuthorizationRole,
)

T = TypeVar("T")


class AuthorizationIntegrityEngine:
    """
    Enforcement layer: all runtime actions must pass explicit authorization
    before execution. No implicit execution paths permitted.

    Constructor args:
      authorizer   -- ActionAuthorizer instance holding the current rule set.
                      The engine never modifies the rule set; it is read-only.
      auth_log     -- AuthorizationLog instance for immutable decision recording.
                      Pass None to disable logging (test-only; not for production).
      trace_id     -- Causal trace identifier for all log entries emitted by
                      this engine instance. Callers must supply a real trace_id;
                      the engine does not fabricate trace identity.
      turn_number  -- Turn number within the causal trace (default 0).

    Usage::

        engine = AuthorizationIntegrityEngine(
            authorizer=authorizer,
            auth_log=auth_log,
            trace_id="trace-abc123",
            turn_number=1,
        )

        # Enforce authorization before running a callable:
        result = engine.enforce(
            actor_id="user-001",
            action=AuthorizationAction.EDIT_POLICY,
            actor_roles=[AuthorizationRole.POLICY_EDITOR],
            fn=some_fn,
            fn_arg1,
            keyword=value,
        )

        # Check authorization only (no callable):
        decision = engine.enforce_action(
            actor_id="user-001",
            action=AuthorizationAction.VIEW_AUDIT_LOG,
            actor_roles=[AuthorizationRole.AUDITOR],
        )
    """

    def __init__(
        self,
        authorizer: ActionAuthorizer,
        auth_log: Optional[AuthorizationLog],
        trace_id: str,
        turn_number: int = 0,
        *,
        region: str,
        jurisdiction: str,
    ) -> None:
        self._authorizer = authorizer
        self._auth_log = auth_log
        self._trace_id = trace_id
        self._turn_number = turn_number
        self._sequence = 0
        self._region = region
        self._jurisdiction = jurisdiction

    def _next_sequence(self) -> int:
        """Return and increment the per-instance sequence counter."""
        seq = self._sequence
        self._sequence += 1
        return seq

    def _log_decision(self, decision: AuthorizationDecision) -> None:
        """
        Write a decision to the AuthorizationLog if one is configured.

        Logging is best-effort in the sense that a None auth_log is permitted
        for test environments. In production, auth_log must always be set.
        """
        if self._auth_log is not None:
            self._auth_log.log(
                decision=decision,
                trace_id=self._trace_id,
                turn_number=self._turn_number,
                sequence=self._next_sequence(),
                region=self._region,
                jurisdiction=self._jurisdiction,
            )

    def authorize_only(
        self,
        actor_id: str,
        action: AuthorizationAction,
        actor_roles: Collection[AuthorizationRole],
    ) -> AuthorizationDecision:
        """
        Evaluate authorization and return the decision. Does not raise.

        Logs the decision (allow or deny). Does not execute any callable.
        Use this when the caller needs to inspect the decision before deciding
        how to proceed. For enforcement with a callable, use enforce().

        Args:
          actor_id    -- unique identifier of the actor requesting the action
          action      -- the AuthorizationAction being requested
          actor_roles -- the roles the actor holds at this point in time

        Returns:
          AuthorizationDecision -- always returned, regardless of allow/deny
        """
        decision = self._authorizer.authorize(actor_id, action, actor_roles)
        self._log_decision(decision)
        return decision

    def enforce_action(
        self,
        actor_id: str,
        action: AuthorizationAction,
        actor_roles: Collection[AuthorizationRole],
    ) -> AuthorizationDecision:
        """
        Enforce authorization. Raise AuthorizationError if denied.

        Logs the decision before raising. This ensures the denial is on record
        even if the caller catches and swallows AuthorizationError.

        Args:
          actor_id    -- unique identifier of the actor requesting the action
          action      -- the AuthorizationAction being requested
          actor_roles -- the roles the actor holds at this point in time

        Returns:
          AuthorizationDecision -- only returned when allowed=True

        Raises:
          AuthorizationError -- if the action is denied; decision is logged
                                before the error is raised
        """
        decision = self._authorizer.authorize(actor_id, action, actor_roles)
        self._log_decision(decision)
        if not decision.allowed:
            raise AuthorizationError(decision)
        return decision

    def enforce(
        self,
        actor_id: str,
        action: AuthorizationAction,
        actor_roles: Collection[AuthorizationRole],
        fn: Callable[..., T],
        /,
        *args: Any,
        **kwargs: Any,
    ) -> T:
        """
        Enforce authorization, then execute fn if and only if authorized.

        Authorization is evaluated fresh on every call (continuous validation).
        The decision is logged before fn is invoked. If authorization is denied,
        AuthorizationError is raised and fn never executes.

        No implicit execution path exists: fn is unreachable without a
        successful enforce_action() call inside this method.

        Args:
          actor_id    -- unique identifier of the actor requesting the action
          action      -- the AuthorizationAction being requested
          actor_roles -- the roles the actor holds at this point in time
          fn          -- the callable to invoke if authorization succeeds
          *args       -- positional arguments forwarded to fn
          **kwargs    -- keyword arguments forwarded to fn

        Returns:
          The return value of fn(*args, **kwargs)

        Raises:
          AuthorizationError -- if the action is denied; fn is not called
        """
        # enforce_action logs the decision (allow or deny) before fn runs.
        # If denied, AuthorizationError propagates here — fn unreachable.
        self.enforce_action(actor_id, action, actor_roles)

        # Authorization confirmed. Execute the callable.
        return fn(*args, **kwargs)
