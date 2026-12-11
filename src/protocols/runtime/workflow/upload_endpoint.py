"""
Workflow backend upload endpoint handler -- WQ-UNI-3010.

Wires parse_workflow_pdf into the 3030 storage/audit/rate-limit primitives.
Caller (dashboard server.py or a FastAPI shim) supplies:
  - file_bytes (already size-capped at 10MB)
  - org_id + actor_user_id from auth
  - Injected R2 client, bucket, audit emitter, rate limiter

Returns a WorkflowUploadResult dict; the HTTP caller maps this to a response.

Uses subsystem="workflow" throughout for:
  - R2 key prefix (workflow-uploads/{org_id}/{session_id}/{sha256}.pdf)
  - Audit event types (workflow_upload.received, workflow_upload.parsed)
  - Rate-limit bucket (workflow, org_id) with 20/24h sliding window
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from src.protocols.runtime.compliance.admissibility import pipeline_adapter, witness_keys
from src.protocols.runtime.compliance.admissibility.deprecation import get_deprecation_headers
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog
from src.protocols.runtime.workflow.upload_parser import parse_workflow_pdf, WorkflowParseResult
from src.protocols.runtime.storage.uploads.primitives import put_object
from src.protocols.runtime.storage.uploads.audit import UploadEventKind, emit_upload_event
from src.protocols.runtime.storage.uploads.rate_limit import RateLimitExceeded, check_and_record
from src.protocols.runtime.storage.uploads.retention import RetentionPolicy, register_retention_policy
from src.protocols.runtime.storage.uploads.sanitizer import (
    CorruptPdfError,
    EncryptedPdfError,
    NotPdfError,
    SanitizeError,
    sanitize_pdf,
)

# Status sentinels.
STATUS_OK: str = "ok"
STATUS_BAD_REQUEST: str = "bad_request"          # 400
STATUS_UNAUTHORIZED: str = "unauthorized"        # 401
STATUS_PAYLOAD_TOO_LARGE: str = "too_large"      # 413
STATUS_RATE_LIMITED: str = "rate_limited"        # 429
STATUS_SERVER_ERROR: str = "server_error"        # 500


@dataclass(frozen=True)
class WorkflowUploadResult:
    """Result from handle_workflow_upload."""

    status: str
    http_status: int
    body: dict
    events: list = field(default_factory=list)
    deprecation_headers: dict = field(default_factory=dict)


def _err(status: str, http_status: int, message: str, **extras: Any) -> WorkflowUploadResult:
    body = {"error": message}
    if extras:
        body.update(extras)
    return WorkflowUploadResult(status=status, http_status=http_status, body=body)


# Rate limit: 20 uploads per org per 24h (matches WQ-UNI-3009).
_WORKFLOW_UPLOAD_LIMIT = 20
_WORKFLOW_UPLOAD_WINDOW_SECONDS = 86400


def handle_workflow_upload(
    *,
    file_bytes: bytes,
    org_id: str,
    actor_user_id: str,
) -> WorkflowUploadResult:
    """
    Execute the upload pipeline for a single workflow PDF.

    Uses 3030 primitives with default R2 client (bucket resolved from env).

    Parameters
    ----------
    file_bytes:
        Raw PDF bytes (must be <=10MB -- caller caps before calling).
    org_id:
        Tenant identifier from authenticated session (never from client body).
    actor_user_id:
        User identifier for audit trail.

    Returns
    -------
    WorkflowUploadResult with status, http_status, body, and emitted events.
    """
    # 1. Auth guard.
    if not org_id:
        return _err(STATUS_UNAUTHORIZED, 401, "authentication required")

    # 2. Rate-limit check.
    try:
        check_and_record(
            subsystem="workflow",
            org_id=org_id,
            limit=_WORKFLOW_UPLOAD_LIMIT,
            window_seconds=_WORKFLOW_UPLOAD_WINDOW_SECONDS,
        )
    except RateLimitExceeded:
        return _err(
            STATUS_RATE_LIMITED, 429,
            "upload limit reached (20 per 24 hours); try again later",
        )

    # 3. Magic-byte sniff.
    if not file_bytes.startswith(b"%PDF-"):
        return _err(STATUS_BAD_REQUEST, 400, "only PDF files are supported")

    # 4. Sanitize via 3030.
    try:
        result = sanitize_pdf(file_bytes)
        clean_bytes = result.sanitized_bytes
    except (EncryptedPdfError, NotPdfError, CorruptPdfError, SanitizeError) as exc:
        if isinstance(exc, EncryptedPdfError):
            msg = "password-protected PDFs are not supported; please remove the password and re-upload"
        elif isinstance(exc, NotPdfError):  # pragma: no cover — caught by magic-byte sniff before sanitize
            msg = "only PDF files are supported"
        else:  # pragma: no cover — sanitizer never raises CorruptPdfError/SanitizeError directly
            msg = "this file appears corrupt"
        return _err(STATUS_BAD_REQUEST, 400, msg)

    # 5. Mint correlation ids.
    session_id = uuid.uuid4().hex
    sha256_hash = hashlib.sha256(clean_bytes).hexdigest()

    # 6. R2 put (AES-256 SSE per 3030 convention).
    try:
        put_result = put_object(
            subsystem="workflow",
            org_id=org_id,
            session_id=session_id,
            file_bytes=clean_bytes,
            content_type="application/pdf",
        )
    except Exception:
        return _err(STATUS_SERVER_ERROR, 500, "server error")

    object_key = put_result.object_key

    # 7. Emit workflow_upload.received.
    emit_upload_event(
        subsystem="workflow",
        kind=UploadEventKind.received,
        org_id=org_id,
        payload={
            "actor_user_id": actor_user_id,
            "file_sha256": sha256_hash,
            "file_size_bytes": len(clean_bytes),
            "mime_sniffed": "application/pdf",
            "session_id": session_id,
        },
    )

    # 8. Parse via workflow parser.
    parse_result = parse_workflow_pdf(clean_bytes)

    # 9. Emit workflow_upload.parsed.
    fields_extracted_count = _count_extracted(parse_result)
    emit_upload_event(
        subsystem="workflow",
        kind=UploadEventKind.parsed,
        org_id=org_id,
        payload={
            "upload_id": object_key,
            "parse_status": parse_result.confidence,
            "fields_extracted_count": fields_extracted_count,
            "fields_unmapped_count": len(parse_result.unmapped_fields),
            "parse_error": parse_result.parse_error,
        },
    )

    # 9.5 Admissibility evaluation (non-blocking; SEC-009 retro-fit).
    #     Always-deny pending WQ-SEC-008 + WQ-SEC-011.
    #     Verdict written to ledger with subsystem="workflow".
    try:
        verdict_obj = pipeline_adapter.evaluate(
            action_type="workflow_upload",
            calling_system_id=org_id,
        )
        verdict_payload = {
            "action_hash": witness_keys.payload_hash(
                json.dumps({"upload_id": object_key, "session_id": session_id}).encode("utf-8")
            ),
            "admissibility_verdict": verdict_obj.verdict,
            "sampling_rate_applied": "1.0000",
            "signed_at": datetime.now(timezone.utc).isoformat(),
            "witness_key_id": witness_keys.WITNESS_KEY_ID,
        }
        canonical_bytes = witness_keys.canonicalise(verdict_payload)
        p_hash = witness_keys.payload_hash(canonical_bytes)
        _priv, _ = witness_keys.bootstrap_keypair()
        sig = witness_keys.sign(_priv, canonical_bytes)

        _wl = ImmutableEventLog(
            os.path.join(os.getcwd(), "runtime_state", "admissibility_events.jsonl"),
            enable_crypto=False,
        )
        _wl.append_event(
            trace_id=f"workflow-{org_id}-{session_id}",
            turn_number=0,
            sequence=0,
            event_type=EventType.enforcement_decision.value,
            payload={
                "subsystem": "workflow",
                "verdict": verdict_obj.verdict,
                "payload_hash": p_hash,
                "witness_key_id": witness_keys.WITNESS_KEY_ID,
                "signature_ed25519": sig,
                "upload_id": object_key,
                "session_id": session_id,
                "org_id": org_id,
            },
            region=os.environ.get("R2_REGION", "unset"),
            jurisdiction=os.environ.get("UPLOAD_JURISDICTION", os.environ.get("R2_REGION", "unset")),
            ai_system_id="obexgate",
        )
    except Exception:
        pass  # fail-open: admissibility evaluation does not block upload

    # 10. Record usage counter for billing (non-blocking — lazy import avoids
    #     cross-layer dependency at module load time).
    try:
        from monitor.usage import increment as _u
        _u(org_id, upload_count=1)
    except Exception:
        pass

    body = {
        "parse_status": parse_result.confidence,
        "parse_error": parse_result.parse_error,
        "partial_workflow": parse_result.partial_workflow,
        "unmapped_fields": parse_result.unmapped_fields,
        "object_key": object_key,
        "session_id": session_id,
    }
    _dep_headers = get_deprecation_headers(
        legacy_path="/api/workflow/upload",
        canonical_path="/v1/admissibility/workflow",
    )
    return WorkflowUploadResult(
        status=STATUS_OK,
        http_status=200,
        body=body,
        events=[],
        deprecation_headers=_dep_headers,
    )


def _count_extracted(parse_result: WorkflowParseResult) -> int:
    """Count populated fields in the parsed workflow."""
    workflow = parse_result.partial_workflow
    if not workflow:  # pragma: no cover — parse_result always has partial_workflow with keys
        return 0
    count = 0
    if workflow.get("workflow_name"):
        count += 1
    if workflow.get("description"):
        count += 1
    for step in workflow.get("steps", []):
        for field in ("step_name", "input_source", "input_fields",
                       "transformation", "output_fields", "output_consumer",
                       "verification_method", "handoff_type"):
            val = step.get(field)
            if val and (not isinstance(val, list) or val):
                count += 1
    return count


# Register 24h pre-confirm / 30d post-confirm retention policy for workflow uploads.
# Called at module level so the sweeper can find this subsystem's policy.
register_retention_policy(RetentionPolicy(
    subsystem="workflow",
    pre_confirm_seconds=86400,    # 24 hours
    post_confirm_seconds=2592000, # 30 days
))

__all__ = [
    "WorkflowUploadResult",
    "handle_workflow_upload",
    "STATUS_OK",
    "STATUS_BAD_REQUEST",
    "STATUS_UNAUTHORIZED",
    "STATUS_PAYLOAD_TOO_LARGE",
    "STATUS_RATE_LIMITED",
    "STATUS_SERVER_ERROR",
]
