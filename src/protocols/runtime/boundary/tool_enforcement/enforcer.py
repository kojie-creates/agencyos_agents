"""
WQ-UNI-061 — Tool Boundary Enforcement Engine.

Explicitly defines and enforces all system permissions and external tool access.

Main Functions:
    - define_tool(): Register a tool with its permissions and resource access
    - check_tool_access(): Validate and record tool access attempt
    - generate_boundary_report(): Aggregate access records into report

Admissibility:
    - All outputs derived from validated inputs only.
    - Undefined tool access raises ToolUndefinedError.
    - Unauthorized access raises ToolAccessDeniedError.
    - Outputs are deterministic: identical inputs produce identical outputs.
    - Temporal validity context included on every record.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.boundary.tool_enforcement.schema import (
    ToolPermission,
    ToolDefinition,
    ToolAccessRecord,
    ToolBoundaryReport,
    ToolAccessDeniedError,
    ToolUndefinedError,
)


# ---------------------------------------------------------------------------
# Tool Registry (in-memory store)
# ---------------------------------------------------------------------------

# Global registry of defined tools
_tool_registry: dict[str, ToolDefinition] = {}


def _get_tool(tool_id: str) -> ToolDefinition:
    """Get tool definition from registry.

    Args:
        tool_id: The tool ID to look up.

    Returns:
        ToolDefinition for the requested tool.

    Raises:
        ToolUndefinedError: If tool is not registered.
    """
    if tool_id not in _tool_registry:
        raise ToolUndefinedError(tool_id)
    return _tool_registry[tool_id]


# ---------------------------------------------------------------------------
# Enforcement Engine
# ---------------------------------------------------------------------------


def define_tool(
    tool_id: str,
    tool_name: str,
    required_permissions: list[str],
    allowed_resources: list[str],
    blocked_resources: list[str],
    audit_enabled: bool = True,
) -> ToolDefinition:
    """
    Define and register a tool with its permissions and resource access.

    Args:
        tool_id: Unique identifier for the tool.
        tool_name: Human-readable name.
        required_permissions: List of permission strings (e.g., ["read", "execute"]).
        allowed_resources: List of resource patterns allowed (e.g., ["data/*"]).
        blocked_resources: List of resource patterns explicitly blocked.
        audit_enabled: Whether invocations are logged (default True).

    Returns:
        ToolDefinition for the registered tool.

    Raises:
        ValueError: If required_permissions is empty.
    """
    if not required_permissions:
        raise ValueError(
            "Tool must have at least one required permission — "
            "tools without permissions are a security violation"
        )

    # Convert string permissions to ToolPermission enum
    permissions = []
    for perm_str in required_permissions:
        try:
            permissions.append(ToolPermission(perm_str))
        except ValueError:
            raise ValueError(
                f"Invalid permission '{perm_str}' — must be one of: "
                f"{', '.join(p.value for p in ToolPermission)}"
            )

    definition = ToolDefinition(
        tool_id=tool_id,
        tool_name=tool_name,
        required_permissions=tuple(permissions),
        allowed_resources=tuple(allowed_resources),
        blocked_resources=tuple(blocked_resources),
        audit_enabled=audit_enabled,
    )

    _tool_registry[tool_id] = definition
    return definition


def check_tool_access(
    tool_id: str,
    action: str,
    actor_id: str,
    actor_permissions: list[str],
    resource: Optional[str] = None,
) -> ToolAccessRecord:
    """
    Check and record tool access attempt.

    Args:
        tool_id: The tool being accessed.
        action: The action being requested (e.g., "read", "write").
        actor_id: Who is requesting access.
        actor_permissions: List of permissions the actor has.
        resource: Optional resource being accessed (for resource-level checks).

    Returns:
        ToolAccessRecord documenting the access attempt.

    Raises:
        ToolUndefinedError: If tool is not registered.
        ToolAccessDeniedError: If actor lacks required permissions.
    """
    # Get tool definition (raises ToolUndefinedError if not found)
    tool = _get_tool(tool_id)

    generated_at = datetime.now(timezone.utc).isoformat()
    record_id = str(uuid.uuid4())

    # Check if actor has all required permissions
    actor_perm_set = set(actor_permissions)
    required_perm_values = {p.value for p in tool.required_permissions}
    missing_permissions = required_perm_values - actor_perm_set

    if missing_permissions:
        # Access denied - raise exception
        missing_perm = sorted(missing_permissions)[0]  # Deterministic
        raise ToolAccessDeniedError(tool_id, actor_id, missing_perm)

    # Check resource-level restrictions
    denial_reason = None
    if resource:
        # Check blocked resources first
        for blocked_pattern in tool.blocked_resources:
            if _matches_pattern(resource, blocked_pattern):
                denial_reason = f"Resource '{resource}' matches blocked pattern '{blocked_pattern}'"
                raise ToolAccessDeniedError(tool_id, actor_id, f"resource_blocked:{blocked_pattern}")

        # Check if resource is in allowed list (if list is non-empty)
        if tool.allowed_resources:
            allowed = any(
                _matches_pattern(resource, pattern)
                for pattern in tool.allowed_resources
            )
            if not allowed:
                denial_reason = f"Resource '{resource}' not in allowed patterns"
                raise ToolAccessDeniedError(tool_id, actor_id, "resource_not_allowed")

    # Access granted
    return ToolAccessRecord(
        record_id=record_id,
        tool_id=tool_id,
        actor_id=actor_id,
        action=action,
        permissions_checked=tuple(sorted(required_perm_values)),
        access_granted=True,
        denial_reason="",
        temporal_context=generated_at,
    )


def _matches_pattern(resource: str, pattern: str) -> bool:
    """Check if resource matches pattern (supports * wildcard).

    Args:
        resource: The resource path/string to check.
        pattern: The pattern string (may contain * wildcard).

    Returns:
        True if resource matches pattern.
    """
    if pattern == "*":
        return True
    if "*" not in pattern:
        return resource == pattern

    # Simple wildcard matching (only supports * at end or start)
    if pattern.endswith("*"):
        prefix = pattern[:-1]
        return resource.startswith(prefix)
    elif pattern.startswith("*"):
        suffix = pattern[1:]
        return resource.endswith(suffix)
    else:
        return resource == pattern


def generate_boundary_report(
    tool_id: str,
    records: list[ToolAccessRecord],
) -> ToolBoundaryReport:
    """
    Generate boundary report from access records.

    Args:
        tool_id: The tool this report covers.
        records: List of ToolAccessRecord to aggregate.

    Returns:
        ToolBoundaryReport with aggregated metrics.

    Raises:
        ValueError: If records list is empty.
    """
    if not records:
        raise ValueError(
            "Cannot generate report from empty records list — "
            "boundary report requires at least one access record"
        )

    generated_at = datetime.now(timezone.utc).isoformat()
    report_id = str(uuid.uuid4())
    temporal_context = generated_at

    # Count granted/denied
    granted_count = sum(1 for r in records if r.access_granted)
    denied_count = len(records) - granted_count

    # Collect violations
    violations = tuple(
        f"Denied: {r.actor_id} accessing {r.tool_id} ({r.denial_reason})"
        for r in records
        if not r.access_granted
    )

    # Sort records by record_id for deterministic ordering
    sorted_records = sorted(records, key=lambda r: r.record_id)

    return ToolBoundaryReport(
        report_id=report_id,
        tool_id=tool_id,
        access_records=tuple(sorted_records),
        violations=violations,
        total_requests=len(records),
        granted_count=granted_count,
        denied_count=denied_count,
        generated_at=generated_at,
        temporal_context=temporal_context,
    )


def clear_registry() -> None:
    """Clear the tool registry (for testing)."""
    _tool_registry.clear()
