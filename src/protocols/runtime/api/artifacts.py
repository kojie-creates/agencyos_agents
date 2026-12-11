"""
runtime/api/artifacts.py -- WQ-UNI-220

Artifacts handler for GET /v1/artifacts/export.

Emits api_artifacts_exported to ImmutableEventLog before returning artifact.
"""

from __future__ import annotations

import base64
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.api.auth import CallerContext
from src.protocols.runtime.api.errors import (
    SubmissionNotFoundError,
    ValidationError,
)


# ---------------------------------------------------------------------------
# Response dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ArtifactResponse:
    """
    Frozen response dataclass for artifact export.

    Fields:
        artifact_id   -- UUID
        artifact_type -- "audit_trail" | "evidence_package" | "compliance_report"
        format        -- "json" | "pdf"
        generated_at  -- ISO8601 UTC
        content       -- base64-encoded PDF or JSON dict
    """
    artifact_id: str
    artifact_type: str
    format: str
    generated_at: str
    content: str


# ---------------------------------------------------------------------------
# handle_export
# ---------------------------------------------------------------------------

def handle_export(
    ctx: CallerContext,
    type: str,
    submission_id: Optional[str] = None,
    format: str = "json",
    *,
    event_log=None,
    now_fn=None,
    get_submission_fn=None,
    trace_id_fn=None,
    region: str = "US",
    jurisdiction: str = "US",
) -> ArtifactResponse:
    """
    Handle GET /v1/artifacts/export.

    Args:
        ctx               -- CallerContext from auth middleware
        type              -- artifact type: "audit_trail" | "evidence_package" | "compliance_report"
        submission_id     -- required for "evidence_package"
        format            -- "json" | "pdf" (default "json")
        event_log         -- ImmutableEventLog instance (optional)
        now_fn            -- callable returning ISO8601 timestamp (optional)
        get_submission_fn -- callable taking submission_id, returning dict or None
        trace_id_fn       -- callable returning trace_id string (optional)

    Returns:
        ArtifactResponse

    Raises:
        ValidationError -- if type is invalid or submission_id missing for evidence_package
        SubmissionNotFoundError -- if submission not found
    """
    valid_types = {"audit_trail", "evidence_package", "compliance_report"}
    if type not in valid_types:
        raise ValidationError(
            code="ERR_VALIDATION_INVALID_ARTIFACT_TYPE",
            message=f"Invalid artifact type: {type}. Must be one of: {', '.join(valid_types)}",
        )

    if type == "evidence_package" and not submission_id:
        raise ValidationError(
            code="ERR_VALIDATION_MISSING_FIELD",
            message="submission_id is required for evidence_package artifact type",
        )

    if now_fn is None:
        now_fn = lambda: datetime.now(timezone.utc).isoformat()

    if trace_id_fn is None:
        trace_id_fn = lambda: str(uuid.uuid4())

    if get_submission_fn is None:
        from src.protocols.runtime.api.submissions import get_submission
        get_submission_fn = get_submission

    # Verify submission exists for evidence_package
    if submission_id:
        submission = get_submission_fn(submission_id)
        if submission is None:
            raise SubmissionNotFoundError(submission_id)
        if submission.get("org_id") != ctx.org_id:
            raise SubmissionNotFoundError(submission_id)

    artifact_id = str(uuid.uuid4())
    generated_at = now_fn()

    # Build content based on type
    if type == "audit_trail":
        # For audit_trail, we would replay events from event_log.
        # In this mock, we return a placeholder.
        content_dict = {
            "artifact_type": "audit_trail",
            "org_id": ctx.org_id,
            "generated_at": generated_at,
            "events": [],
        }
    elif type == "evidence_package":
        content_dict = {
            "artifact_type": "evidence_package",
            "submission_id": submission_id,
            "org_id": ctx.org_id,
            "generated_at": generated_at,
            "evidence_refs": submission.get("evidence_refs", []) if submission_id else [],
        }
    else:  # compliance_report
        content_dict = {
            "artifact_type": "compliance_report",
            "org_id": ctx.org_id,
            "generated_at": generated_at,
            "period": "N/A",  # Would be derived from request params in production
        }

    # Encode content
    if format == "pdf":
        # For PDF, we would convert JSON to PDF format.
        # In this mock, we base64-encode the JSON.
        content = base64.b64encode(
            json.dumps(content_dict, ensure_ascii=False).encode("utf-8")
        ).decode("ascii")
    else:
        content = json.dumps(content_dict, ensure_ascii=False)

    response = ArtifactResponse(
        artifact_id=artifact_id,
        artifact_type=type,
        format=format,
        generated_at=generated_at,
        content=content,
    )

    # Emit to event log before returning (Invariant 4)
    if event_log is not None:
        event_log.append_event(
            trace_id=ctx.trace_id,
            turn_number=1,
            sequence=1,
            event_type="api_artifacts_exported",
            payload={
                "artifact_id": artifact_id,
                "artifact_type": type,
                "org_id": ctx.org_id,
                "exported_by": ctx.caller_key,
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="public-api",
        )

    return response