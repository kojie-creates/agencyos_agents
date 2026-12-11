"""
runtime/governance/role_completeness/__init__.py — WQ-UNI-047

Actor Role Completeness Validator.

Ensures all governance roles are explicitly defined and assigned
across proposers, targets, enforcers, and monitors.
"""

from src.protocols.runtime.governance.role_completeness.validator import (
    GovernanceRole,
    RoleDefinition,
    RoleCompletenessRecord,
    RoleCompletenessReport,
    RoleMissingError,
    validate_role_completeness,
)

__all__ = [
    "GovernanceRole",
    "RoleDefinition",
    "RoleCompletenessRecord",
    "RoleCompletenessReport",
    "RoleMissingError",
    "validate_role_completeness",
]
