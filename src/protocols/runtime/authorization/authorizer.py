"""
ActionAuthorizer -- WQ-321.

Responsibilities:
  - Accept an actor identity, an action, and the set of roles the actor holds.
  - Evaluate all injected PermissionRules against that context.
  - Produce an AuthorizationDecision (allowed or denied) with a reason.
  - Deny-by-default: if no rule explicitly allows the action for any of the
    actor's roles, the decision is denied.

Design decisions:
  - All permission rules are constructor-injected. No rule list is hardcoded
    here; the canonical default set is assembled by the caller (typically the
    bootstrap layer or a governance service).
  - The authorizer is stateless with respect to individual checks. It holds only
    the immutable rule list, so the same instance may be shared across requests.
  - actor_roles is typed as a collection of AuthorizationRole values. The caller
    is responsible for resolving the actor's roles from the authority layer before
    calling authorize().
  - timestamp is generated inside authorize() so callers cannot supply a
    falsified timestamp.
  - AuthorizationError is not raised by authorize() itself -- it returns the
    decision and the caller decides whether to raise. This allows logging of
    both allowed and denied decisions.
  - When multiple rules match, any allowed=True rule for any of the actor's
    roles grants permission (explicit grant wins over explicit deny).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Collection, Optional, Sequence

from src.protocols.runtime.authorization.schema import (
    AuthorizationAction,
    AuthorizationDecision,
    AuthorizationError,
    AuthorizationRole,
    PermissionRule,
)


class ActionAuthorizer:
    """
    Evaluates permission rules against an actor's current roles.

    Constructor args:
      rules -- ordered sequence of PermissionRule objects to evaluate.
               Pass an empty sequence for a deny-all authorizer (useful
               in testing or environments where authorization is not yet active).

    Usage:
      authorizer = ActionAuthorizer(rules=[
          PermissionRule(AuthorizationRole.ADMIN, AuthorizationAction.CREATE_RULE, True),
          PermissionRule(AuthorizationRole.RULE_AUTHOR, AuthorizationAction.CREATE_RULE, True),
          PermissionRule(AuthorizationRole.VIEWER, AuthorizationAction.VIEW_GOVERNANCE, True),
      ])

      decision = authorizer.authorize(
          actor_id="user-001",
          action=AuthorizationAction.CREATE_RULE,
          actor_roles=[AuthorizationRole.RULE_AUTHOR],
      )
      # decision.allowed == True, decision.reason explains which rule matched
    """

    def __init__(self, rules: Sequence[PermissionRule]) -> None:
        self._rules: tuple[PermissionRule, ...] = tuple(rules)

    def authorize(
        self,
        actor_id: str,
        action: AuthorizationAction,
        actor_roles: Collection[AuthorizationRole],
    ) -> AuthorizationDecision:
        """
        Evaluate all permission rules for this (actor, action, roles) triple.

        Returns an AuthorizationDecision with allowed=True if any rule explicitly
        grants permission for any of the actor's roles. Returns allowed=False
        (deny-by-default) if no matching grant rule is found.

        Args:
          actor_id    -- unique identifier of the actor performing the action
          action      -- the AuthorizationAction being requested
          actor_roles -- the roles the actor holds; resolved by the caller from
                         the authority layer before this call

        Returns:
          AuthorizationDecision with allowed=True/False, reason, and matched rules
        """
        timestamp = datetime.now(timezone.utc).isoformat()

        if not actor_roles:
            return AuthorizationDecision(
                actor_id=actor_id,
                action=action,
                roles=(),
                allowed=False,
                reason=f"No roles assigned to actor '{actor_id}'; denied by default.",
                timestamp=timestamp,
                matched_rules=(),
            )

        roles_set = set(actor_roles)

        # Collect all matching rules for any of the actor's roles and this action.
        matching_allowed: list[int] = []
        matching_denied: list[int] = []

        for idx, rule in enumerate(self._rules):
            if rule.action == action and rule.role in roles_set:
                if rule.allowed:
                    matching_allowed.append(idx)
                else:
                    matching_denied.append(idx)

        # Explicit grant wins: any allowed rule for any role grants permission.
        if matching_allowed:
            matched_rule_indices = tuple(matching_allowed)
            matched_roles = [self._rules[i].role.value for i in matching_allowed]
            return AuthorizationDecision(
                actor_id=actor_id,
                action=action,
                roles=tuple(actor_roles),
                allowed=True,
                reason=(
                    f"Action '{action.value}' permitted for actor '{actor_id}' "
                    f"via roles: {matched_roles}."
                ),
                timestamp=timestamp,
                matched_rules=matched_rule_indices,
            )

        # No allowed rule matched. If there are explicit deny rules, cite them.
        if matching_denied:
            matched_rule_indices = tuple(matching_denied)
            denied_roles = [self._rules[i].role.value for i in matching_denied]
            return AuthorizationDecision(
                actor_id=actor_id,
                action=action,
                roles=tuple(actor_roles),
                allowed=False,
                reason=(
                    f"Action '{action.value}' explicitly denied for actor '{actor_id}' "
                    f"with roles: {denied_roles}."
                ),
                timestamp=timestamp,
                matched_rules=matched_rule_indices,
            )

        # No rule matched at all: deny by default.
        return AuthorizationDecision(
            actor_id=actor_id,
            action=action,
            roles=tuple(actor_roles),
            allowed=False,
            reason=(
                f"No permission rule found for action '{action.value}' "
                f"and actor '{actor_id}' with roles "
                f"{[r.value for r in actor_roles]}; denied by default."
            ),
            timestamp=timestamp,
            matched_rules=(),
        )

    def check(
        self,
        actor_id: str,
        action: AuthorizationAction,
        actor_roles: Collection[AuthorizationRole],
    ) -> None:
        """
        Authorize and raise AuthorizationError if denied.

        Convenience method: calls authorize() and raises AuthorizationError
        if the decision is denied. This matches the SoDEnforcer.check() pattern
        of raising on violation.

        Args:
          actor_id    -- unique identifier of the actor performing the action
          action      -- the AuthorizationAction being requested
          actor_roles -- the roles the actor holds

        Raises:
          AuthorizationError -- if the action is not permitted
        """
        decision = self.authorize(actor_id, action, actor_roles)
        if not decision.allowed:
            raise AuthorizationError(decision)