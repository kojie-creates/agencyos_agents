"""
runtime/api/status.py -- WQ-UNI-220

Status handler for GET /v1/submissions/{submission_id}/status.

Read-only operation; no ImmutableEventLog emission.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.api.auth import CallerContext
from src.protocols.runtime.api.errors import SubmissionNotFoundError


# ---------------------------------------------------------------------------
# Response dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ViolationsSummary:
    """Embedded summary of violations for a submission."""
    ucl_violation_count: int
    sod_violation_count: int
    art14_oversight_violation_count: int


@dataclass(frozen=True)
class StatusResponse:
    """
    Frozen response dataclass for status query.

    Fields:
        submission_id       -- UUID
        trace_id            -- OBEXGATE trace ID
        status              -- "SUBMITTED" | "EVALUATING" | "COMPLETED" | "HOLD"
        enforcement_decision -- "PASS" | "FAIL" | "HOLD" | "SHADOW_PASS" (only when COMPLETED)
        decision_hash       -- SHA-256 of decision inputs (replay-determinism anchor)
        decided_at          -- ISO8601 UTC (only when COMPLETED)
        violations_summary  -- embedded summary
    """
    submission_id: str
    trace_id: str
    status: str
    enforcement_decision: Optional[str] = None
    decision_hash: Optional[str] = None
    decided_at: Optional[str] = None
    violations_summary: Optional[ViolationsSummary] = None


# ---------------------------------------------------------------------------
# handle_status
# ---------------------------------------------------------------------------

def handle_status(
    ctx: CallerContext,
    submission_id: str,
    *,
    get_submission_fn=None,
) -> StatusResponse:
    """
    Handle GET /v1/submissions/{submission_id}/status.

    Args:
        ctx              -- CallerContext from auth middleware
        submission_id    -- the submission UUID
        get_submission_fn -- callable taking submission_id, returning dict or None
                            (defaults to internal mock store)

    Returns:
        StatusResponse

    Raises:
        SubmissionNotFoundError -- if submission not found
    """
    if get_submission_fn is None:
        from src.protocols.runtime.api.submissions import get_submission
        get_submission_fn = get_submission

    submission = get_submission_fn(submission_id)
    if submission is None:
        raise SubmissionNotFoundError(submission_id)

    # Verify org_id matches (callers can only query their own submissions)
    if submission.get("org_id") != ctx.org_id:
        raise SubmissionNotFoundError(submission_id)

    status = submission.get("status", "SUBMITTED")
    enforcement_decision = submission.get("enforcement_decision")

    # Build decision hash for COMPLETED status
    decision_hash = None
    decided_at = None
    violations_summary = None

    if status == "COMPLETED" and enforcement_decision:
        # Compute deterministic hash from decision inputs
        hash_input = (
            f"{submission_id}"
            f"{submission.get('schema_id', '')}"
            f"{enforcement_decision}"
        )
        decision_hash = hashlib.sha256(hash_input.encode()).hexdigest()
        decided_at = submission.get("decided_at")

        # Build violations summary (mock - would come from enforcement gate)
        violations_summary = ViolationsSummary(
            ucl_violation_count=submission.get("ucl_violation_count", 0),
            sod_violation_count=submission.get("sod_violation_count", 0),
            art14_oversight_violation_count=submission.get("art14_oversight_violation_count", 0),
        )

    return StatusResponse(
        submission_id=submission_id,
        trace_id=submission.get("trace_id", ""),
        status=status,
        enforcement_decision=enforcement_decision,
        decision_hash=decision_hash,
        decided_at=decided_at,
        violations_summary=violations_summary,
    )