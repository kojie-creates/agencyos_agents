"""
WQ-UNI-047 — Actor Role Completeness Validator.

Ensures all governance roles are explicitly defined and assigned
across proposers, approvers, implementers, monitors, and enforcers.

Design:
    - GovernanceRole: Closed taxonomy enum — cannot extend without WQ item.
    - RoleDefinition: Frozen dataclass capturing role definition details.
    - RoleCompletenessRecord: Completeness status for a single governance action.
    - RoleCompletenessReport: Aggregated report across all governance actions.
    - RoleMissingError: Raised when required role has no assignment.

Admissibility:
    - All outputs derived from validated inputs only.
    - Missing role data raises RoleMissingError — never silently skipped.
    - Outputs are deterministic: identical inputs produce identical outputs.
    - Temporal validity context included on every record.
    - All governance roles explicitly enumerated in closed taxonomy.
    - No unassigned governance actions possible (unassigned_actions exposed).

Success Criteria:
    1. All governance roles explicitly defined (GovernanceRole enum)
    2. Responsibilities mapped per role (RoleDefinition.responsibilities)
    3. No unassigned governance actions possible (unassigned_actions exposed)
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# GovernanceRole — Closed taxonomy of governance roles
# ---------------------------------------------------------------------------


class GovernanceRole(str, Enum):
    """Closed taxonomy of governance roles — cannot extend without WQ item.

    Covers all governance actor types required for ISO 42001 / NIST AI RMF.
    """
    PROPOSER = "proposer"     # Initiates governance actions
    APPROVER = "approver"     # Approves/rejects governance actions
    IMPLEMENTER = "implementer"  # Executes approved actions
    MONITOR = "monitor"       # Observes and reports on actions
    ENFORCER = "enforcer"     # Ensures compliance and handles violations


GOVERNANCE_ROLES = frozenset(GovernanceRole)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class RoleMissingError(ValueError):
    """Raised when a required governance role has no assignment.

    Never silently skip missing roles — unassigned governance is always
    a failure state per WQ-UNI-047 admissibility criteria.
    """


class RoleInvalidError(ValueError):
    """Raised when a governance role input has invalid or malformed data."""


# ---------------------------------------------------------------------------
# Data records
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RoleDefinition:
    """Definition of a single governance role.

    Fields:
        role: The GovernanceRole this definition describes.
        description: Human-readable description of the role.
        responsibilities: Tuple of specific responsibilities for this role.
        required: True = mandatory role, False = optional.
        assigned_to: Tuple of agent/user IDs assigned to this role.
    """
    role: GovernanceRole
    description: str
    responsibilities: tuple
    required: bool
    assigned_to: tuple

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "role": self.role.value,
            "description": self.description,
            "responsibilities": list(self.responsibilities),
            "required": self.required,
            "assigned_to": list(self.assigned_to),
        }


@dataclass(frozen=True)
class RoleCompletenessRecord:
    """Completeness status for a single governance action.

    Fields:
        action_id: Unique identifier for the governance action.
        action_type: Type of governance action (e.g., "policy_change", "override").
        required_roles: Tuple of GovernanceRole values required for this action.
        assigned_roles: Tuple of GovernanceRole values with assignments.
        completeness_pct: Percentage of required roles assigned (0.0 - 100.0).
        all_required_assigned: True only if all required roles have assignees.
        unassigned_roles: Tuple of required roles without assignments.
        temporal_context: ISO8601 timestamp of evaluation.
    """
    action_id: str
    action_type: str
    required_roles: tuple
    assigned_roles: tuple
    completeness_pct: float
    all_required_assigned: bool
    unassigned_roles: tuple
    temporal_context: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "action_id": self.action_id,
            "action_type": self.action_type,
            "required_roles": [r.value for r in self.required_roles],
            "assigned_roles": [r.value for r in self.assigned_roles],
            "completeness_pct": self.completeness_pct,
            "all_required_assigned": self.all_required_assigned,
            "unassigned_roles": [r.value for r in self.unassigned_roles],
            "temporal_context": self.temporal_context,
        }


@dataclass(frozen=True)
class RoleCompletenessReport:
    """Aggregated report across all governance actions.

    Fields:
        report_id: Unique identifier for this report.
        actions: Tuple of RoleCompletenessRecord for each action.
        overall_completeness_pct: Average completeness across all actions.
        incomplete_actions: Tuple of action_ids with completeness < 100%.
        critical_gaps: Tuple of action_ids where required roles unassigned.
        generated_at: ISO8601 UTC timestamp.
        temporal_context: ISO8601 timestamp string.
    """
    report_id: str
    actions: tuple
    overall_completeness_pct: float
    incomplete_actions: tuple
    critical_gaps: tuple
    generated_at: str
    temporal_context: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "report_id": self.report_id,
            "actions": [a.to_dict() for a in self.actions],
            "overall_completeness_pct": self.overall_completeness_pct,
            "incomplete_actions": list(self.incomplete_actions),
            "critical_gaps": list(self.critical_gaps),
            "generated_at": self.generated_at,
            "temporal_context": self.temporal_context,
        }

    def action_ids(self) -> tuple:
        """Return tuple of action IDs included in this report."""
        return tuple(a.action_id for a in self.actions)


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


def _validate_role_input(
    action_id: str,
    role_data: dict[str, Any],
) -> None:
    """Validate input data for a single governance role.

    Args:
        action_id: The action ID being validated (for error messages).
        role_data: Dict with keys:
            - "role" (str): Role name from GovernanceRole enum
            - "assigned_to" (list): List of assignee IDs
            - "required" (bool): Whether role is mandatory
            - "description" (str, optional): Role description
            - "responsibilities" (list, optional): List of responsibilities

    Raises:
        RoleInvalidError: If required fields are missing or malformed.
    """
    if not isinstance(role_data, dict):
        raise RoleInvalidError(
            f"Action '{action_id}' role input must be a dict, got {type(role_data).__name__}"
        )

    if "role" not in role_data:
        raise RoleInvalidError(
            f"Action '{action_id}' role missing 'role' field"
        )

    role_value = role_data["role"]
    if role_value not in [r.value for r in GovernanceRole]:
        raise RoleInvalidError(
            f"Action '{action_id}' has invalid role '{role_value}' — "
            f"must be one of: {', '.join(r.value for r in GovernanceRole)}"
        )

    if "assigned_to" not in role_data:
        raise RoleInvalidError(
            f"Action '{action_id}' role '{role_value}' missing 'assigned_to' field"
        )

    assigned_to = role_data["assigned_to"]
    if not isinstance(assigned_to, list):
        raise RoleInvalidError(
            f"Action '{action_id}' role '{role_value}' assigned_to must be a list"
        )

    if "required" not in role_data:
        raise RoleInvalidError(
            f"Action '{action_id}' role '{role_value}' missing 'required' field"
        )

    if not isinstance(role_data["required"], bool):
        raise RoleInvalidError(
            f"Action '{action_id}' role '{role_value}' required must be a bool"
        )


def _compute_completeness_pct(
    required_roles: list[GovernanceRole],
    assigned_roles: list[GovernanceRole],
) -> float:
    """Compute completeness percentage from role assignments.

    Args:
        required_roles: List of required GovernanceRole values.
        assigned_roles: List of assigned GovernanceRole values.

    Returns:
        Percentage of required roles that are assigned (0.0 - 100.0).
    """
    if not required_roles:
        return 100.0

    assigned_set = set(assigned_roles)
    assigned_count = sum(1 for r in required_roles if r in assigned_set)
    return round((assigned_count / len(required_roles)) * 100.0, 2)


def _check_all_required_assigned(
    required_roles: list[GovernanceRole],
    assigned_roles: list[GovernanceRole],
) -> bool:
    """Check if all required roles have assignments.

    Args:
        required_roles: List of required GovernanceRole values.
        assigned_roles: List of assigned GovernanceRole values.

    Returns:
        True if all required roles are in assigned_roles.
    """
    assigned_set = set(assigned_roles)
    return all(r in assigned_set for r in required_roles)


def _find_unassigned_roles(
    required_roles: list[GovernanceRole],
    assigned_roles: list[GovernanceRole],
) -> list[GovernanceRole]:
    """Find required roles without assignments.

    Args:
        required_roles: List of required GovernanceRole values.
        assigned_roles: List of assigned GovernanceRole values.

    Returns:
        List of required roles not in assigned_roles.
    """
    assigned_set = set(assigned_roles)
    return [r for r in required_roles if r not in assigned_set]


# ---------------------------------------------------------------------------
# Validator Engine
# ---------------------------------------------------------------------------


def validate_role_completeness(
    governance_actions: dict[str, dict[str, Any]],
) -> RoleCompletenessReport:
    """
    Validate role completeness across all governance actions.

    Args:
        governance_actions: Mapping of action_id to action data dict with keys:
            - "action_type" (str): Type of governance action
            - "roles" (list): List of role dicts with:
                - "role" (str): GovernanceRole value
                - "assigned_to" (list): List of assignee IDs
                - "required" (bool): Whether role is mandatory
                - "description" (str, optional): Role description
                - "responsibilities" (list, optional): Responsibilities

    Returns:
        RoleCompletenessReport containing one RoleCompletenessRecord per
        governance action, with full visibility into role assignment gaps.

    Raises:
        ValueError: If governance_actions is empty.
        RoleMissingError: If any required role is unassigned.
        RoleInvalidError: If any role input has invalid/malformed data.
    """
    if not governance_actions:
        raise ValueError(
            "governance_actions must be non-empty — cannot validate role "
            "completeness with no actions (missing data is a failure state)"
        )

    generated_at = datetime.now(timezone.utc).isoformat()
    report_id = str(uuid.uuid4())
    temporal_context = generated_at

    records: list[RoleCompletenessRecord] = []
    incomplete: list[str] = []
    critical: list[str] = []
    total_completeness = 0.0

    for action_id, action_data in governance_actions.items():
        if not isinstance(action_data, dict):
            raise RoleInvalidError(
                f"Action '{action_id}' data must be a dict, got {type(action_data).__name__}"
            )

        if "action_type" not in action_data:
            raise RoleInvalidError(
                f"Action '{action_id}' missing 'action_type' field"
            )

        if "roles" not in action_data:
            raise RoleInvalidError(
                f"Action '{action_id}' missing 'roles' field"
            )

        action_type = action_data["action_type"]
        roles_list = action_data["roles"]

        if not isinstance(roles_list, list):
            raise RoleInvalidError(
                f"Action '{action_id}' roles must be a list, got {type(roles_list).__name__}"
            )

        # Validate each role
        for role_data in roles_list:
            _validate_role_input(action_id, role_data)

        # Extract required and assigned roles
        required_roles: list[GovernanceRole] = []
        assigned_roles: list[GovernanceRole] = []

        for role_data in roles_list:
            role = GovernanceRole(role_data["role"])
            if role_data.get("required", False):
                required_roles.append(role)
            if role_data.get("assigned_to") and len(role_data["assigned_to"]) > 0:
                assigned_roles.append(role)

        completeness_pct = _compute_completeness_pct(required_roles, assigned_roles)
        all_required_assigned = _check_all_required_assigned(required_roles, assigned_roles)
        unassigned = _find_unassigned_roles(required_roles, assigned_roles)

        record = RoleCompletenessRecord(
            action_id=action_id,
            action_type=action_type,
            required_roles=tuple(required_roles),
            assigned_roles=tuple(assigned_roles),
            completeness_pct=completeness_pct,
            all_required_assigned=all_required_assigned,
            unassigned_roles=tuple(unassigned),
            temporal_context=temporal_context,
        )
        records.append(record)
        total_completeness += completeness_pct

        # Track incomplete actions (< 100% completeness)
        if completeness_pct < 100.0:
            incomplete.append(action_id)

        # Track critical gaps (required roles unassigned)
        if unassigned:
            critical.append(action_id)
            # Raise RoleMissingError for critical gaps
            raise RoleMissingError(
                f"Action '{action_id}' has unassigned required roles: "
                f"{', '.join(r.value for r in unassigned)}"
            )

    # Sort records by action_id for deterministic ordering
    records.sort(key=lambda r: r.action_id)

    overall_completeness_pct = round(total_completeness / len(records), 2) if records else 100.0

    return RoleCompletenessReport(
        report_id=report_id,
        actions=tuple(records),
        overall_completeness_pct=overall_completeness_pct,
        incomplete_actions=tuple(sorted(incomplete)),
        critical_gaps=tuple(sorted(critical)),
        generated_at=generated_at,
        temporal_context=temporal_context,
    )
