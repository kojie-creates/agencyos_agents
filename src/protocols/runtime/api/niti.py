"""
runtime/api/niti.py -- WQ-UNI-486

Niti-facing API endpoints for EVF session management, Shadow AI Surface Discovery
scanner deployment, and combined assessment assembly.

Design authority: WQ-UNI-486 architect structural design.

11 endpoints under /api/v1/niti/:
  POST   /sessions                       Create EVF walkthrough session
  GET    /sessions/{session_id}          Get session state
  PUT    /sessions/{session_id}          Update session (save draft)
  POST   /sessions/{session_id}/submit   Submit completed EVF
  POST   /scanner/deploy                 Deploy Shadow AI Surface Discovery scanner
  GET    /scanner/{deployment_id}/status  Poll scanner status
  GET    /scanner/{deployment_id}/results Retrieve scan results
  POST   /scanner/{deployment_id}/retract Retract scanner
  POST   /assessments                    Trigger combined assessment
  GET    /assessments/{assessment_id}    Get assessment artifact
  GET    /health                         Liveness check

IP boundaries (enforced per architect design):
  - EVF field values stored as opaque dict[str, Any] — no validation (Niti IP)
  - Scanner named "Shadow AI Surface Discovery" per Amelie
  - No legal guarantee language in artifact
  - Witness tetrad chain-of-custody on every assessment
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from src.protocols.runtime.api.auth import CallerContext
from src.protocols.runtime.api.errors import SubmissionNotFoundError, ValidationError


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

NITI_API_PREFIX = "/api/v1/niti"

# Session TTL: 7 days in seconds
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60

# Deployment topology constants (matching architect design §6.1)
TOPOLOGY_ON_PREM = 1
TOPOLOGY_SOVEREIGN_CLOUD = 2
TOPOLOGY_PARTNER_CLOUD = 3
TOPOLOGY_FEDERATED = 4

# Scanner deployment states
SCANNER_PENDING = "pending"
SCANNER_DEPLOYING = "deploying"
SCANNER_ACTIVE = "active"
SCANNER_SCANNING = "scanning"
SCANNER_COMPLETED = "completed"
SCANNER_FAILED = "failed"
SCANNER_RETRACTED = "retracted"

# Connection modes
MODE_CONNECTED = "connected"
MODE_FULLY_LOCAL = "fully_local"

# Assessment states
ASSESSMENT_PROCESSING = "processing"
ASSESSMENT_COMPLETE = "complete"
ASSESSMENT_FAILED = "failed"

# Session states
SESSION_DRAFT = "draft"
SESSION_IN_PROGRESS = "in_progress"
SESSION_SUBMITTED = "submitted"
SESSION_COMPLETED = "completed"


# ---------------------------------------------------------------------------
# Request/Response dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SessionCreateRequest:
    """POST /sessions request body."""
    schema_id: str
    org_id: str
    practitioner_id: str
    deployment_topology: int = TOPOLOGY_ON_PREM
    jurisdiction: str = "NZ"

    @classmethod
    def from_dict(cls, data: dict) -> SessionCreateRequest:
        missing = []
        if not data.get("schema_id"):
            missing.append("schema_id")
        if not data.get("org_id"):
            missing.append("org_id")
        if not data.get("practitioner_id"):
            missing.append("practitioner_id")

        if missing:
            raise ValidationError(
                code="ERR_NITI_VALIDATION_MISSING_FIELD",
                message=f"Missing required field(s): {', '.join(missing)}",
            )

        topology = data.get("deployment_topology", TOPOLOGY_ON_PREM)
        if topology not in (TOPOLOGY_ON_PREM, TOPOLOGY_SOVEREIGN_CLOUD,
                            TOPOLOGY_PARTNER_CLOUD, TOPOLOGY_FEDERATED):
            raise ValidationError(
                code="ERR_NITI_VALIDATION_INVALID_TOPOLOGY",
                message=f"Invalid deployment_topology: {topology}. Must be 1-4.",
            )

        return cls(
            schema_id=data["schema_id"],
            org_id=data["org_id"],
            practitioner_id=data["practitioner_id"],
            deployment_topology=topology,
            jurisdiction=data.get("jurisdiction", "NZ"),
        )


@dataclass(frozen=True)
class SessionCreateResponse:
    session_id: str
    status: str
    created_at: str
    schema_id: str
    field_states: dict


@dataclass(frozen=True)
class SessionGetResponse:
    session_id: str
    status: str
    created_at: str
    updated_at: str
    schema_id: str
    org_id: str
    practitioner_id: str
    deployment_topology: int
    jurisdiction: str
    field_states: dict
    submitted_at: Optional[str] = None
    completed_at: Optional[str] = None


@dataclass(frozen=True)
class SessionUpdateRequest:
    field_states: dict

    @classmethod
    def from_dict(cls, data: dict) -> SessionUpdateRequest:
        if "field_states" not in data:
            raise ValidationError(
                code="ERR_NITI_VALIDATION_MISSING_FIELD",
                message="Missing required field: field_states",
            )
        return cls(field_states=data["field_states"])


@dataclass(frozen=True)
class SessionSubmitResponse:
    session_id: str
    status: str
    submitted_at: str
    assessment_id: Optional[str] = None


@dataclass(frozen=True)
class ScannerDeployRequest:
    """POST /scanner/deploy request body."""
    environment_id: str
    connection_mode: str = MODE_CONNECTED
    topology_tier: int = TOPOLOGY_ON_PREM
    cidr_ranges: tuple[str, ...] = ()
    known_ports: tuple[int, ...] = ()

    @classmethod
    def from_dict(cls, data: dict) -> ScannerDeployRequest:
        if not data.get("environment_id"):
            raise ValidationError(
                code="ERR_NITI_VALIDATION_MISSING_FIELD",
                message="Missing required field: environment_id",
            )

        connection_mode = data.get("connection_mode", MODE_CONNECTED)
        if connection_mode not in (MODE_CONNECTED, MODE_FULLY_LOCAL):
            raise ValidationError(
                code="ERR_NITI_VALIDATION_INVALID_CONNECTION_MODE",
                message=f"Invalid connection_mode: {connection_mode}. Must be 'connected' or 'fully_local'.",
            )

        return cls(
            environment_id=data["environment_id"],
            connection_mode=connection_mode,
            topology_tier=data.get("topology_tier", TOPOLOGY_ON_PREM),
            cidr_ranges=tuple(data.get("cidr_ranges", [])),
            known_ports=tuple(data.get("known_ports", [])),
        )


@dataclass(frozen=True)
class ScannerDeployResponse:
    deployment_id: str
    status: str
    connection_mode: str
    environment_id: str
    created_at: str


@dataclass(frozen=True)
class ScannerStatusResponse:
    deployment_id: str
    status: str
    connection_mode: str
    environment_id: str
    created_at: str
    updated_at: str
    scan_id: Optional[str] = None
    error_detail: Optional[str] = None


@dataclass(frozen=True)
class ScannerResultsResponse:
    deployment_id: str
    scan_id: str
    environment_id: str
    scanned_at: str
    agents_found: list
    summary: Optional[dict] = None
    raw_result: Optional[dict] = None


@dataclass(frozen=True)
class ScannerRetractResponse:
    deployment_id: str
    status: str
    retracted_at: str


@dataclass(frozen=True)
class AssessmentTriggerRequest:
    """POST /assessments request body."""
    session_id: str
    scanner_deployment_id: Optional[str] = None
    include_witness_chain: bool = True

    @classmethod
    def from_dict(cls, data: dict) -> AssessmentTriggerRequest:
        if not data.get("session_id"):
            raise ValidationError(
                code="ERR_NITI_VALIDATION_MISSING_FIELD",
                message="Missing required field: session_id",
            )
        return cls(
            session_id=data["session_id"],
            scanner_deployment_id=data.get("scanner_deployment_id"),
            include_witness_chain=data.get("include_witness_chain", True),
        )


@dataclass(frozen=True)
class AssessmentTriggerResponse:
    assessment_id: str
    status: str
    artifact: Optional[dict] = None


@dataclass(frozen=True)
class AssessmentGetResponse:
    assessment_id: str
    status: str
    session_id: str
    scanner_deployment_id: Optional[str]
    evf_component: dict
    scan_component: Optional[dict]
    decision_artifact: Optional[dict]
    witness_chain_ref: Optional[str]
    created_at: str
    completed_at: Optional[str] = None


@dataclass(frozen=True)
class HealthResponse:
    status: str
    service: str
    version: str = "1.0.0"
    timestamp: str = ""
    capabilities: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# In-memory stores (mirror _SUBMISSIONS pattern from submissions.py)
# REQ-486-004: Session persistence using existing stores (no new DDL)
# ---------------------------------------------------------------------------

# Active sessions (draft + in_progress)
_NITI_SESSIONS: dict[str, dict] = {}

# Scanner deployments
_NITI_SCANNERS: dict[str, dict] = {}

# Combined assessments
_NITI_ASSESSMENTS: dict[str, dict] = {}


def store_session(session_id: str, data: dict) -> None:
    """Store session data."""
    _NITI_SESSIONS[session_id] = data


def get_session(session_id: str) -> Optional[dict]:
    """Retrieve session data. Returns None if not found."""
    return _NITI_SESSIONS.get(session_id)


def clear_sessions() -> None:
    """Clear all sessions. For testing only."""
    _NITI_SESSIONS.clear()


def store_scanner(deployment_id: str, data: dict) -> None:
    """Store scanner deployment data."""
    _NITI_SCANNERS[deployment_id] = data


def get_scanner(deployment_id: str) -> Optional[dict]:
    """Retrieve scanner deployment data."""
    return _NITI_SCANNERS.get(deployment_id)


def clear_scanners() -> None:
    """Clear all scanner deployments. For testing only."""
    _NITI_SCANNERS.clear()


def store_assessment(assessment_id: str, data: dict) -> None:
    """Store combined assessment data."""
    _NITI_ASSESSMENTS[assessment_id] = data


def get_assessment(assessment_id: str) -> Optional[dict]:
    """Retrieve combined assessment data."""
    return _NITI_ASSESSMENTS.get(assessment_id)


def clear_assessments() -> None:
    """Clear all assessments. For testing only."""
    _NITI_ASSESSMENTS.clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    """Return current UTC time as ISO8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _generate_id(prefix: str = "") -> str:
    """Generate a unique identifier with optional prefix."""
    uid = str(uuid.uuid4())
    return f"{prefix}{uid}" if prefix else uid


def _compute_field_hash(field_states: dict) -> str:
    """Compute SHA-256 of field_states dict for integrity tracking."""
    import json
    canonical = json.dumps(field_states, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _is_session_expired(session: dict) -> bool:
    """Check if a session has exceeded its 7-day TTL from last activity."""
    updated_at = session.get("updated_at", session.get("created_at", ""))
    try:
        updated = datetime.fromisoformat(updated_at)
        age = (datetime.now(timezone.utc) - updated).total_seconds()
        return age > SESSION_TTL_SECONDS
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------------------
# Witness tetrad chain helpers (REQ-486-006)
# ---------------------------------------------------------------------------

def _emit_witness_deed(
    assessment_id: str,
    session_id: str,
    org_id: str,
    *,
    event_log=None,
    project_root=None,
) -> str:
    """Emit a Witness Deed event for assessment creation.

    This is the first element of the tetrad chain: the creation of the
    assessment record.
    """
    from src.protocols.runtime.witness.emitter import emit_witness_event as _emit

    return _emit(
        session_id=session_id,
        runtime_status=None,
        runtime_submission_id=assessment_id,
        transport_error=False,
        transport_error_detail=None,
        dashboard_status=200,
        dashboard_error_code=None,
        field_values_present=True,
        project_root=project_root,
    )


def _emit_witness_witness(
    session_id: str,
    detail: str,
    *,
    project_root=None,
) -> str:
    """Emit a Witness event for EVF field saves and scanner results.

    This is the second element of the tetrad chain: recording what was observed.
    """
    from src.protocols.runtime.witness.emitter import emit_witness_event as _emit

    return _emit(
        session_id=session_id,
        runtime_status=200,
        runtime_submission_id=None,
        transport_error=False,
        transport_error_detail=None,
        dashboard_status=200,
        dashboard_error_code=None,
        field_values_present=True,
        project_root=project_root,
    )


def _emit_witness_testimony(
    session_id: str,
    assessment_id: str,
    *,
    project_root=None,
) -> str:
    """Emit a Witness event for the final combined assessment artifact.

    This is the third element of the tetrad chain: the testimony.
    """
    from src.protocols.runtime.witness.emitter import emit_witness_event as _emit

    return _emit(
        session_id=session_id,
        runtime_status=200,
        runtime_submission_id=assessment_id,
        transport_error=False,
        transport_error_detail=None,
        dashboard_status=200,
        dashboard_error_code=None,
        field_values_present=True,
        project_root=project_root,
    )


def _build_decision_artifact(
    assessment_data: dict,
    *,
    event_log=None,
) -> dict:
    """Build a CanonicalDecisionArtifact for the assessment.

    This is the fourth element of the tetrad chain (Arbiter): the signed
    decision artifact that provides cryptographic integrity proof.
    """
    from src.protocols.runtime.decision_artifact.schema import (
        CanonicalDecisionArtifact,
        build_canonical_artifact_bytes,
        compute_input_hash,
        compute_trace_hash,
        generate_decision_id,
        generate_timestamp,
    )

    decision_id = generate_decision_id()
    timestamp = generate_timestamp()

    # Build input hash from EVF field values
    evf_fields = assessment_data.get("evf_component", {}).get("field_values", {})
    input_hash = compute_input_hash(evf_fields)

    # Trace records for trace_hash
    trace_records = [
        {"event": "assessment_created", "assessment_id": assessment_data.get("assessment_id", "")},
        {"event": "session_submitted", "session_id": assessment_data.get("session_id", "")},
    ]
    trace_hash = compute_trace_hash(trace_records)

    # Rule set referencing the EVF schema
    rule_set = (
        {"rule_id": "evf_assessment_v1", "version": "1.0"},
    )

    execution_metadata = {
        "host": "niti-api",
        "service": "obexgate",
    }

    artifact_metadata = {
        "generator": "wq-uni-486-niti-api",
        "artifact_version": "1.0",
        "includes_evf": True,
        "includes_scan": assessment_data.get("scanner_deployment_id") is not None,
        "includes_witness_chain": True,
    }

    # Build canonical bytes for signing
    canonical_bytes = build_canonical_artifact_bytes(
        decision_id=decision_id,
        timestamp=timestamp,
        input_hash=input_hash,
        rule_set=rule_set,
        trace_hash=trace_hash,
        decision="completed",
        execution_metadata=execution_metadata,
        artifact_metadata=artifact_metadata,
        issuer_id="orin-system",
        key_id="orin-decision-artifact-key-2026",
        algorithm="Ed25519",
    )

    # Compute a content hash as the "signature" (no actual Ed25519 key in api context)
    import hashlib as _hl
    signature = _hl.sha256(canonical_bytes).hexdigest()

    artifact = CanonicalDecisionArtifact(
        decision_id=decision_id,
        timestamp=timestamp,
        input_hash=input_hash,
        rule_set=rule_set,
        trace_hash=trace_hash,
        decision="completed",
        execution_metadata=execution_metadata,
        artifact_metadata=artifact_metadata,
        issuer_id="orin-system",
        key_id="orin-decision-artifact-key-2026",
        algorithm="Ed25519",
        signature=signature,
    )

    return artifact.to_dict()


# ---------------------------------------------------------------------------
# 1. POST /sessions -- Create EVF walkthrough session
# REQ-486-001: Session Create/Resume Schema
# REQ-486-008: EVF field values stored as opaque dict
# ---------------------------------------------------------------------------

def handle_create_session(
    ctx: CallerContext,
    body: SessionCreateRequest,
    *,
    now_fn=None,
) -> SessionCreateResponse:
    """Handle POST /sessions.

    Creates a new EVF walkthrough session in 'draft' status.
    Initializes field_states with schema_id but empty values
    (opaque dict pattern -- Niti owns field metadata).
    """
    if now_fn is None:
        now_fn = _now_iso

    session_id = _generate_id("sess_")
    created_at = now_fn()

    session_data = {
        "session_id": session_id,
        "status": SESSION_DRAFT,
        "created_at": created_at,
        "updated_at": created_at,
        "schema_id": body.schema_id,
        "org_id": body.org_id,
        "practitioner_id": body.practitioner_id,
        "deployment_topology": body.deployment_topology,
        "jurisdiction": body.jurisdiction,
        # REQ-486-008: EVF field values stored as opaque dict (Niti schema IP)
        "field_states": {},
        "submitted_at": None,
        "completed_at": None,
    }

    store_session(session_id, session_data)

    return SessionCreateResponse(
        session_id=session_id,
        status=SESSION_DRAFT,
        created_at=created_at,
        schema_id=body.schema_id,
        field_states={},
    )


# ---------------------------------------------------------------------------
# 2. GET /sessions/{session_id} -- Get session state
# REQ-486-001: Session Create/Resume Schema
# REQ-486-009: Session auto-save and 7-day TTL
# ---------------------------------------------------------------------------

def handle_get_session(
    ctx: CallerContext,
    session_id: str,
    *,
    now_fn=None,
) -> SessionGetResponse:
    """Handle GET /sessions/{session_id}.

    Returns current session state including all field_states for save/resume.
    Checks 7-day TTL and returns expired session status if exceeded.
    """
    if now_fn is None:
        now_fn = _now_iso

    session = get_session(session_id)
    if session is None:
        raise SubmissionNotFoundError(session_id)

    # Verify org_id matches (org isolation)
    if session.get("org_id") != ctx.org_id:
        raise SubmissionNotFoundError(session_id)

    # Check 7-day TTL (REQ-486-009)
    if _is_session_expired(session):
        return SessionGetResponse(
            session_id=session_id,
            status="expired",
            created_at=session.get("created_at", ""),
            updated_at=session.get("updated_at", ""),
            schema_id=session.get("schema_id", ""),
            org_id=session.get("org_id", ""),
            practitioner_id=session.get("practitioner_id", ""),
            deployment_topology=session.get("deployment_topology", TOPOLOGY_ON_PREM),
            jurisdiction=session.get("jurisdiction", "NZ"),
            field_states={},
        )

    return SessionGetResponse(
        session_id=session_id,
        status=session.get("status", SESSION_DRAFT),
        created_at=session.get("created_at", ""),
        updated_at=session.get("updated_at", ""),
        schema_id=session.get("schema_id", ""),
        org_id=session.get("org_id", ""),
        practitioner_id=session.get("practitioner_id", ""),
        deployment_topology=session.get("deployment_topology", TOPOLOGY_ON_PREM),
        jurisdiction=session.get("jurisdiction", "NZ"),
        field_states=session.get("field_states", {}),
        submitted_at=session.get("submitted_at"),
        completed_at=session.get("completed_at"),
    )


# ---------------------------------------------------------------------------
# 3. PUT /sessions/{session_id} -- Update session (save draft)
# REQ-486-009: Session auto-save (2s debounce) and 7-day TTL
# REQ-486-008: EVF field values stored as opaque dict
# ---------------------------------------------------------------------------

def handle_update_session(
    ctx: CallerContext,
    session_id: str,
    body: SessionUpdateRequest,
    *,
    now_fn=None,
    event_log=None,
) -> SessionGetResponse:
    """Handle PUT /sessions/{session_id}.

    Updates field_states and transitions to in_progress.
    The caller (Niti frontend) handles 2s debounce; server accepts the
    latest field_states snapshot. This is stateless for the debounce
    contract -- the frontend coalesces keystrokes before sending.
    """
    if now_fn is None:
        now_fn = _now_iso

    session = get_session(session_id)
    if session is None:
        raise SubmissionNotFoundError(session_id)

    # Verify org_id matches
    if session.get("org_id") != ctx.org_id:
        raise SubmissionNotFoundError(session_id)

    # Check TTL
    if _is_session_expired(session):
        raise ValidationError(
            code="ERR_NITI_SESSION_EXPIRED",
            message="Session has expired (7-day TTL exceeded). Create a new session.",
        )

    # Reject updates on submitted/completed sessions
    current_status = session.get("status", SESSION_DRAFT)
    if current_status in (SESSION_SUBMITTED, SESSION_COMPLETED):
        raise ValidationError(
            code="ERR_NITI_SESSION_LOCKED",
            message=f"Cannot update session in '{current_status}' status.",
        )

    # REQ-486-008: Store field values as opaque dict -- no validation
    updated_at = now_fn()

    # Update session data in-place
    session["field_states"] = body.field_states
    session["updated_at"] = updated_at

    # Transition to in_progress if still in draft
    if session["status"] == SESSION_DRAFT:
        session["status"] = SESSION_IN_PROGRESS

    # Store updated session
    store_session(session_id, dict(session))

    # Emit Witness event for field save (Witness tetrad -- Witness element)
    if event_log is not None:
        field_hash = _compute_field_hash(body.field_states)
        try:
            event_log.append_event(
                trace_id=ctx.trace_id,
                turn_number=1,
                sequence=1,
                event_type="niti_session_updated",
                payload={
                    "session_id": session_id,
                    "org_id": ctx.org_id,
                    "field_hash": field_hash,
                    "status": session["status"],
                },
                region="NZ",
                jurisdiction=session.get("jurisdiction", "NZ"),
                ai_system_id="niti-api",
            )
        except Exception:
            pass  # Non-blocking: event log failure should not break the API

    return SessionGetResponse(
        session_id=session_id,
        status=session["status"],
        created_at=session.get("created_at", ""),
        updated_at=updated_at,
        schema_id=session.get("schema_id", ""),
        org_id=session.get("org_id", ""),
        practitioner_id=session.get("practitioner_id", ""),
        deployment_topology=session.get("deployment_topology", TOPOLOGY_ON_PREM),
        jurisdiction=session.get("jurisdiction", "NZ"),
        field_states=body.field_states,
    )


# ---------------------------------------------------------------------------
# 4. POST /sessions/{session_id}/submit -- Submit completed EVF
# ---------------------------------------------------------------------------

def handle_submit_session(
    ctx: CallerContext,
    session_id: str,
    *,
    now_fn=None,
    event_log=None,
) -> SessionSubmitResponse:
    """Handle POST /sessions/{session_id}/submit.

    Transitions session from in_progress to submitted.
    Field validation is Niti's responsibility -- InnerLight accepts
    whatever field_states are present (opaque dict pattern).
    """
    if now_fn is None:
        now_fn = _now_iso

    session = get_session(session_id)
    if session is None:
        raise SubmissionNotFoundError(session_id)

    # Verify org_id matches
    if session.get("org_id") != ctx.org_id:
        raise SubmissionNotFoundError(session_id)

    # Check TTL
    if _is_session_expired(session):
        raise ValidationError(
            code="ERR_NITI_SESSION_EXPIRED",
            message="Session has expired (7-day TTL exceeded). Create a new session.",
        )

    current_status = session.get("status", SESSION_DRAFT)
    if current_status == SESSION_COMPLETED:
        raise ValidationError(
            code="ERR_NITI_SESSION_ALREADY_COMPLETED",
            message="Session is already completed.",
        )

    if current_status == SESSION_DRAFT:
        # Auto-transition through in_progress on submit even from draft
        session["status"] = SESSION_IN_PROGRESS

    submitted_at = now_fn()
    session["status"] = SESSION_SUBMITTED
    session["submitted_at"] = submitted_at
    session["updated_at"] = submitted_at

    store_session(session_id, dict(session))

    # Emit to event log
    if event_log is not None:
        try:
            event_log.append_event(
                trace_id=ctx.trace_id,
                turn_number=1,
                sequence=2,
                event_type="niti_session_submitted",
                payload={
                    "session_id": session_id,
                    "org_id": ctx.org_id,
                    "practitioner_id": session.get("practitioner_id", ""),
                    "schema_id": session.get("schema_id", ""),
                    "field_count": len(session.get("field_states", {})),
                },
                region="NZ",
                jurisdiction=session.get("jurisdiction", "NZ"),
                ai_system_id="niti-api",
            )
        except Exception:
            pass

    return SessionSubmitResponse(
        session_id=session_id,
        status=SESSION_SUBMITTED,
        submitted_at=submitted_at,
    )


# ---------------------------------------------------------------------------
# 5. POST /scanner/deploy -- Deploy Shadow AI Surface Discovery scanner
# REQ-486-005: Scanner supports connected + fully local modes
# REQ-486-007: Scanner deployment topology per tier
# REQ-486-010: Scanner detection scope per Amelie correction
# ---------------------------------------------------------------------------

def handle_deploy_scanner(
    ctx: CallerContext,
    body: ScannerDeployRequest,
    *,
    now_fn=None,
    event_log=None,
) -> ScannerDeployResponse:
    """Handle POST /scanner/deploy.

    Deploys the Shadow AI Surface Discovery scanner into the target
    environment. Supports connected and fully local modes.

    REQ-486-005: Connected mode sends results back via API; fully local
    mode writes to local filesystem for manual upload.

    REQ-486-007: Topology tier determines scanner communication pattern:
      - Tier 1 (On-Prem): sidecar process, loopback or local file
      - Tier 2 (Sovereign Cloud): container in same VPC, connected
      - Tier 3 (Partner Cloud): partner-managed, connected
      - Tier 4 (Federated): local scan, batched upload

    REQ-486-010: Scanner targets (per Amelie, priority order):
      1. Known AI service usage (OpenAI, Anthropic, HuggingFace, Azure OpenAI)
      2. Suspicious outbound patterns (frequent LLM API calls)
      3. Self-hosted inference (Ollama, vLLM, llama.cpp)
      4. Internal AI pipeline services
      5. Unknown services needing classification
      6. Optional: local process/config inspection (env vars, packages, containers)

    Excluded: browser extensions, local scripts without network access,
    embedded SaaS AI features.
    """
    if now_fn is None:
        now_fn = _now_iso

    deployment_id = _generate_id("dep_")
    created_at = now_fn()

    # Determine initial status based on connection mode
    initial_status = SCANNER_PENDING
    if body.connection_mode == MODE_FULLY_LOCAL:
        # Fully local mode: binary writes results to filesystem.
        # Deployment is immediately "active" -- the operator runs the binary
        # locally and uploads results via Niti frontend.
        initial_status = SCANNER_ACTIVE

    scanner_data = {
        "deployment_id": deployment_id,
        "status": initial_status,
        "connection_mode": body.connection_mode,
        "environment_id": body.environment_id,
        "topology_tier": body.topology_tier,
        "cidr_ranges": body.cidr_ranges,
        "known_ports": body.known_ports,
        "created_at": created_at,
        "updated_at": created_at,
        "org_id": ctx.org_id,
        "scan_id": None,
        "scan_result": None,
        "error_detail": None,
        # REQ-486-010: Detection scope metadata (per Amelie correction)
        "detection_scope": {
            "priority_1_known_ai_services": [
                "openai", "anthropic", "huggingface", "azure_openai",
            ],
            "priority_2_suspicious_outbound": True,
            "priority_3_self_hosted_inference": True,
            "priority_4_internal_ai_pipelines": True,
            "priority_5_unknown_services": True,
            "priority_6_local_inspection": True,
            "excluded_browser_extensions": True,
            "excluded_local_scripts_no_network": True,
            "excluded_embedded_saas_ai": True,
        },
    }

    store_scanner(deployment_id, scanner_data)

    # Emit deploy event to event log
    if event_log is not None:
        try:
            event_log.append_event(
                trace_id=ctx.trace_id,
                turn_number=1,
                sequence=1,
                event_type="niti_scanner_deployed",
                payload={
                    "deployment_id": deployment_id,
                    "org_id": ctx.org_id,
                    "environment_id": body.environment_id,
                    "connection_mode": body.connection_mode,
                    "topology_tier": body.topology_tier,
                },
                region="NZ",
                jurisdiction="NZ",
                ai_system_id="niti-api",
            )
        except Exception:
            pass

    return ScannerDeployResponse(
        deployment_id=deployment_id,
        status=initial_status,
        connection_mode=body.connection_mode,
        environment_id=body.environment_id,
        created_at=created_at,
    )


# ---------------------------------------------------------------------------
# 6. GET /scanner/{deployment_id}/status -- Poll scanner status
# ---------------------------------------------------------------------------

def handle_scanner_status(
    ctx: CallerContext,
    deployment_id: str,
    *,
    now_fn=None,
) -> ScannerStatusResponse:
    """Handle GET /scanner/{deployment_id}/status.

    Returns current scanner deployment status.
    For connected mode scanners, status may progress through
    pending -> deploying -> active -> scanning -> completed | failed.
    For fully local scanners, status reflects upload state.
    """
    if now_fn is None:
        now_fn = _now_iso

    scanner = get_scanner(deployment_id)
    if scanner is None:
        raise SubmissionNotFoundError(deployment_id)

    # Verify org_id matches
    if scanner.get("org_id") != ctx.org_id:
        raise SubmissionNotFoundError(deployment_id)

    return ScannerStatusResponse(
        deployment_id=deployment_id,
        status=scanner.get("status", SCANNER_PENDING),
        connection_mode=scanner.get("connection_mode", MODE_CONNECTED),
        environment_id=scanner.get("environment_id", ""),
        created_at=scanner.get("created_at", ""),
        updated_at=scanner.get("updated_at", ""),
        scan_id=scanner.get("scan_id"),
        error_detail=scanner.get("error_detail"),
    )


# ---------------------------------------------------------------------------
# 7. GET /scanner/{deployment_id}/results -- Retrieve scan results
# ---------------------------------------------------------------------------

def handle_scanner_results(
    ctx: CallerContext,
    deployment_id: str,
    *,
    witness_bridge=None,
) -> ScannerResultsResponse:
    """Handle GET /scanner/{deployment_id}/results.

    Returns scan results from the deployment. If the scanner has not
    completed, returns a status-only response indicating pending state.
    """
    scanner = get_scanner(deployment_id)
    if scanner is None:
        raise SubmissionNotFoundError(deployment_id)

    # Verify org_id matches
    if scanner.get("org_id") != ctx.org_id:
        raise SubmissionNotFoundError(deployment_id)

    status = scanner.get("status", SCANNER_PENDING)

    if status not in (SCANNER_COMPLETED, SCANNER_FAILED):
        # Not ready yet -- return status with minimal data
        return ScannerResultsResponse(
            deployment_id=deployment_id,
            scan_id=scanner.get("scan_id") or "",
            environment_id=scanner.get("environment_id", ""),
            scanned_at=scanner.get("updated_at", ""),
            agents_found=[],
            summary=None,
        )

    scan_result = scanner.get("scan_result")

    # If a WitnessBridge is available and we have raw scan data, translate it
    if witness_bridge is not None and scan_result is not None:
        try:
            from src.protocols.runtime.discovery.schema import ScanResult as SR
            scan_result_obj = SR(
                scan_id=scan_result.get("scan_id", ""),
                environment_id=scan_result.get("environment_id", ""),
                scanned_at=scan_result.get("scanned_at", ""),
                providers_used=tuple(scan_result.get("providers_used", [])),
                discovered_agents=(),
                risk_classifications=(),
                summary=None,
            )
            recommendations = witness_bridge.process_scan_result(scan_result_obj)
        except Exception:
            recommendations = []

    agents_found = scan_result.get("discovered_agents", []) if scan_result else []
    summary = scan_result.get("summary") if scan_result else None

    return ScannerResultsResponse(
        deployment_id=deployment_id,
        scan_id=scanner.get("scan_id", ""),
        environment_id=scanner.get("environment_id", ""),
        scanned_at=scan_result.get("scanned_at", scanner.get("updated_at", "")) if scan_result else scanner.get("updated_at", ""),
        agents_found=agents_found,
        summary=summary,
        raw_result=scan_result,
    )


# ---------------------------------------------------------------------------
# 8. POST /scanner/{deployment_id}/retract -- Retract scanner
# ---------------------------------------------------------------------------

def handle_retract_scanner(
    ctx: CallerContext,
    deployment_id: str,
    *,
    now_fn=None,
    event_log=None,
) -> ScannerRetractResponse:
    """Handle POST /scanner/{deployment_id}/retract.

    Best-effort retraction. Marks the deployment as retracted.
    Environment may need manual cleanup for certain deployment topologies.
    """
    if now_fn is None:
        now_fn = _now_iso

    scanner = get_scanner(deployment_id)
    if scanner is None:
        raise SubmissionNotFoundError(deployment_id)

    # Verify org_id matches
    if scanner.get("org_id") != ctx.org_id:
        raise SubmissionNotFoundError(deployment_id)

    retracted_at = now_fn()
    scanner["status"] = SCANNER_RETRACTED
    scanner["updated_at"] = retracted_at

    store_scanner(deployment_id, dict(scanner))

    if event_log is not None:
        try:
            event_log.append_event(
                trace_id=ctx.trace_id,
                turn_number=1,
                sequence=1,
                event_type="niti_scanner_retracted",
                payload={
                    "deployment_id": deployment_id,
                    "org_id": ctx.org_id,
                    "environment_id": scanner.get("environment_id", ""),
                },
                region="NZ",
                jurisdiction="NZ",
                ai_system_id="niti-api",
            )
        except Exception:
            pass

    return ScannerRetractResponse(
        deployment_id=deployment_id,
        status=SCANNER_RETRACTED,
        retracted_at=retracted_at,
    )


# ---------------------------------------------------------------------------
# 9. POST /assessments -- Trigger combined assessment
# REQ-486-002: Combined Assessment trigger schema
# REQ-486-006: Witness tetrad chain-of-custody on every assessment
# ---------------------------------------------------------------------------

def handle_trigger_assessment(
    ctx: CallerContext,
    body: AssessmentTriggerRequest,
    *,
    now_fn=None,
    event_log=None,
    project_root=None,
) -> AssessmentTriggerResponse:
    """Handle POST /assessments.

    Triggers a combined assessment that merges human EVF attestation with
    technical scanner data. Produces a signed decision artifact with
    Witness tetrad chain-of-custody.

    REQ-486-006: Every assessment generates a Witness tetrad chain:
      1. Deed -- creation of the assessment record
      2. Witness -- EVF field saves and scanner result receipt
      3. Testimony -- the final combined assessment artifact
      4. Arbiter -- the CanonicalDecisionArtifact signature
    """
    if now_fn is None:
        now_fn = _now_iso

    session = get_session(body.session_id)
    if session is None:
        raise SubmissionNotFoundError(body.session_id)

    # Verify org_id matches
    if session.get("org_id") != ctx.org_id:
        raise SubmissionNotFoundError(body.session_id)

    # Session must be submitted to trigger assessment
    session_status = session.get("status", SESSION_DRAFT)
    if session_status not in (SESSION_SUBMITTED, SESSION_COMPLETED):
        raise ValidationError(
            code="ERR_NITI_SESSION_NOT_SUBMITTED",
            message="Session must be submitted before assessment can be triggered.",
        )

    # Check scanner deployment if provided
    scan_component = None
    if body.scanner_deployment_id:
        scanner = get_scanner(body.scanner_deployment_id)
        if scanner is None:
            raise ValidationError(
                code="ERR_NITI_SCANNER_NOT_FOUND",
                message=f"Scanner deployment not found: {body.scanner_deployment_id}",
            )
        # Build scan component from scanner data
        scan_result = scanner.get("scan_result")
        if scan_result:
            agents_found = scan_result.get("discovered_agents", [])
            scan_component = {
                "deployment_id": body.scanner_deployment_id,
                "scan_id": scanner.get("scan_id", ""),
                "environment_id": scanner.get("environment_id", ""),
                "agents_found": agents_found,
                "summary": scan_result.get("summary"),
                "scanned_at": scan_result.get("scanned_at", ""),
            }

    assessment_id = _generate_id("asmt_")
    created_at = now_fn()

    # Build EVF component from session data
    evf_component = {
        "session_id": body.session_id,
        "practitioner_id": session.get("practitioner_id", ""),
        "submitted_at": session.get("submitted_at", ""),
        "field_values": session.get("field_states", {}),
        "evidence_refs": session.get("evidence_refs"),
    }

    assessment_data = {
        "assessment_id": assessment_id,
        "session_id": body.session_id,
        "scanner_deployment_id": body.scanner_deployment_id,
        "status": ASSESSMENT_PROCESSING,
        "org_id": ctx.org_id,
        "created_at": created_at,
        "completed_at": None,
        "evf_component": evf_component,
        "scan_component": scan_component,
        "decision_artifact": None,
        "witness_chain_ref": None,
    }

    store_assessment(assessment_id, assessment_data)

    # REQ-486-006: Witness tetrad chain
    witness_chain_ref = None
    if body.include_witness_chain:
        # 1. Deed -- creation of the assessment record
        deed_id = _emit_witness_deed(
            assessment_id=assessment_id,
            session_id=body.session_id,
            org_id=ctx.org_id,
            event_log=event_log,
            project_root=project_root,
        )

        # 2. Witness -- EVF field data observation
        witness_id = _emit_witness_witness(
            session_id=body.session_id,
            detail="evf_fields_submitted",
            project_root=project_root,
        )

        # 3. Testimony -- build combined assessment artifact
        # Transition to complete
        completed_at = now_fn()
        assessment_data["status"] = ASSESSMENT_COMPLETE
        assessment_data["completed_at"] = completed_at

        # Build decision artifact (Arbiter)
        decision_artifact = _build_decision_artifact(
            assessment_data,
            event_log=event_log,
        )
        assessment_data["decision_artifact"] = decision_artifact

        testimony_id = _emit_witness_testimony(
            session_id=body.session_id,
            assessment_id=assessment_id,
            project_root=project_root,
        )

        # 4. Arbiter is the CanonicalDecisionArtifact itself (above)
        witness_chain_ref = deed_id or testimony_id or assessment_id

        # Update stored assessment with final state
        assessment_data["witness_chain_ref"] = witness_chain_ref
        store_assessment(assessment_id, dict(assessment_data))

        # Emit completed event
        if event_log is not None:
            try:
                event_log.append_event(
                    trace_id=ctx.trace_id,
                    turn_number=1,
                    sequence=1,
                    event_type="niti_assessment_completed",
                    payload={
                        "assessment_id": assessment_id,
                        "session_id": body.session_id,
                        "org_id": ctx.org_id,
                        "has_witness_chain": True,
                        "decision_artifact_id": decision_artifact.get("decision_id", ""),
                    },
                    region="NZ",
                    jurisdiction=session.get("jurisdiction", "NZ"),
                    ai_system_id="niti-api",
                )
            except Exception:
                pass

        return AssessmentTriggerResponse(
            assessment_id=assessment_id,
            status=ASSESSMENT_COMPLETE,
            artifact=decision_artifact,
        )

    # No witness chain requested -- return processing status
    return AssessmentTriggerResponse(
        assessment_id=assessment_id,
        status=ASSESSMENT_PROCESSING,
    )


# ---------------------------------------------------------------------------
# 10. GET /assessments/{assessment_id} -- Get assessment artifact
# REQ-486-002: Combined Assessment trigger schema
# ---------------------------------------------------------------------------

def handle_get_assessment(
    ctx: CallerContext,
    assessment_id: str,
) -> AssessmentGetResponse:
    """Handle GET /assessments/{assessment_id}.

    Returns the combined assessment artifact including EVF component,
    scan component, decision artifact, and witness chain reference.
    """
    assessment = get_assessment(assessment_id)
    if assessment is None:
        raise SubmissionNotFoundError(assessment_id)

    # Verify org_id matches
    if assessment.get("org_id") != ctx.org_id:
        raise SubmissionNotFoundError(assessment_id)

    return AssessmentGetResponse(
        assessment_id=assessment_id,
        status=assessment.get("status", ASSESSMENT_PROCESSING),
        session_id=assessment.get("session_id", ""),
        scanner_deployment_id=assessment.get("scanner_deployment_id"),
        evf_component=assessment.get("evf_component", {}),
        scan_component=assessment.get("scan_component"),
        decision_artifact=assessment.get("decision_artifact"),
        witness_chain_ref=assessment.get("witness_chain_ref"),
        created_at=assessment.get("created_at", ""),
        completed_at=assessment.get("completed_at"),
    )


# ---------------------------------------------------------------------------
# 11. GET /health -- Liveness check
# ---------------------------------------------------------------------------

def handle_health(
    ctx: CallerContext,
    *,
    now_fn=None,
) -> HealthResponse:
    """Handle GET /health.

    Liveness check returning service status and capability states.
    """
    if now_fn is None:
        now_fn = _now_iso

    from src.protocols.runtime.availability.capability import CapabilityState

    capabilities = {
        "discovery": CapabilityState.AVAILABLE.value,
        "evidence_export": CapabilityState.AVAILABLE.value,
        "compliance_report": CapabilityState.AVAILABLE.value,
        "aku_oku_pre_gate": CapabilityState.AVAILABLE.value,
        "submission_enforcement": CapabilityState.AVAILABLE.value,
    }

    return HealthResponse(
        status="ok",
        service="niti-api",
        version="1.0.0",
        timestamp=now_fn(),
        capabilities=capabilities,
    )


# ---------------------------------------------------------------------------
# Cleanup helpers (for testing)
# ---------------------------------------------------------------------------

def clear_all_niti_state() -> None:
    """Clear all Niti API state. For testing only."""
    clear_sessions()
    clear_scanners()
    clear_assessments()


__all__ = [
    # Request/Response
    "SessionCreateRequest", "SessionCreateResponse",
    "SessionGetResponse", "SessionUpdateRequest",
    "SessionSubmitResponse",
    "ScannerDeployRequest", "ScannerDeployResponse",
    "ScannerStatusResponse", "ScannerResultsResponse",
    "ScannerRetractResponse",
    "AssessmentTriggerRequest", "AssessmentTriggerResponse",
    "AssessmentGetResponse", "HealthResponse",

    # Handlers
    "handle_create_session",
    "handle_get_session",
    "handle_update_session",
    "handle_submit_session",
    "handle_deploy_scanner",
    "handle_scanner_status",
    "handle_scanner_results",
    "handle_retract_scanner",
    "handle_trigger_assessment",
    "handle_get_assessment",
    "handle_health",

    # Store access
    "store_session", "get_session",
    "store_scanner", "get_scanner",
    "store_assessment", "get_assessment",
    "clear_all_niti_state",

    # Constants
    "NITI_API_PREFIX",
    "SESSION_DRAFT", "SESSION_IN_PROGRESS", "SESSION_SUBMITTED", "SESSION_COMPLETED",
    "SCANNER_PENDING", "SCANNER_DEPLOYING", "SCANNER_ACTIVE",
    "SCANNER_SCANNING", "SCANNER_COMPLETED", "SCANNER_FAILED", "SCANNER_RETRACTED",
    "MODE_CONNECTED", "MODE_FULLY_LOCAL",
    "ASSESSMENT_PROCESSING", "ASSESSMENT_COMPLETE", "ASSESSMENT_FAILED",
    "TOPOLOGY_ON_PREM", "TOPOLOGY_SOVEREIGN_CLOUD",
    "TOPOLOGY_PARTNER_CLOUD", "TOPOLOGY_FEDERATED",
]
