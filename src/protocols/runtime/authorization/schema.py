"""
Authorization schema types -- WQ-321.

Defines the core types for fine-grained authorization of governance actions.
Authorization answers: "Does this actor have permission to perform this action?"
This is distinct from SoD (which answers: "Does this actor hold conflicting roles?").

Design decisions:
- AuthorizationRole is a str Enum (matching SoDRole convention) that includes all
  SoDRole values plus additional operational roles (ADMIN, VIEWER, AUDITOR).
- AuthorizationAction enumerates all governance actions that require permission gating.
- PermissionRule is frozen; rule sets are built at startup and never mutated at runtime.
  No hardcoded permission lists live here -- they are injected at construction time.
- AuthorizationDecision is frozen and always produced (both allowed and denied cases)
  so callers can log every decision. The caller decides whether to raise
  AuthorizationError based on the decision.
- Default policy is deny-unless-explicitly-allowed.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class AuthorizationRole(str, Enum):
    """Four-tier role model. Granular SoD roles removed -- enforcement
    is role-level with explicit grant grid."""
    USER = "user"
    MANAGER = "manager"
    ADMIN = "admin"
    VIEWER = "viewer"


class AuthorizationAction(str, Enum):
    """Every gated operation in the system. Deny-by-default outside this enum."""
    # Submission / EVF intake
    SUBMIT_EVF = "submit_evf"
    VIEW_STATUS = "view_status"
    ACCESS_PREQUAL = "access_prequal"

    # Oversight
    VIEW_VIOLATIONS = "view_violations"
    EXPORT_ARTIFACTS = "export_artifacts"
    VIEW_AUDIT_LOG = "view_audit_log"
    VIEW_GOVERNANCE = "view_governance"
    SUBMIT_OVERRIDE = "submit_override"
    APPROVE_OVERRIDE = "approve_override"

    # Admin
    MANAGE_ORGS = "manage_orgs"
    ROTATE_KEYS = "rotate_keys"
    TOGGLE_DEMO = "toggle_demo"
    MANAGE_USERS = "manage_users"
    ASSIGN_ROLES = "assign_roles"

    # WQ-UNI-492: Client evidence document actions
    UPLOAD_DOCUMENT = "upload_document"
    VIEW_EVIDENCE_DOCUMENT = "view_evidence_document"


@dataclass(frozen=True)
class PermissionRule:
    """
    A single permission rule: grants or denies an action for a role.

    Semantics: an actor holding `role` is allowed to perform `action`
    when `allowed` is True. When multiple rules match, any allowed=True
    rule overrides all denied rules (explicit grant wins).

    Fields:
      role    -- the AuthorizationRole this rule applies to
      action  -- the AuthorizationAction being gated
      allowed -- True to permit, False to explicitly deny
    """

    role: AuthorizationRole
    action: AuthorizationAction
    allowed: bool


@dataclass(frozen=True)
class AuthorizationDecision:
    """
    Immutable record of an authorization decision (allow or deny).

    Every call to ActionAuthorizer.authorize() produces one AuthorizationDecision,
    regardless of outcome. This ensures all authorization checks are logged.

    Fields:
      actor_id   -- unique identifier of the actor requesting the action
      action     -- the AuthorizationAction being requested
      roles      -- the set of AuthorizationRole values the actor holds
      allowed    -- True if the action is permitted, False if denied
      reason     -- human-readable explanation of the decision
      timestamp  -- ISO 8601 UTC timestamp of the decision
      matched_rules -- list of PermissionRule indices that contributed to the decision
    """

    actor_id: str
    action: AuthorizationAction
    roles: tuple[AuthorizationRole, ...]
    allowed: bool
    reason: str
    timestamp: str
    matched_rules: tuple[int, ...]


class AuthorizationError(Exception):
    """
    Raised when an actor's action is denied by the authorization layer.

    Carries the AuthorizationDecision for upstream handling and logging.
    """

    def __init__(self, decision: AuthorizationDecision) -> None:
        self.decision = decision
        super().__init__(
            f"Authorization denied: actor '{decision.actor_id}' attempted "
            f"'{decision.action.value}' with roles "
            f"{[r.value for r in decision.roles]} -- {decision.reason}"
        )