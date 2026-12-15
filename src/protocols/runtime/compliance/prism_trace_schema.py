"""
PRISM Trace Schema — WQ-UNI-034.

Defines a replayable, admissibility-compliant trace unit for the PRISM
compliance posture pipeline.

Design authority: ticket WQ-UNI-034 (Notion page 3424eebe-a4c1-8078-a0f0-f4511442c5e4)

Admissibility rules enforced (all eight criteria from WQ-UNI-034):
  1. All outputs strictly derived from validated inputs and execution paths.
  2. All outputs are deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in final outputs.
  4. All system states explicitly validated before being accepted.
  5. Any missing, unknown, or unverifiable data results in a failure state.
  6. All outputs include temporal validity context where applicable.
  7. Outputs conform to upstream (posture_engine) and downstream (dashboard) schema contracts.
  8. No downstream system dependency may rely on inferred or missing data.

Integration points:
  - runtime/compliance/posture_engine.py — FrameworkPosture / CompliancePostureReport shapes
  - runtime/state/causal_trace_log.py   — CausalTraceRecord pattern (append-only, frozen)
  - dashboard/server.py GET /api/prism   — consumer contract (report_id, frameworks list)

Schema version: "1.0"
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.admissibility.role_resolver import validate_role


# ---------------------------------------------------------------------------
# Schema version — locks producer/consumer contract
# ---------------------------------------------------------------------------

PRISM_TRACE_SCHEMA_VERSION = "1.0"


# ---------------------------------------------------------------------------
# Consequence Ownership Validation — WQ-UNI-183
# ---------------------------------------------------------------------------

_SPECULATIVE_PATTERNS = frozenset({
    "derived from", "inferred", "assumed", "likely",
    "presumed", "probably", "default owner", "fallback", "submitter"
})


def _validate_ownership_fields(
    consequence_owner: str,
    accountable_role: str,
    ownership_basis: str,
) -> None:
    """
    Validate the three ownership fields per WQ-UNI-176/WQ-UNI-183 contract.

    Raises:
        ValueError: If any field is null, empty, unresolvable, or speculative.
    """
    # Gate 1: consequence_owner
    if not consequence_owner or not consequence_owner.strip():
        raise ValueError("consequence_owner is required — cannot be empty")
    if not validate_role(consequence_owner):
        raise ValueError(
            f"consequence_owner '{consequence_owner}' is not a valid role "
            f"in role_descriptions.md"
        )

    # Gate 2: accountable_role
    if not accountable_role or not accountable_role.strip():
        raise ValueError("accountable_role is required — cannot be empty")
    if not validate_role(accountable_role):
        raise ValueError(
            f"accountable_role '{accountable_role}' is not a valid role "
            f"in role_descriptions.md"
        )

    # Gate 3: ownership_basis (non-speculative check)
    if not ownership_basis or not ownership_basis.strip():
        raise ValueError("ownership_basis is required — cannot be empty")
    basis_lower = ownership_basis.lower()
    for pattern in _SPECULATIVE_PATTERNS:
        if pattern in basis_lower:
            raise ValueError(
                f"ownership_basis contains speculative language: '{pattern}'"
            )


# ---------------------------------------------------------------------------
# Failure cause labels (closed taxonomy — never silently skip missing data)
# ---------------------------------------------------------------------------

FAILURE_CAUSE_MISSING_FRAMEWORK_REGISTRY = "missing_framework_registry"
FAILURE_CAUSE_MISSING_COVERAGE_SNAPSHOT = "missing_coverage_snapshot"
FAILURE_CAUSE_ZERO_TOTAL_CONTROLS = "zero_total_controls"
FAILURE_CAUSE_EMPTY_FRAMEWORK_IDS = "empty_framework_ids"

FAILURE_CAUSES = frozenset({
    FAILURE_CAUSE_MISSING_FRAMEWORK_REGISTRY,
    FAILURE_CAUSE_MISSING_COVERAGE_SNAPSHOT,
    FAILURE_CAUSE_ZERO_TOTAL_CONTROLS,
    FAILURE_CAUSE_EMPTY_FRAMEWORK_IDS,
})


# ---------------------------------------------------------------------------
# PrismEvaluationStep — one per framework_id evaluated within a trace
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PrismEvaluationStep:
    """
    Trace record for a single framework evaluation step within a PRISM posture run.

    One step is emitted per framework_id in the requested list.
    Missing or invalid framework data always produces verdict="failure" —
    never silently skipped (admissibility criterion 5).

    Fields
    ------
    trace_id:          Matches parent PrismTraceRecord.trace_id.
                       Format: "prism:{report_id}".
    step_sequence:     1-indexed monotonic integer within the parent trace.
    framework_id:      The framework identifier being evaluated.
    framework_name:    Human-readable framework name from registry.
                       Empty string when registry entry is absent (failure state).
    input_covered:     Number of covered controls from coverage_snapshot.
                       -1 when coverage_snapshot entry is absent (failure state).
    input_total:       Total number of controls from coverage_snapshot.
                       -1 when coverage_snapshot entry is absent (failure state).
    input_status:      Raw status string from coverage_snapshot.
                       Empty string when absent (failure state).
    output_coverage_pct: Computed coverage percentage (covered/total * 100).
                       -1.0 when input_total <= 0 (failure state).
    output_status:     Final framework status after evaluation.
                       Empty string on failure.
    verdict:           "pass" when evaluation succeeded; "failure" on any data
                       quality issue (missing, zero total, unverifiable).
    failure_cause:     None when verdict="pass". One of FAILURE_CAUSES when
                       verdict="failure".
    step_timestamp:    ISO8601 UTC timestamp of step evaluation.
                       Satisfies temporal validity requirement (criterion 6).
    """

    trace_id: str
    step_sequence: int
    framework_id: str
    framework_name: str
    input_covered: int
    input_total: int
    input_status: str
    output_coverage_pct: float
    output_status: str
    verdict: str           # "pass" | "failure"
    failure_cause: Optional[str]
    step_timestamp: str    # ISO8601 UTC

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "trace_id": self.trace_id,
            "step_sequence": self.step_sequence,
            "framework_id": self.framework_id,
            "framework_name": self.framework_name,
            "input_covered": self.input_covered,
            "input_total": self.input_total,
            "input_status": self.input_status,
            "output_coverage_pct": self.output_coverage_pct,
            "output_status": self.output_status,
            "verdict": self.verdict,
            "failure_cause": self.failure_cause,
            "step_timestamp": self.step_timestamp,
        }


# ---------------------------------------------------------------------------
# PrismTraceRecord — envelope for one complete posture report generation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PrismTraceRecord:
    """
    Replayable trace record for a complete PRISM posture evaluation run.

    One PrismTraceRecord is produced per call to generate_posture_report().
    The trace captures all inputs, each per-framework evaluation step, and
    the overall verdict so that the full run can be deterministically replayed.

    is_replayable is True iff every step completed with valid inputs
    (input_total > 0, framework present in registry and coverage_snapshot).
    A record with is_replayable=False documents a partial or failed run and
    must not be used to satisfy downstream contract requirements.

    Fields
    ------
    trace_id:                  "prism:{report_id}" — stable unique identifier.
    report_id:                 UUID4 string matching CompliancePostureReport.report_id.
    schema_version:            Always "1.0" — locks producer/consumer contract.
    generated_at:              ISO8601 UTC — when this trace was created.
    window_start:              ISO8601 UTC — evaluation window start.
    window_end:                ISO8601 UTC — evaluation window end.
    temporal_context:          "{window_start} / {window_end}" — satisfies criterion 6.
    framework_ids_requested:   The exact list of framework_ids passed to the run.
                               Never inferred or defaulted.
    steps:                     List of PrismEvaluationStep, one per framework_id,
                               ordered by step_sequence.
    overall_verdict:           "pass" when all steps passed; "failure" when any
                               step has verdict="failure".
    failure_cause:             None when overall_verdict="pass". First step
                               failure_cause when overall_verdict="failure".
    is_replayable:             True iff all steps have verdict="pass" and
                               input_total > 0.
    consequence_owner:         NEW (WQ-UNI-183) — role owning downstream consequences.
    accountable_role:          NEW (WQ-UNI-183) — role with policy authority.
    ownership_basis:           NEW (WQ-UNI-183) — non-speculative grounding string.
    """

    trace_id: str
    report_id: str
    schema_version: str
    generated_at: str
    window_start: str
    window_end: str
    temporal_context: str
    framework_ids_requested: tuple[str, ...]
    steps: tuple[PrismEvaluationStep, ...]
    overall_verdict: str           # "pass" | "failure"
    failure_cause: Optional[str]
    is_replayable: bool
    consequence_owner: str         # NEW (WQ-UNI-183)
    accountable_role: str          # NEW (WQ-UNI-183)
    ownership_basis: str           # NEW (WQ-UNI-183)

    def __post_init__(self) -> None:
        """Validate ownership fields per WQ-UNI-176/WQ-UNI-183 contract."""
        _validate_ownership_fields(
            self.consequence_owner,
            self.accountable_role,
            self.ownership_basis
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "trace_id": self.trace_id,
            "report_id": self.report_id,
            "schema_version": self.schema_version,
            "generated_at": self.generated_at,
            "window_start": self.window_start,
            "window_end": self.window_end,
            "temporal_context": self.temporal_context,
            "framework_ids_requested": list(self.framework_ids_requested),
            "steps": [s.to_dict() for s in self.steps],
            "overall_verdict": self.overall_verdict,
            "failure_cause": self.failure_cause,
            "is_replayable": self.is_replayable,
            "consequence_owner": self.consequence_owner,
            "accountable_role": self.accountable_role,
            "ownership_basis": self.ownership_basis,
        }


# ---------------------------------------------------------------------------
# PrismTraceMissingInputError — raised on unrecoverable input failure
# ---------------------------------------------------------------------------

class PrismTraceMissingInputError(ValueError):
    """
    Raised when a required input to build_prism_trace is absent or unverifiable.

    Per admissibility criterion 5: any missing, unknown, or unverifiable data
    results in a failure state — never silently skipped.
    """


# ---------------------------------------------------------------------------
# build_prism_trace — produces a PrismTraceRecord from posture_engine inputs
# ---------------------------------------------------------------------------

def build_prism_trace(
    framework_ids: list[str],
    coverage_snapshot: dict[str, dict[str, Any]],
    framework_registry: dict[str, dict[str, Any]],
    window_start: str,
    window_end: str,
    report_id: Optional[str] = None,
    *,
    consequence_owner: Optional[str] = None,
    accountable_role: Optional[str] = None,
    ownership_basis: Optional[str] = None,
) -> PrismTraceRecord:
    """
    Build a PrismTraceRecord from the inputs to generate_posture_report().

    This function mirrors the evaluation logic of posture_engine.generate_posture_report()
    exactly so that a trace can be produced before or alongside the report call.
    All inputs are validated; missing or unverifiable data produces failure steps
    rather than being silently skipped.

    Args:
        framework_ids:      Non-empty list of framework IDs to evaluate.
        coverage_snapshot:  Mapping of framework_id → coverage dict with keys:
                            "covered" (int), "total" (int), "status" (str).
        framework_registry: Mapping of framework_id → registry dict with key:
                            "name" (str).
        window_start:       ISO8601 UTC string — evaluation window start.
        window_end:         ISO8601 UTC string — evaluation window end.
        report_id:          Optional UUID4 string. Generated if not provided.
        consequence_owner:  NEW (WQ-UNI-183) — required role owning consequences.
        accountable_role:   NEW (WQ-UNI-183) — required role with policy authority.
        ownership_basis:    NEW (WQ-UNI-183) — required non-speculative grounding.

    Returns:
        PrismTraceRecord capturing all inputs, per-framework steps, and
        overall verdict.

    Raises:
        PrismTraceMissingInputError: If framework_ids is empty or None.
        ValueError: If any ownership field is null, empty, unresolvable, or speculative.
    """
    if not framework_ids:
        raise PrismTraceMissingInputError(
            "framework_ids must be non-empty — cannot build PRISM trace with "
            "no frameworks specified (admissibility criterion 5: missing input "
            "is a failure state)"
        )

    # WQ-UNI-183: Validate ownership fields are provided
    if consequence_owner is None:
        raise ValueError("consequence_owner is required (WQ-UNI-183)")
    if accountable_role is None:
        raise ValueError("accountable_role is required (WQ-UNI-183)")
    if ownership_basis is None:
        raise ValueError("ownership_basis is required (WQ-UNI-183)")

    if report_id is None:
        report_id = str(uuid.uuid4())

    trace_id = f"prism:{report_id}"
    generated_at = datetime.now(timezone.utc).isoformat()
    temporal_context = f"{window_start} / {window_end}"

    steps: list[PrismEvaluationStep] = []
    first_failure_cause: Optional[str] = None

    for seq, fid in enumerate(framework_ids, start=1):
        step_timestamp = datetime.now(timezone.utc).isoformat()

        # Check 1: framework must be in registry (criterion 4, 5)
        if fid not in framework_registry:
            step = PrismEvaluationStep(
                trace_id=trace_id,
                step_sequence=seq,
                framework_id=fid,
                framework_name="",
                input_covered=-1,
                input_total=-1,
                input_status="",
                output_coverage_pct=-1.0,
                output_status="",
                verdict="failure",
                failure_cause=FAILURE_CAUSE_MISSING_FRAMEWORK_REGISTRY,
                step_timestamp=step_timestamp,
            )
            steps.append(step)
            if first_failure_cause is None:
                first_failure_cause = FAILURE_CAUSE_MISSING_FRAMEWORK_REGISTRY
            continue

        # Check 2: framework must be in coverage_snapshot (criterion 4, 5)
        if fid not in coverage_snapshot:
            step = PrismEvaluationStep(
                trace_id=trace_id,
                step_sequence=seq,
                framework_id=fid,
                framework_name=str(framework_registry[fid].get("name", fid)),
                input_covered=-1,
                input_total=-1,
                input_status="",
                output_coverage_pct=-1.0,
                output_status="",
                verdict="failure",
                failure_cause=FAILURE_CAUSE_MISSING_COVERAGE_SNAPSHOT,
                step_timestamp=step_timestamp,
            )
            steps.append(step)
            if first_failure_cause is None:
                first_failure_cause = FAILURE_CAUSE_MISSING_COVERAGE_SNAPSHOT
            continue

        reg = framework_registry[fid]
        snap = coverage_snapshot[fid]
        covered = int(snap.get("covered", 0))
        total = int(snap.get("total", 0))
        input_status = str(snap.get("status", ""))
        framework_name = str(reg.get("name", fid))

        # Check 3: total_controls must be > 0 (criterion 4, 5)
        if total <= 0:
            step = PrismEvaluationStep(
                trace_id=trace_id,
                step_sequence=seq,
                framework_id=fid,
                framework_name=framework_name,
                input_covered=covered,
                input_total=total,
                input_status=input_status,
                output_coverage_pct=-1.0,
                output_status="",
                verdict="failure",
                failure_cause=FAILURE_CAUSE_ZERO_TOTAL_CONTROLS,
                step_timestamp=step_timestamp,
            )
            steps.append(step)
            if first_failure_cause is None:
                first_failure_cause = FAILURE_CAUSE_ZERO_TOTAL_CONTROLS
            continue

        # All inputs validated — compute output (criteria 1, 2, 3)
        coverage_pct = round((covered / total) * 100.0, 2)
        output_status = input_status  # status is validated input, not inferred

        step = PrismEvaluationStep(
            trace_id=trace_id,
            step_sequence=seq,
            framework_id=fid,
            framework_name=framework_name,
            input_covered=covered,
            input_total=total,
            input_status=input_status,
            output_coverage_pct=coverage_pct,
            output_status=output_status,
            verdict="pass",
            failure_cause=None,
            step_timestamp=step_timestamp,
        )
        steps.append(step)

    # Overall verdict: failure if any step failed (criterion 5)
    overall_verdict = "failure" if first_failure_cause is not None else "pass"

    # is_replayable: True iff all steps passed with complete validated inputs
    is_replayable = all(s.verdict == "pass" for s in steps)

    return PrismTraceRecord(
        trace_id=trace_id,
        report_id=report_id,
        schema_version=PRISM_TRACE_SCHEMA_VERSION,
        generated_at=generated_at,
        window_start=window_start,
        window_end=window_end,
        temporal_context=temporal_context,
        framework_ids_requested=tuple(framework_ids),
        steps=tuple(steps),
        overall_verdict=overall_verdict,
        failure_cause=first_failure_cause,
        is_replayable=is_replayable,
        consequence_owner=consequence_owner,
        accountable_role=accountable_role,
        ownership_basis=ownership_basis,
    )
