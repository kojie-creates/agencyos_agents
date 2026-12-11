"""
RBACEnforcer — WQ-UNI-146.

Enforcement decorator/wrapper for intake engine methods.
Enforcement is additive — no modifications to existing OBEXGATE
governance_plane_authorization_gate.

Per the design:
- check() raises RBACPermissionDenied on failure (non-blocking)
- decorate_method() is a decorator factory for intake engine methods
- On success, returns ActorContext for WQ-UNI-147 consumption
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import wraps
from typing import Any, Callable, TypeVar, overload

from src.protocols.runtime.compliance.rbac.models import ActorContext, RuntimeAction
from src.protocols.runtime.compliance.rbac.resolver import (
    InvalidRoleError,
    SharedCanonicalRoleResolver,
)
from src.protocols.runtime.compliance.rbac.permissions import RuntimeActionPermissions

F = TypeVar("F", bound=Callable[..., Any])


class RBACPermissionDenied(Exception):
    """
    Raised when an actor does not have permission to perform an action.

    Per the design: enforcement decorator/middleware does NOT block —
    raises typed exception for the caller to handle. Harness B and Harness C
    (the callers) decide how to handle denied actions.
    """

    def __init__(
        self,
        actor: str,
        action: RuntimeAction,
        message: str | None = None,
    ) -> None:
        self.actor = actor
        self.action = action
        if message is None:
            message = (
                f"Role '{actor}' is not permitted to perform action "
                f"'{action.value}'. Check RuntimeActionPermissions for allowed roles."
            )
        super().__init__(message)


class RBACEnforcer:
    """
    RBAC enforcement for the EVF intake engine.

    Inject at construction and use check() directly or decorate_method()
    to wrap intake engine methods.

    Parameters
    ----------
    resolver: SharedCanonicalRoleResolver
        Injected resolver for canonical role validation.
    permissions: RuntimeActionPermissions
        Injected permissions matrix.

    Usage
    -----
    resolver = SharedCanonicalRoleResolver()
    permissions = RuntimeActionPermissions(resolver)
    enforcer = RBACEnforcer(resolver, permissions)

    # Direct check
    actor_ctx = enforcer.check("Engineering", RuntimeAction.SUBMIT_FIELD_VALUE, "session-123")

    # Decorator
    @enforcer.decorate_method(RuntimeAction.SUBMIT_FIELD_VALUE)
    def submit_field_value(self, session_id, field_id, value, actor):
        ...
    """

    def __init__(
        self,
        resolver: SharedCanonicalRoleResolver | None = None,
        permissions: RuntimeActionPermissions | None = None,
    ) -> None:
        if resolver is None:
            resolver = SharedCanonicalRoleResolver()
        if permissions is None:
            permissions = RuntimeActionPermissions(resolver)

        self._resolver = resolver
        self._permissions = permissions

    def check(
        self,
        actor: str,
        action: RuntimeAction,
        session_id: str,
    ) -> ActorContext:
        """
        Check if an actor can perform an action and return ActorContext.

        Parameters
        ----------
        actor: str
            The role name of the actor attempting the action.
        action: RuntimeAction
            The action being attempted.
        session_id: str
            The session the action is being performed on.

        Returns
        -------
        ActorContext: On success, carries actor identity for WQ-UNI-147.

        Raises
        ------
        RBACPermissionDenied
            If the actor is not permitted to perform the action.
        InvalidRoleError
            If the actor role is not a canonical role.
        """
        canonical = self._resolver.resolve(actor)

        if not self._permissions.can_perform(actor, action):
            raise RBACPermissionDenied(actor=actor, action=action)

        return ActorContext.create(
            actor=canonical,
            session_id=session_id,
            action=action,
        )

    def decorate_method(
        self,
        action: RuntimeAction,
        actor_param: str = "actor",
    ) -> Callable[[F], F]:
        """
        Decorator factory for intake engine methods.

        Creates a decorator that:
        1. Extracts the actor from the method's keyword arguments
        2. Calls check() before executing the method
        3. Returns (result, ActorContext) tuple on success

        Parameters
        ----------
        action: RuntimeAction
            The action this method represents.
        actor_param: str
            Name of the keyword argument containing the actor role name.
            Defaults to "actor".

        Returns
        -------
        Callable[[F], F]: Decorator that wraps the method.

        Usage
        -----
        enforcer = RBACEnforcer()

        @enforcer.decorate_method(RuntimeAction.SUBMIT_FIELD_VALUE)
        def submit_field_value(self, session_id, field_id, value, actor="Engineering"):
            # ... existing implementation ...
            return updated_session
        """

        def decorator(method: F) -> F:
            @wraps(method)
            def wrapper(*args: Any, **kwargs: Any) -> tuple[Any, ActorContext] | Any:
                # Extract actor from kwargs or use default
                actor = kwargs.pop(actor_param, None)
                if actor is None:
                    # Try positional after self
                    if len(args) > 1:
                        actor = args[1]
                        args = args[:1] + args[2:]

                if actor is None:
                    raise TypeError(
                        f"decorate_method({action.value}) requires '{actor_param}' "
                        "argument to be passed."
                    )

                # Extract session_id from kwargs or args
                session_id = kwargs.get("session_id")
                if session_id is None and len(args) > 0:
                    session_id = args[0] if not isinstance(args[0], object) else None

                actor_ctx = self.check(actor, action, session_id or "")
                result = method(*args, **kwargs)
                return (result, actor_ctx)

            return wrapper  # type: ignore[return-value]

        return decorator
