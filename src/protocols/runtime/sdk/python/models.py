"""
runtime/sdk/python/models.py -- WQ-UNI-221

Typed request and response models for the OBEXGATE Python SDK.

All models are frozen dataclasses to enforce immutability.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TokenRequest:
    """
    Request body for POST /v1/auth/token.

    Fields:
        email       -- user email address
        credential  -- password or credential string
    """
    email: str
    credential: str

    def to_dict(self) -> Dict[str, Any]:
        return {"email": self.email, "credential": self.credential}


@dataclass(frozen=True)
class TokenResponse:
    """
    Response from POST /v1/auth/token.

    Fields:
        token       -- the issued JWT bearer token
        expires_at  -- ISO8601 UTC expiry timestamp
    """
    token: str
    expires_at: str

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> TokenResponse:
        return cls(
            token=data["token"],
            expires_at=data["expires_at"],
        )


# ---------------------------------------------------------------------------
# Submissions
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SubmissionRequest:
    """
    Request body for POST /v1/submissions.

    Fields:
        system_id       -- candidate's system identifier (required)
        schema_id       -- EVF schema to evaluate against (required)
        field_values    -- submitted field data (required)
        evidence_refs   -- references to external evidence (optional)
        trace_id        -- caller-supplied trace ID for correlation (optional)
        submitter_id    -- user ID of the human submitter (optional)
        submitter_role  -- role context for audit (optional)
    """
    system_id: str
    schema_id: str
    field_values: Dict[str, Any]
    evidence_refs: Optional[Dict[str, Any]] = None
    trace_id: Optional[str] = None
    submitter_id: Optional[str] = None
    submitter_role: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "system_id": self.system_id,
            "schema_id": self.schema_id,
            "field_values": self.field_values,
        }
        if self.evidence_refs is not None:
            data["evidence_refs"] = self.evidence_refs
        if self.trace_id is not None:
            data["trace_id"] = self.trace_id
        if self.submitter_id is not None:
            data["submitter_id"] = self.submitter_id
        if self.submitter_role is not None:
            data["submitter_role"] = self.submitter_role
        return data


@dataclass(frozen=True)
class SubmissionResponse:
    """
    Response from POST /v1/submissions.

    Fields:
        submission_id       -- UUID; OBEXGATE's canonical submission ID
        trace_id            -- OBEXGATE trace ID for this evaluation
        status              -- "SUBMITTED" | "EVALUATING" | "COMPLETED"
        enforcement_decision -- "PASS" | "FAIL" | "HOLD" | "SHADOW_PASS"
        submitted_at        -- ISO8601 UTC
    """
    submission_id: str
    trace_id: str
    status: str
    enforcement_decision: Optional[str]
    submitted_at: str

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> SubmissionResponse:
        return cls(
            submission_id=data["submission_id"],
            trace_id=data["trace_id"],
            status=data["status"],
            enforcement_decision=data.get("enforcement_decision"),
            submitted_at=data.get("submitted_at", ""),
        )


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ViolationsSummary:
    """Embedded summary of violations in a status response."""
    ucl_violation_count: int
    sod_violation_count: int
    art14_oversight_violation_count: int

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ViolationsSummary:
        return cls(
            ucl_violation_count=data.get("ucl_violation_count", 0),
            sod_violation_count=data.get("sod_violation_count", 0),
            art14_oversight_violation_count=data.get("art14_oversight_violation_count", 0),
        )


@dataclass(frozen=True)
class StatusResponse:
    """
    Response from GET /v1/submissions/{id}/status.

    Fields:
        submission_id       -- UUID
        trace_id            -- OBEXGATE trace ID
        status              -- "SUBMITTED" | "EVALUATING" | "COMPLETED" | "HOLD"
        enforcement_decision -- "PASS" | "FAIL" | "HOLD" | "SHADOW_PASS"
        decision_hash       -- SHA-256 of decision inputs
        decided_at          -- ISO8601 UTC (only when COMPLETED)
        violations_summary  -- embedded violation counts
    """
    submission_id: str
    trace_id: str
    status: str
    enforcement_decision: Optional[str]
    decision_hash: Optional[str]
    decided_at: Optional[str]
    violations_summary: Optional[ViolationsSummary]

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> StatusResponse:
        vs_data = data.get("violations_summary")
        vs = ViolationsSummary.from_dict(vs_data) if vs_data else None
        return cls(
            submission_id=data["submission_id"],
            trace_id=data["trace_id"],
            status=data["status"],
            enforcement_decision=data.get("enforcement_decision"),
            decision_hash=data.get("decision_hash"),
            decided_at=data.get("decided_at"),
            violations_summary=vs,
        )


# ---------------------------------------------------------------------------
# Violations
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ViolationRecord:
    """A single violation entry."""
    violation_id: str
    violation_type: str
    control_id: str
    severity: str
    description: str
    binding_invariant: str
    detected_at: str
    evidence_refs: List[str]

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ViolationRecord:
        return cls(
            violation_id=data["violation_id"],
            violation_type=data["violation_type"],
            control_id=data["control_id"],
            severity=data["severity"],
            description=data["description"],
            binding_invariant=data.get("binding_invariant", ""),
            detected_at=data["detected_at"],
            evidence_refs=data.get("evidence_refs", []),
        )


@dataclass(frozen=True)
class ViolationsResponse:
    """
    Response from GET /v1/submissions/{id}/violations.

    Fields:
        submission_id   -- UUID
        violations      -- list of ViolationRecord
        total_count     -- total number of violations
    """
    submission_id: str
    violations: List[ViolationRecord]
    total_count: int

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ViolationsResponse:
        violations = [ViolationRecord.from_dict(v) for v in data.get("violations", [])]
        return cls(
            submission_id=data["submission_id"],
            violations=violations,
            total_count=data.get("total_count", len(violations)),
        )


# ---------------------------------------------------------------------------
# Artifacts
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ArtifactResponse:
    """
    Response from GET /v1/artifacts/export.

    Fields:
        artifact_id     -- UUID for this artifact
        artifact_type   -- "audit_trail" | "evidence_package" | "compliance_report"
        format          -- "json" | "pdf"
        generated_at    -- ISO8601 UTC
        content         -- base64-encoded PDF or JSON dict
    """
    artifact_id: str
    artifact_type: str
    format: str
    generated_at: str
    content: Any

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ArtifactResponse:
        return cls(
            artifact_id=data["artifact_id"],
            artifact_type=data["artifact_type"],
            format=data["format"],
            generated_at=data["generated_at"],
            content=data.get("content"),
        )


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AuditLogResponse:
    """
    Response from GET /v1/audit-log.

    Fields:
        events      -- list of event record dicts (raw API shape)
        total_count -- total number of events
        has_more    -- whether more events exist (pagination indicator)
    """
    events: List[Dict[str, Any]]
    total_count: int
    has_more: bool

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> AuditLogResponse:
        return cls(
            events=data.get("events", []),
            total_count=data.get("total_count", 0),
            has_more=data.get("has_more", False),
        )
