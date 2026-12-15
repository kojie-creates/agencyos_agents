"""
WQ-UNI-061 — Tool Boundary Enforcement Engine Schema.

Explicitly defines and enforces all system permissions and external tool access.

Design:
    - ToolPermission: Closed taxonomy enum — 6 permission types.
    - ToolDefinition: Frozen dataclass capturing tool permissions and resource access.
    - ToolAccessRecord: Frozen dataclass capturing per-access audit record.
    - ToolBoundaryReport: Aggregated report of tool access and violations.
    - ToolAccessDeniedError: Raised when access denied due to insufficient permissions.
    - ToolUndefinedError: Raised when accessing undefined tool.

Admissibility:
    - All outputs derived from validated inputs only.
    - Undefined tool access raises ToolUndefinedError — never silently skipped.
    - Outputs are deterministic: identical inputs produce identical outputs.
    - Temporal validity context included on every record.
    - All permission types explicitly enumerated in closed taxonomy.

Success Criteria:
    1. All tool permissions explicitly defined (ToolPermission enum)
    2. Tool access validated against defined permissions
    3. All boundary violations tracked and reported
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# ---------------------------------------------------------------------------
# ToolPermission — Closed taxonomy of tool permissions
# ---------------------------------------------------------------------------


class ToolPermission(str, Enum):
    """Closed taxonomy of tool permissions — cannot extend without WQ item.

    Maps authority levels to specific tool access capabilities.
    """
    READ = "read"           # Read-only access to resources
    WRITE = "write"         # Write/modify resources
    EXECUTE = "execute"     # Execute operations
    ADMIN = "admin"         # Administrative operations
    NETWORK = "network"     # External network access
    FILESYSTEM = "filesystem"  # File system access


TOOL_PERMISSIONS = frozenset(ToolPermission)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class ToolAccessDeniedError(PermissionError):
    """Raised when tool access is denied due to insufficient permissions.

    Never silently allow unauthorized access — permission violations are
    always a failure state per WQ-UNI-061 admissibility criteria.
    """
    def __init__(self, tool_id: str, actor_id: str, missing_permission: str):
        self.tool_id = tool_id
        self.actor_id = actor_id
        self.missing_permission = missing_permission
        super().__init__(
            f"Access denied: actor '{actor_id}' lacks permission '{missing_permission}' "
            f"for tool '{tool_id}'"
        )


class ToolUndefinedError(ValueError):
    """Raised when accessing an undefined tool.

    Never silently accept undefined tool access — all tools must be
    explicitly registered before use.
    """
    def __init__(self, tool_id: str):
        self.tool_id = tool_id
        super().__init__(
            f"Tool '{tool_id}' is not defined — all tools must be explicitly registered"
        )


# ---------------------------------------------------------------------------
# Data records
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ToolDefinition:
    """Definition of a tool with its permissions and resource access.

    Fields:
        tool_id: Unique identifier for the tool.
        tool_name: Human-readable name.
        required_permissions: Tuple of ToolPermission values needed to use this tool.
        allowed_resources: Tuple of resource patterns allowed for this tool.
        blocked_resources: Tuple of resource patterns explicitly blocked.
        audit_enabled: Whether invocations are logged for audit trail.
    """
    tool_id: str
    tool_name: str
    required_permissions: tuple
    allowed_resources: tuple
    blocked_resources: tuple
    audit_enabled: bool

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "tool_id": self.tool_id,
            "tool_name": self.tool_name,
            "required_permissions": [p.value for p in self.required_permissions],
            "allowed_resources": list(self.allowed_resources),
            "blocked_resources": list(self.blocked_resources),
            "audit_enabled": self.audit_enabled,
        }


@dataclass(frozen=True)
class ToolAccessRecord:
    """Audit record for a single tool access attempt.

    Fields:
        record_id: Unique identifier for this record.
        tool_id: The tool being accessed.
        actor_id: Who invoked the tool.
        action: What action was requested.
        permissions_checked: Tuple of permission strings that were validated.
        access_granted: True if access was allowed.
        denial_reason: Reason for denial (None if granted).
        temporal_context: ISO8601 timestamp of access attempt.
    """
    record_id: str
    tool_id: str
    actor_id: str
    action: str
    permissions_checked: tuple
    access_granted: bool
    denial_reason: str
    temporal_context: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "record_id": self.record_id,
            "tool_id": self.tool_id,
            "actor_id": self.actor_id,
            "action": self.action,
            "permissions_checked": list(self.permissions_checked),
            "access_granted": self.access_granted,
            "denial_reason": self.denial_reason,
            "temporal_context": self.temporal_context,
        }


@dataclass(frozen=True)
class ToolBoundaryReport:
    """Aggregated report of tool access and boundary violations.

    Fields:
        report_id: Unique identifier for this report.
        tool_id: The tool this report covers.
        access_records: Tuple of ToolAccessRecord included in report.
        violations: Tuple of violation descriptions.
        total_requests: Total number of access requests.
        granted_count: Number of requests granted.
        denied_count: Number of requests denied.
        generated_at: ISO8601 UTC timestamp.
        temporal_context: ISO8601 timestamp string.
    """
    report_id: str
    tool_id: str
    access_records: tuple
    violations: tuple
    total_requests: int
    granted_count: int
    denied_count: int
    generated_at: str
    temporal_context: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "report_id": self.report_id,
            "tool_id": self.tool_id,
            "access_records": [r.to_dict() for r in self.access_records],
            "violations": list(self.violations),
            "total_requests": self.total_requests,
            "granted_count": self.granted_count,
            "denied_count": self.denied_count,
            "generated_at": self.generated_at,
            "temporal_context": self.temporal_context,
        }

    def record_ids(self) -> tuple:
        """Return tuple of record IDs included in this report."""
        return tuple(r.record_id for r in self.access_records)
