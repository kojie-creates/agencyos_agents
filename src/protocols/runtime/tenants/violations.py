"""
Cross-Tenant Isolation Violation Payload — WQ-UNI-216

Typed failure emitted whenever a cross-tenant operation is attempted and blocked.
This is the canonical payload for CROSS_TENANT_ISOLATION_VIOLATION events.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


# ---------------------------------------------------------------------------
# Typed failure constant
# ---------------------------------------------------------------------------

#: Canonical typed failure name for cross-tenant isolation violations.
CROSS_TENANT_ISOLATION_VIOLATION: str = "cross_tenant_isolation_violation"


# ---------------------------------------------------------------------------
# Enforcement point enumeration
# ---------------------------------------------------------------------------

class EnforcementPoint(str, Enum):
    """
    The layer at which a cross-tenant violation was detected and blocked.

    Values:
        query_layer        — Database query layer (missing org_id filter)
        application_layer  — Service/API entry point (org_id mismatch)
        event_layer        — ImmutableEventLog event emission layer
    """

    QUERY_LAYER = "query_layer"
    APPLICATION_LAYER = "application_layer"
    EVENT_LAYER = "event_layer"


# ---------------------------------------------------------------------------
# Operation type enumeration
# ---------------------------------------------------------------------------

class OperationType(str, Enum):
    """
    The type of operation that was attempted across tenant boundary.

    Values:
        read     — Read attempt for resource in different org
        write    — Write attempt to resource in different org
        delete   — Delete attempt on resource in different org
        deliver  — Delivery attempt to endpoint belonging to different org
        evaluate — Role/exception evaluation with mismatched org context
    """

    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    DELIVER = "deliver"
    EVALUATE = "evaluate"


# ---------------------------------------------------------------------------
# Resource type enumeration
# ---------------------------------------------------------------------------

class ResourceType(str, Enum):
    """
    The type of resource on which the cross-tenant operation was attempted.

    Values:
        evidence      — Evidence records
        session       — EVF intake sessions
        exception     — Exception grants and registry entries
        report        — Scheduled reports
        transport     — Egress transport configurations
        role_binding  — Actor-to-role bindings
        control_binding — Per-tenant control-to-workflow assignments
        audit_log     — ImmutableEventLog records
    """

    EVIDENCE = "evidence"
    SESSION = "session"
    EXCEPTION = "exception"
    REPORT = "report"
    TRANSPORT = "transport"
    ROLE_BINDING = "role_binding"
    CONTROL_BINDING = "control_binding"
    AUDIT_LOG = "audit_log"


# ---------------------------------------------------------------------------
# Violation payload
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CrossTenantIsolationViolation:
    """
    Payload emitted when a cross-tenant operation is attempted and blocked.

    Per architect design §7.3:

    Fields:
        violation_id       — Stable UUID for this violation event
        detected_at        — ISO8601 UTC timestamp
        requestor_org_id  — org_id of the requesting actor
        target_org_id     — org_id of the target resource (may be None if non-existent)
        operation_type    — "read" | "write" | "delete" | "deliver" | "evaluate"
        resource_type     — Type of resource attempted
        resource_id       — Identifier of the target resource
        enforcement_point — Code location where violation was detected:
                            "query_layer" | "application_layer" | "event_layer"
        blocked           — Always True; presence of this record means operation was blocked
        trace_id          — Causal trace identifier
        turn_number       — Turn number from causal trace
        sequence          — Sequence number from causal trace
    """

    violation_id: str
    detected_at: str
    requestor_org_id: str
    target_org_id: str | None
    operation_type: str  # Literal[OperationType]
    resource_type: str  # Literal[ResourceType]
    resource_id: str
    enforcement_point: str  # Literal[EnforcementPoint]
    blocked: bool = field(default=True, compare=False)
    trace_id: str = ""
    turn_number: int = 0
    sequence: int = 0

    def to_payload(self) -> dict:
        """Return a dict representation suitable for ImmutableEventLog payload."""
        return {
            "violation_id": self.violation_id,
            "detected_at": self.detected_at,
            "requestor_org_id": self.requestor_org_id,
            "target_org_id": self.target_org_id,
            "operation_type": self.operation_type,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "enforcement_point": self.enforcement_point,
            "blocked": self.blocked,
            "trace_id": self.trace_id,
            "turn_number": self.turn_number,
            "sequence": self.sequence,
        }

    @classmethod
    def from_payload(cls, payload: dict) -> "CrossTenantIsolationViolation":
        """Reconstruct from a payload dict (e.g. from ImmutableEventLog)."""
        return cls(
            violation_id=payload["violation_id"],
            detected_at=payload["detected_at"],
            requestor_org_id=payload["requestor_org_id"],
            target_org_id=payload.get("target_org_id"),
            operation_type=payload["operation_type"],
            resource_type=payload["resource_type"],
            resource_id=payload["resource_id"],
            enforcement_point=payload["enforcement_point"],
            blocked=payload.get("blocked", True),
            trace_id=payload.get("trace_id", ""),
            turn_number=payload.get("turn_number", 0),
            sequence=payload.get("sequence", 0),
        )


# ---------------------------------------------------------------------------
# Tenant resolution error
# ---------------------------------------------------------------------------

class TenantResolutionError(RuntimeError):
    """
    Raised when tenant identity cannot be resolved from the execution context.

    Per Invariant 5: TenantResolver is the single resolution path. If it cannot
    resolve org_id, this error is raised rather than falling back to a parallel
    resolver or default value.
    """

    def __init__(self, message: str, context_type: str | None = None):
        super().__init__(message)
        self.context_type = context_type