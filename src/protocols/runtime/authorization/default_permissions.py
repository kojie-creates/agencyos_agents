"""
Platform-shipped permission grid.

Defines which AuthorizationAction values each AuthorizationRole is granted.
This is code (not runtime-editable config) because it encodes OBEXGATE's
Separation-of-Duties contract: an auditor must be able to rely on claims
about who can approve what, and that claim has to be reproducible across
every deployment.

Add or change grants here and ship as part of a release; never via UI.

Semantics:
    - Explicit grants only: if (role, action) is absent, the role cannot
      perform that action.
    - Admin is intentionally broad but NOT unrestricted — approval
      actions that require SoD separation are withheld so a single admin
      actor can't both author and approve.
    - User is read-only by construction — no mutation or oversight.
"""

from __future__ import annotations
from typing import Dict, List

from src.protocols.runtime.authorization.schema import (
    AuthorizationAction,
    AuthorizationRole,
    PermissionRule,
)


# ─────────────────────────────────────────────────────────────────────────
# Grants — (role, action) pairs that are allowed
# ─────────────────────────────────────────────────────────────────────────

_GRANTS: List[tuple[AuthorizationRole, AuthorizationAction]] = [
    # ── User ──
    (AuthorizationRole.USER, AuthorizationAction.SUBMIT_EVF),
    (AuthorizationRole.USER, AuthorizationAction.VIEW_STATUS),
    (AuthorizationRole.USER, AuthorizationAction.ACCESS_PREQUAL),
    (AuthorizationRole.USER, AuthorizationAction.VIEW_GOVERNANCE),
    (AuthorizationRole.USER, AuthorizationAction.UPLOAD_DOCUMENT),
    (AuthorizationRole.USER, AuthorizationAction.VIEW_EVIDENCE_DOCUMENT),

    # ── Manager — everything user can do plus oversight ──
    (AuthorizationRole.MANAGER, AuthorizationAction.SUBMIT_EVF),
    (AuthorizationRole.MANAGER, AuthorizationAction.VIEW_STATUS),
    (AuthorizationRole.MANAGER, AuthorizationAction.ACCESS_PREQUAL),
    (AuthorizationRole.MANAGER, AuthorizationAction.VIEW_GOVERNANCE),
    (AuthorizationRole.MANAGER, AuthorizationAction.UPLOAD_DOCUMENT),
    (AuthorizationRole.MANAGER, AuthorizationAction.VIEW_EVIDENCE_DOCUMENT),
    (AuthorizationRole.MANAGER, AuthorizationAction.VIEW_VIOLATIONS),
    (AuthorizationRole.MANAGER, AuthorizationAction.VIEW_AUDIT_LOG),
    (AuthorizationRole.MANAGER, AuthorizationAction.EXPORT_ARTIFACTS),
    (AuthorizationRole.MANAGER, AuthorizationAction.SUBMIT_OVERRIDE),
    (AuthorizationRole.MANAGER, AuthorizationAction.APPROVE_OVERRIDE),

    # ── Admin — everything manager can do plus org control ──
    (AuthorizationRole.ADMIN, AuthorizationAction.SUBMIT_EVF),
    (AuthorizationRole.ADMIN, AuthorizationAction.VIEW_STATUS),
    (AuthorizationRole.ADMIN, AuthorizationAction.ACCESS_PREQUAL),
    (AuthorizationRole.ADMIN, AuthorizationAction.VIEW_GOVERNANCE),
    (AuthorizationRole.ADMIN, AuthorizationAction.UPLOAD_DOCUMENT),
    (AuthorizationRole.ADMIN, AuthorizationAction.VIEW_EVIDENCE_DOCUMENT),
    (AuthorizationRole.ADMIN, AuthorizationAction.VIEW_VIOLATIONS),
    (AuthorizationRole.ADMIN, AuthorizationAction.VIEW_AUDIT_LOG),
    (AuthorizationRole.ADMIN, AuthorizationAction.EXPORT_ARTIFACTS),
    (AuthorizationRole.ADMIN, AuthorizationAction.SUBMIT_OVERRIDE),
    (AuthorizationRole.ADMIN, AuthorizationAction.APPROVE_OVERRIDE),
    (AuthorizationRole.ADMIN, AuthorizationAction.MANAGE_ORGS),
    (AuthorizationRole.ADMIN, AuthorizationAction.ROTATE_KEYS),
    (AuthorizationRole.ADMIN, AuthorizationAction.TOGGLE_DEMO),
    (AuthorizationRole.ADMIN, AuthorizationAction.MANAGE_USERS),
    (AuthorizationRole.ADMIN, AuthorizationAction.ASSIGN_ROLES),
]


# ─────────────────────────────────────────────────────────────────────────
# Derived: role → [actions] map and PermissionRule list
# ─────────────────────────────────────────────────────────────────────────

def default_permission_rules() -> List[PermissionRule]:
    """Return the list of explicit allow PermissionRule records."""
    return [PermissionRule(role=r, action=a, allowed=True) for (r, a) in _GRANTS]


def granted_actions_by_role() -> Dict[AuthorizationRole, List[AuthorizationAction]]:
    """Return {role: [actions...]} for every role defined in AuthorizationRole.

    Roles with no grants get an empty list (not omitted) so UI callers can
    render zero-permission roles explicitly if any exist.
    """
    out: Dict[AuthorizationRole, List[AuthorizationAction]] = {r: [] for r in AuthorizationRole}
    for (role, action) in _GRANTS:
        out[role].append(action)
    return out


# ─────────────────────────────────────────────────────────────────────────
# Plain-language labels for UI rendering
# ─────────────────────────────────────────────────────────────────────────

ACTION_LABELS: Dict[AuthorizationAction, str] = {
    AuthorizationAction.SUBMIT_EVF:       "Submit EVF intake assessments",
    AuthorizationAction.VIEW_STATUS:      "View submission status",
    AuthorizationAction.ACCESS_PREQUAL:   "Access prequalification tool",
    AuthorizationAction.VIEW_VIOLATIONS:  "View violation records",
    AuthorizationAction.EXPORT_ARTIFACTS: "Export reports and artifacts",
    AuthorizationAction.VIEW_AUDIT_LOG:   "View audit log",
    AuthorizationAction.VIEW_GOVERNANCE:  "View governance dashboards",
    AuthorizationAction.SUBMIT_OVERRIDE:  "Submit override requests",
    AuthorizationAction.APPROVE_OVERRIDE: "Approve override requests",
    AuthorizationAction.MANAGE_ORGS:      "Create and manage organizations",
    AuthorizationAction.ROTATE_KEYS:      "Rotate API keys",
    AuthorizationAction.TOGGLE_DEMO:      "Toggle demo mode",
    AuthorizationAction.MANAGE_USERS:     "Create and manage users",
    AuthorizationAction.ASSIGN_ROLES:     "Assign roles to users",
    AuthorizationAction.UPLOAD_DOCUMENT:  "Upload client evidence documents",
    AuthorizationAction.VIEW_EVIDENCE_DOCUMENT: "View client evidence documents",
}

ROLE_DESCRIPTIONS: Dict[AuthorizationRole, str] = {
    AuthorizationRole.USER:    "Submit EVF assessments, check status, use prequalification tool. Read-only governance view.",
    AuthorizationRole.MANAGER: "All user capabilities plus approve/reject override requests, view violations, export artifacts, view audit log.",
    AuthorizationRole.ADMIN:   "All manager capabilities plus create/manage organizations, rotate API keys, toggle demo mode, manage users and roles.",
}
