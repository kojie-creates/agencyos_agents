"""
runtime/authorization -- Fine-Grained Authorization package (WQ-321).

Public exports:
  AuthorizationRole    -- enum of all roles subject to permission gating
  AuthorizationAction   -- enum of all governance actions that need gating
  PermissionRule        -- frozen dataclass mapping (role, action) -> allowed/denied
  AuthorizationDecision -- frozen dataclass recording an authorization decision
  AuthorizationError    -- exception raised when authorization is denied
  ActionAuthorizer     -- main authorizer: authorize() and check() methods
  AuthorizationLog      -- append-only authorization decision event writer
"""

from src.protocols.runtime.authorization.schema import (
    AuthorizationAction,
    AuthorizationDecision,
    AuthorizationError,
    AuthorizationRole,
    PermissionRule,
)
from src.protocols.runtime.authorization.authorizer import ActionAuthorizer
from src.protocols.runtime.authorization.log import AuthorizationLog

__all__ = [
    "AuthorizationAction",
    "AuthorizationDecision",
    "AuthorizationError",
    "AuthorizationRole",
    "ActionAuthorizer",
    "AuthorizationLog",
    "PermissionRule",
]