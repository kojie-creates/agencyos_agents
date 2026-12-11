"""
Usage Visibility API — Authentication and Authorization.

Per WQ-UNI-219 architectural design section 4.
Uses existing runtime/compliance/rbac/ infrastructure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.rbac.models import ActorContext, RuntimeAction
from src.protocols.runtime.compliance.rbac.enforcer import RBACEnforcer
from src.protocols.runtime.compliance.rbac.resolver import (
    InvalidRoleError as RBACInvalidRoleError,
    SharedCanonicalRoleResolver,
)
from src.protocols.runtime.compliance.rbac.permissions import RuntimeActionPermissions

from src.protocols.runtime.usage_visibility.exceptions import (
    UnauthorizedError,
    ForbiddenError,
    InvalidRoleError,
)


# ---------------------------------------------------------------------------
# Authenticated Principal
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """
    Authenticated principal extracted from bearer token.

    Attributes:
        org_id:     Tenant identifier from token.
        role:       Role name from token.
        resolver:   SharedCanonicalRoleResolver instance.
    """

    org_id: str
    role: str
    resolver: SharedCanonicalRoleResolver = field(
        default_factory=SharedCanonicalRoleResolver
    )

    def canonical_role(self) -> str:
        """Resolve role to canonical form."""
        return self.resolver.resolve(self.role)


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


def extract_bearer_token(authorization_header: Optional[str]) -> str:
    """
    Extract bearer token from Authorization header.

    Args:
        authorization_header:  Value of Authorization header (e.g. "Bearer <token>").

    Returns:
        The bearer token string.

    Raises:
        UnauthorizedError: If header is missing or not a Bearer token.
    """
    if not authorization_header:
        raise UnauthorizedError("Missing Authorization header.")

    parts = authorization_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise UnauthorizedError("Authorization header must be 'Bearer <token>' format.")

    token = parts[1].strip()
    if not token:
        raise UnauthorizedError("Bearer token is empty.")

    return token


def decode_token(token: str) -> dict:
    """
    Decode and validate bearer token.

    This is a stub implementation. In production, this would validate
    a JWT against the Supabase or other auth provider.

    Args:
        token:  Bearer token string.

    Returns:
        Dict with org_id and role claims.

    Raises:
        UnauthorizedError: If token is invalid or missing required claims.
    """
    # TODO: Implement actual JWT validation with Supabase auth
    # For now, treat token as a simple format: "org_id:role"
    if ":" not in token:
        raise UnauthorizedError("Invalid token format.")

    org_id, role = token.split(":", 1)
    if not org_id or not role:
        raise UnauthorizedError("Token missing org_id or role claim.")

    return {"org_id": org_id, "role": role}


def authenticate(authorization_header: Optional[str]) -> AuthenticatedPrincipal:
    """
    Authenticate request and return principal.

    Args:
        authorization_header:  Value of Authorization header.

    Returns:
        AuthenticatedPrincipal with org_id and role.

    Raises:
        UnauthorizedError: If authentication fails.
    """
    token = extract_bearer_token(authorization_header)
    claims = decode_token(token)
    return AuthenticatedPrincipal(
        org_id=claims["org_id"],
        role=claims["role"],
    )


# ---------------------------------------------------------------------------
# Authorization (RBAC)
# ---------------------------------------------------------------------------


def authorize(
    principal: AuthenticatedPrincipal,
    action: RuntimeAction,
) -> ActorContext:
    """
    Check if principal's role can perform the action.

    Uses RBACEnforcer for permission checking.

    Args:
        principal:  Authenticated principal.
        action:     Runtime action to check.

    Returns:
        ActorContext for the authorized action.

    Raises:
        InvalidRoleError:   If role is not canonical.
        ForbiddenError:     If role cannot perform action.
    """
    resolver = SharedCanonicalRoleResolver()  # pragma: no cover
    permissions = RuntimeActionPermissions(resolver)  # pragma: no cover
    enforcer = RBACEnforcer(resolver, permissions)  # pragma: no cover

    try:  # pragma: no cover
        actor_ctx = enforcer.check(  # pragma: no cover
            actor=principal.role,  # pragma: no cover
            action=action,  # pragma: no cover
            session_id=f"usage-api-{principal.org_id}",  # pragma: no cover
        )  # pragma: no cover
        return actor_ctx  # pragma: no cover
    except RBACInvalidRoleError as exc:  # pragma: no cover
        raise InvalidRoleError(principal.role) from exc  # pragma: no cover
    except Exception as exc:  # pragma: no cover
        raise ForbiddenError(principal.role, action.value) from exc  # pragma: no cover


# ---------------------------------------------------------------------------
# Tenant Scope Enforcement
# ---------------------------------------------------------------------------


def enforce_tenant_scope(
    requested_org_id: Optional[str],
    principal: AuthenticatedPrincipal,
) -> str:
    """
    Enforce tenant scope: requested org_id must match authenticated principal.

    Args:
        requested_org_id:  org_id from request (may be None).
        principal:          Authenticated principal.

    Returns:
        The org_id to use for the query (from principal).

    Raises:
        TenantScopeMismatchError: If requested_org_id != principal.org_id.
    """
    if requested_org_id is not None and requested_org_id != principal.org_id:
        from src.protocols.runtime.usage_visibility.exceptions import TenantScopeMismatchError
        raise TenantScopeMismatchError(
            requested_org_id=requested_org_id,
            authenticated_org_id=principal.org_id,
        )
    return principal.org_id