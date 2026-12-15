"""
runtime/api/audit.py -- WQ-UNI-220

Audit log handler for GET /v1/audit-log.

Read-only operation with audit-only emission (api_audit_log_queried).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.api.auth import CallerContext
from src.protocols.runtime.state.immutable_event_log import EventRecord


# ---------------------------------------------------------------------------
# Response dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AuditLogResponse:
    """
    Frozen response dataclass for audit log query.

    Fields:
        events     -- list of EventRecord dicts
        total_count -- total number of events matching filter
        has_more   -- True if results were truncated
    """
    events: tuple[dict, ...]
    total_count: int
    has_more: bool


# ---------------------------------------------------------------------------
# handle_audit_log
# ---------------------------------------------------------------------------

def handle_audit_log(
    ctx: CallerContext,
    trace_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    event_type: Optional[str] = None,
    *,
    event_log=None,
    now_fn=None,
    region: str = "US",
    jurisdiction: str = "US",
) -> AuditLogResponse:
    """
    Handle GET /v1/audit-log.

    Args:
        ctx        -- CallerContext from auth middleware
        trace_id   -- optional; filter by trace
        start_date -- optional; ISO8601 UTC inclusive lower bound
        end_date   -- optional; ISO8601 UTC inclusive upper bound
        event_type  -- optional; filter by EventType value
        event_log   -- ImmutableEventLog instance (required)
        now_fn      -- callable returning ISO8601 timestamp (optional)

    Returns:
        AuditLogResponse
    """
    if event_log is None:
        raise ValueError("event_log is required for audit log queries")

    if now_fn is None:
        now_fn = lambda: datetime.now(timezone.utc).isoformat()

    # Query events from event log
    raw_events = event_log.get_events(
        trace_id=trace_id,
        org_id=ctx.org_id,
        start_date=start_date,
        end_date=end_date,
    )

    # Filter by event_type if provided
    if event_type:
        raw_events = [e for e in raw_events if e.event_type == event_type]

    # Convert to dicts for response (using asdict to handle frozen dataclass)
    from dataclasses import asdict
    events = tuple(asdict(e) for e in raw_events)
    total_count = len(events)
    has_more = False  # Would implement pagination in production

    # Emit audit event (read-only, but still audited per Invariant 4)
    event_log.append_event(
        trace_id=ctx.trace_id,
        turn_number=1,
        sequence=1,
        event_type="api_audit_log_queried",
        payload={
            "org_id": ctx.org_id,
            "queried_by": ctx.caller_key,
            "trace_id_filter": trace_id or "",
            "start_date": start_date or "",
            "end_date": end_date or "",
        },
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="public-api",
    )

    return AuditLogResponse(
        events=events,
        total_count=total_count,
        has_more=has_more,
    )