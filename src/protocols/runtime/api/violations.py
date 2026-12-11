"""
runtime/api/violations.py -- WQ-UNI-220

Violations handler for GET /v1/submissions/{submission_id}/violations.

Read-only operation with audit-only emission (api_violations_queried).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.api.auth import CallerContext
from src.protocols.runtime.api.errors import SubmissionNotFoundError


# ---------------------------------------------------------------------------
# EU AI Act article-specific violation types (WQ-UNI-T13)
# ---------------------------------------------------------------------------

EU_AI_ACT_VIOLATION_ART4_DEFINITION_SCOPE = "eu_ai_act_art4_definition_scope"
EU_AI_ACT_VIOLATION_ART10_DATA_GOVERNANCE = "eu_ai_act_art10_data_governance"
EU_AI_ACT_VIOLATION_ART11_TECHNICAL_DOCUMENTATION = "eu_ai_act_art11_technical_documentation"
EU_AI_ACT_VIOLATION_ART12_RECORD_KEEPING = "eu_ai_act_art12_record_keeping"
EU_AI_ACT_VIOLATION_ART13_TRANSPARENCY = "eu_ai_act_art13_transparency"
EU_AI_ACT_VIOLATION_ART15_ACCURACY_ROBUSTNESS = "eu_ai_act_art15_accuracy_robustness"
EU_AI_ACT_VIOLATION_ART26_DEPLOYER_OBLIGATIONS = "eu_ai_act_art26_deployer_obligations"

EU_AI_ACT_VIOLATION_TYPES: frozenset[str] = frozenset({
    EU_AI_ACT_VIOLATION_ART4_DEFINITION_SCOPE,
    EU_AI_ACT_VIOLATION_ART10_DATA_GOVERNANCE,
    EU_AI_ACT_VIOLATION_ART11_TECHNICAL_DOCUMENTATION,
    EU_AI_ACT_VIOLATION_ART12_RECORD_KEEPING,
    EU_AI_ACT_VIOLATION_ART13_TRANSPARENCY,
    EU_AI_ACT_VIOLATION_ART15_ACCURACY_ROBUSTNESS,
    EU_AI_ACT_VIOLATION_ART26_DEPLOYER_OBLIGATIONS,
})


# ---------------------------------------------------------------------------
# Response dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ViolationRecord:
    """
    Frozen dataclass for a single violation record.

    Fields:
        violation_id           -- UUID
        violation_type         -- "ucl_control_violation" | "sod_violation" | "art14_oversight_violation"
        control_id             -- the control that was violated
        severity               -- "critical" | "major" | "minor"
        description            -- human-readable description
        binding_invariant      -- the invariant that was violated
        detected_at            -- ISO8601 UTC
        evidence_refs           -- list of evidence reference strings
    """
    violation_id: str
    violation_type: str
    control_id: str
    severity: str
    description: str
    binding_invariant: str
    detected_at: str
    evidence_refs: tuple[str, ...]
    system_index: int | None = None


@dataclass(frozen=True)
class ViolationsResponse:
    """
    Frozen response dataclass for violations query.

    Fields:
        submission_id -- UUID
        violations    -- list of ViolationRecord
        total_count   -- total number of violations matching filter
    """
    submission_id: str
    violations: tuple[ViolationRecord, ...]
    total_count: int


# ---------------------------------------------------------------------------
# In-memory mock violations store
# ---------------------------------------------------------------------------

_VIOLATIONS: dict[str, list[dict]] = {}


def store_violations(submission_id: str, violations: list[dict]) -> None:
    """Store violations for a submission. For testing only."""
    _VIOLATIONS[submission_id] = violations


def get_violations(
    submission_id: str,
    type_filter: Optional[str] = None,
    severity_filter: Optional[str] = None,
) -> list[dict]:
    """Retrieve and filter violations for a submission."""
    violations = _VIOLATIONS.get(submission_id, [])
    filtered = []
    for v in violations:
        if type_filter and type_filter != "all":
            if v.get("violation_type") != type_filter:
                continue
        if severity_filter and severity_filter != "all":
            if v.get("severity") != severity_filter:
                continue
        filtered.append(v)
    return filtered


def clear_violations() -> None:
    """Clear all violations. For testing only."""
    _VIOLATIONS.clear()


# ---------------------------------------------------------------------------
# handle_violations
# ---------------------------------------------------------------------------

def handle_violations(
    ctx: CallerContext,
    submission_id: str,
    type: str = "all",
    severity: str = "all",
    *,
    event_log=None,
    now_fn=None,
    get_submission_fn=None,
    get_violations_fn=None,
    region: str = "US",
    jurisdiction: str = "US",
) -> ViolationsResponse:
    """
    Handle GET /v1/submissions/{submission_id}/violations.

    Args:
        ctx               -- CallerContext from auth middleware
        submission_id     -- the submission UUID
        type              -- violation type filter: "ucl" | "sod" | "art14" | "all"
        severity          -- severity filter: "critical" | "major" | "minor" | "all"
        event_log         -- ImmutableEventLog instance (optional)
        now_fn            -- callable returning ISO8601 timestamp (optional)
        get_submission_fn -- callable taking submission_id, returning dict or None
        get_violations_fn -- callable taking (submission_id, type, severity) returning list[dict]

    Returns:
        ViolationsResponse

    Raises:
        SubmissionNotFoundError -- if submission not found
    """
    if get_submission_fn is None:
        from src.protocols.runtime.api.submissions import get_submission
        get_submission_fn = get_submission

    if get_violations_fn is None:
        get_violations_fn = get_violations

    submission = get_submission_fn(submission_id)
    if submission is None:
        raise SubmissionNotFoundError(submission_id)

    # Verify org_id matches
    if submission.get("org_id") != ctx.org_id:
        raise SubmissionNotFoundError(submission_id)

    # Map "all" filter to None for storage lookup
    type_filter = None if type == "all" else type
    severity_filter = None if severity == "all" else severity

    # Query violations
    raw_violations = get_violations_fn(submission_id, type_filter, severity_filter)

    violations = tuple(
        ViolationRecord(
            violation_id=v.get("violation_id", ""),
            violation_type=v.get("violation_type", ""),
            control_id=v.get("control_id", ""),
            severity=v.get("severity", "minor"),
            description=v.get("description", ""),
            binding_invariant=v.get("binding_invariant", ""),
            detected_at=v.get("detected_at", ""),
            evidence_refs=tuple(v.get("evidence_refs", [])),
            system_index=v.get("system_index"),
        )
        for v in raw_violations
    )

    # Emit audit event (read-only, but still audited per Invariant 4)
    if event_log is not None:
        if now_fn is None:
            now_fn = lambda: datetime.now(timezone.utc).isoformat()

        event_log.append_event(
            trace_id=ctx.trace_id,
            turn_number=1,
            sequence=1,
            event_type="api_violations_queried",
            payload={
                "submission_id": submission_id,
                "org_id": ctx.org_id,
                "queried_by": ctx.caller_key,
                "violation_type_filter": type,
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="public-api",
        )

    return ViolationsResponse(
        submission_id=submission_id,
        violations=violations,
        total_count=len(violations),
    )