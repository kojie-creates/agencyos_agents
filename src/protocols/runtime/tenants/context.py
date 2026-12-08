"""
Tenant Context Carrier — WQ-UNI-216

Execution context carrier that threads org_id through a request lifecycle.
TenantContext is the ambient context object used by TenantResolver to extract
the current org_id for a given execution scope.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


# ---------------------------------------------------------------------------
# Context type enumeration
# ---------------------------------------------------------------------------

class ContextType(str, Enum):
    """
    The type of execution context from which org_id is being resolved.

    Values:
        api_key       — API key metadata carries org_id
        session       — Authenticated session carries org_id
        scheduled_job — Scheduled job configuration carries org_id
    """

    API_KEY = "api_key"
    SESSION = "session"
    SCHEDULED_JOB = "scheduled_job"


# ---------------------------------------------------------------------------
# Tenant context
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TenantContext:
    """
    Immutable execution context carrier for tenant-scoped operations.

    Carries the org_id and context metadata for the current execution scope.
    Thread-safe: the dataclass is frozen, so the instance can be safely
    passed across async boundaries without mutation.

    Attributes:
        org_id         — The resolved org_id for this context (required)
        context_type   — How the org_id was established (api_key, session, scheduled_job)
        context_id     — Identifier of the context source (session_id, api_key_id, job_id)
        trace_id       — Causal trace identifier (optional)
        turn_number    — Turn number from causal trace (optional)
        sequence       — Sequence number from causal trace (optional)
        region         — Data region for this tenant (optional, e.g. "EU", "US")
        jurisdiction   — Legal jurisdiction (optional, e.g. "EU", "US-CA", "UK")

    Raises:
        ValueError if org_id is None or empty at construction time (per Invariant 1).

    Example:
        >>> ctx = TenantContext(
        ...     org_id="org_acme_corp",
        ...     context_type=ContextType.SESSION,
        ...     context_id="sess_abc123",
        ... )
        >>> ctx.org_id
        'org_acme_corp'
    """

    org_id: str
    context_type: ContextType
    context_id: str
    trace_id: str = ""
    turn_number: int = 0
    sequence: int = 0
    region: str = ""
    jurisdiction: str = ""
    _validated: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        """Validate org_id is present (per Invariant 1: Null is a construction failure)."""
        if not self.org_id:
            raise ValueError(
                "TenantContext construction failed: org_id is required and must not be empty. "
                "No default or anonymous org_id is permitted (per WQ-UNI-216 §3.1)."
            )

    def with_trace(self, trace_id: str, turn_number: int = 0, sequence: int = 0) -> "TenantContext":
        """
        Return a new TenantContext with causal trace fields populated.

        Returns a new instance (TenantContext is frozen/immutable).
        """
        return TenantContext(
            org_id=self.org_id,
            context_type=self.context_type,
            context_id=self.context_id,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            region=self.region,
            jurisdiction=self.jurisdiction,
        )

    def with_region(self, region: str, jurisdiction: str) -> "TenantContext":
        """
        Return a new TenantContext with region/jurisdiction populated.

        Returns a new instance (TenantContext is frozen/immutable).
        """
        return TenantContext(
            org_id=self.org_id,
            context_type=self.context_type,
            context_id=self.context_id,
            trace_id=self.trace_id,
            turn_number=self.turn_number,
            sequence=self.sequence,
            region=region,
            jurisdiction=jurisdiction,
        )


# ---------------------------------------------------------------------------
# Empty context sentinel
# ---------------------------------------------------------------------------

#: Sentinel indicating no TenantContext is active in the current execution scope.
_NO_CONTEXT = object()