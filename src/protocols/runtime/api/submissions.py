"""
runtime/api/submissions.py -- WQ-UNI-220

Submission handler for POST /v1/submissions.

Emits api_submission_received to ImmutableEventLog before returning 200.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.api.auth import CallerContext
from src.protocols.runtime.api.errors import ValidationError


# ---------------------------------------------------------------------------
# Request/Response dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SubmissionRequest:
    """
    Frozen request dataclass for submission.

    Fields:
        system_id      -- candidate's system identifier (required)
        schema_id      -- EVF schema to evaluate against (required)
        field_values   -- submitted field data (required)
        evidence_refs  -- references to external evidence (optional)
        trace_id       -- caller-supplied trace ID (optional)
        submitter_id   -- user ID of human submitter (optional)
        submitter_role -- role context for audit (optional)
    """
    system_id: str
    schema_id: str
    field_values: dict
    evidence_refs: Optional[dict] = None
    trace_id: Optional[str] = None
    submitter_id: Optional[str] = None
    submitter_role: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict) -> SubmissionRequest:
        """Parse from dict, allowing unknown fields (backwards compatibility)."""
        missing = []
        if not data.get("system_id"):
            missing.append("system_id")
        if not data.get("schema_id"):
            missing.append("schema_id")
        if not data.get("field_values"):
            missing.append("field_values")

        if missing:
            raise ValidationError(
                code="ERR_VALIDATION_MISSING_FIELD",
                message=f"Missing required field(s): {', '.join(missing)}",
            )

        return cls(
            system_id=data["system_id"],
            schema_id=data["schema_id"],
            field_values=data["field_values"],
            evidence_refs=data.get("evidence_refs"),
            trace_id=data.get("trace_id"),
            submitter_id=data.get("submitter_id"),
            submitter_role=data.get("submitter_role"),
        )


@dataclass(frozen=True)
class SubmissionResponse:
    """
    Frozen response dataclass for submission.

    Fields:
        submission_id      -- UUID; OBEXGATE's canonical submission ID
        trace_id           -- OBEXGATE trace ID for this evaluation
        status            -- "SUBMITTED" | "EVALUATING" | "COMPLETED"
        enforcement_decision -- "PASS" | "FAIL" | "HOLD" | "SHADOW_PASS" (only when COMPLETED)
        submitted_at      -- ISO8601 UTC
    """
    submission_id: str
    trace_id: str
    status: str
    enforcement_decision: Optional[str] = None
    submitted_at: str = ""


# ---------------------------------------------------------------------------
# In-memory submission store (mock; replace with real enforcement gate in production)
# ---------------------------------------------------------------------------

_SUBMISSIONS: dict[str, dict] = {}


def store_submission(submission_id: str, data: dict) -> None:
    """Store submission data for later status query."""
    _SUBMISSIONS[submission_id] = data


def get_submission(submission_id: str) -> Optional[dict]:
    """Retrieve submission data."""
    return _SUBMISSIONS.get(submission_id)


def clear_submissions() -> None:
    """Clear all submissions. For testing only."""
    _SUBMISSIONS.clear()


# ---------------------------------------------------------------------------
# handle_submit
# ---------------------------------------------------------------------------

def handle_submit(
    ctx: CallerContext,
    body: SubmissionRequest,
    *,
    event_log=None,
    now_fn=None,
    trace_id_fn=None,
    region: str = "US",
    jurisdiction: str = "US",
) -> SubmissionResponse:
    """
    Handle POST /v1/submissions.

    Args:
        ctx         -- CallerContext from auth middleware
        body        -- SubmissionRequest parsed from request body
        event_log   -- ImmutableEventLog instance (optional; emits event if provided)
        now_fn      -- callable returning ISO8601 timestamp (optional)
        trace_id_fn -- callable returning trace_id string (optional)

    Returns:
        SubmissionResponse

    Emits:
        api_submission_received event to event_log before returning
    """
    if now_fn is None:
        now_fn = lambda: datetime.now(timezone.utc).isoformat()

    if trace_id_fn is None:
        trace_id_fn = lambda: secrets.token_hex(16)

    submission_id = str(uuid.uuid4())
    trace_id = body.trace_id or trace_id_fn()
    submitted_at = now_fn()

    # Build response
    response = SubmissionResponse(
        submission_id=submission_id,
        trace_id=trace_id,
        status="SUBMITTED",
        submitted_at=submitted_at,
    )

    # Store for later status query
    store_submission(submission_id, {
        "submission_id": submission_id,
        "trace_id": trace_id,
        "status": "SUBMITTED",
        "enforcement_decision": None,
        "submitted_at": submitted_at,
        "org_id": ctx.org_id,
        "system_id": body.system_id,
        "schema_id": body.schema_id,
        "submitter_id": body.submitter_id,
        "submitter_role": body.submitter_role,
    })

    # Emit to event log before returning (Invariant 4)
    if event_log is not None:
        event_log.append_event(
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
            event_type="api_submission_received",
            payload={
                "submission_id": submission_id,
                "trace_id": trace_id,
                "org_id": ctx.org_id,
                "system_id": body.system_id,
                "schema_id": body.schema_id,
                "submitter_id": body.submitter_id or "",
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="public-api",
        )

    return response