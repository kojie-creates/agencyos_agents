"""
RuntimeActionPermissions — WQ-UNI-146.

Defines which roles can perform which runtime actions.
Permissions are resolved via SharedCanonicalRoleResolver so this matrix
references canonical names only (no hardcoded frozensets).

Minimal permissions matrix per the architect design (section 2c).
Extend as needed — this is additive.
"""

from __future__ import annotations

from typing import ClassVar

from src.protocols.runtime.compliance.rbac.models import RuntimeAction
from src.protocols.runtime.compliance.rbac.resolver import SharedCanonicalRoleResolver


# Minimal permissions matrix (additive — extend as needed)
# Canonical role names are resolved via SharedCanonicalRoleResolver at runtime.
# This dict maps RuntimeAction -> frozenset of canonical role names.
_ACTION_PERMISSIONS: dict[RuntimeAction, frozenset[str]] = {
    RuntimeAction.SUBMIT_FIELD_VALUE: frozenset({"engineering", "architect", "qa-tester"}),
    RuntimeAction.BIND_EVIDENCE: frozenset({"engineering", "architect", "qa-tester"}),
    RuntimeAction.FINALIZE_SUBMISSION: frozenset({"engineering", "architect"}),
    RuntimeAction.RUN_EVALUATION: frozenset({"engineering", "architect"}),
    # WQ-UNI-219: Usage Visibility API actions
    RuntimeAction.READ_USAGE_METRICS: frozenset({"engineering", "architect", "qa-tester", "product_steward"}),
    RuntimeAction.READ_USAGE_TRENDS: frozenset({"engineering", "architect", "qa-tester", "product_steward"}),
    RuntimeAction.READ_USAGE_TIER: frozenset({"engineering", "architect", "qa-tester", "product_steward"}),
    # WQ-UNI-3356: Disputed Evidence workflow
    RuntimeAction.OPEN_DISPUTE: frozenset({"engineering", "architect", "qa-tester"}),
    RuntimeAction.LIST_DISPUTES: frozenset({"engineering", "architect", "qa-tester", "product_steward"}),
    RuntimeAction.TRANSITION_DISPUTE: frozenset({"architect", "qa-tester"}),
    # WQ-UNI-3375: Reviewer Calibration ledger
    RuntimeAction.READ_REVIEWER_CALIBRATION: frozenset(
        {"engineering", "architect", "qa-tester", "product_steward"}
    ),
    RuntimeAction.WRITE_REVIEWER_CALIBRATION: frozenset(
        {"architect", "product_steward"}
    ),
}


class RuntimeActionPermissions:
    """
    Defines and checks runtime action permissions.

    Uses SharedCanonicalRoleResolver to validate roles against the
    canonical role_descriptions.md.

    Parameters
    ----------
    resolver: SharedCanonicalRoleResolver
        Injected resolver for canonical role validation.

    Usage
    -----
    resolver = SharedCanonicalRoleResolver()
    permissions = RuntimeActionPermissions(resolver)

    # Check if a role can perform an action
    if permissions.can_perform("Engineering", RuntimeAction.SUBMIT_FIELD_VALUE):
        ...

    # Get all roles that can perform an action
    roles = permissions.get_allowed_roles(RuntimeAction.FINALIZE_SUBMISSION)
    """

    def __init__(self, resolver: SharedCanonicalRoleResolver) -> None:
        self._resolver = resolver
        self._permissions = _ACTION_PERMISSIONS

    def can_perform(self, role_name: str, action: RuntimeAction) -> bool:
        """
        Check if a role can perform a given runtime action.

        Parameters
        ----------
        role_name: str
            The role name to check.
        action: RuntimeAction
            The action to check.

        Returns
        -------
        bool: True if the role is allowed, False otherwise.
        """
        try:
            canonical = self._resolver.resolve(role_name)
        except Exception:
            return False
        allowed = self._permissions.get(action, frozenset())
        return canonical in allowed

    def get_allowed_roles(self, action: RuntimeAction) -> frozenset[str]:
        """
        Get all roles that can perform a given action.

        Parameters
        ----------
        action: RuntimeAction
            The action to query.

        Returns
        -------
        frozenset[str]: Set of canonical role names allowed to perform the action.
        """
        return self._permissions.get(action, frozenset())
