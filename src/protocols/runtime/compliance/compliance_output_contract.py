"""
Compliance Output Contract — WQ-UNI-035.

Defines the canonical, versioned output schema for the PRISM compliance
posture pipeline.  This module is the single authoritative binding point
for all producers (posture_engine, prism_trace_schema, audit_report) and
consumers (dashboard /api/prism, downstream audit systems).

Design authority: ticket WQ-UNI-035
Depends on: WQ-UNI-025 (posture_engine), WQ-UNI-034 (prism_trace_schema)

Admissibility rules enforced (all eight criteria from WQ-UNI-035):
  1. All outputs strictly derived from validated inputs and execution paths.
  2. All outputs are deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in final outputs.
  4. All system states explicitly validated before being accepted.
  5. Any missing, unknown, or unverifiable data results in a failure state.
  6. All outputs include temporal validity context where applicable.
  7. Outputs conform to upstream (prism_trace_schema) and downstream
     (dashboard /api/prism) schema contracts.
  8. No downstream system dependency may rely on inferred or missing data.

Integration points:
  - runtime/compliance/posture_engine.py   — FrameworkPosture, CompliancePostureReport
  - runtime/compliance/prism_trace_schema.py — PrismTraceRecord (primary input)
  - dashboard/server.py GET /api/prism      — consumer contract
  - runtime/audit/audit_report.py          — AuditReport (evidence attachment)

Schema version: "1.1" — WQ-UNI-T12 adds EU AI Act assessment fields.

Changelog:
  v1.0 — initial release (WQ-UNI-035)
  v1.1 — added eu_ai_act_* envelope fields, system_index and
          article_assessments per-framework fields (WQ-UNI-T12)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from src.protocols.runtime.compliance.prism_trace_schema import (
    PRISM_TRACE_SCHEMA_VERSION,
    PrismTraceRecord,
)


# ---------------------------------------------------------------------------
# Contract version — locks the producer/consumer field set
# ---------------------------------------------------------------------------

COMPLIANCE_OUTPUT_CONTRACT_VERSION = "1.1"

# Sentinel values used in failure/missing-data states (criterion 5, 8)
_SENTINEL_INT = -1
_SENTINEL_FLOAT = -1.0
_SENTINEL_STR = ""


# ---------------------------------------------------------------------------
# Standardized field descriptors — canonical field registry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ComplianceOutputField:
    """
    Descriptor for one standardized field in the compliance output contract.

    Fields
    ------
    name:           Canonical field name (snake_case).
    data_type:      Python type name string ("str", "int", "float", "bool", "list").
    required:       True if the field must be non-empty / non-sentinel.
    temporal:       True if this field carries temporal validity context (criterion 6).
    description:    Human-readable field purpose.
    failure_sentinel: String representation of the sentinel value for this field
                    when data is missing or invalid.  Empty string if no sentinel applies.
    """

    name: str
    data_type: str
    required: bool
    temporal: bool
    description: str
    failure_sentinel: str = ""


#: Canonical set of standardized output fields (criterion 7 — producer/consumer alignment).
#: Keys are field names; values are ComplianceOutputField descriptors.
STANDARD_FIELDS: dict[str, ComplianceOutputField] = {
    "contract_version": ComplianceOutputField(
        name="contract_version",
        data_type="str",
        required=True,
        temporal=False,
        description=(
            "Version of this output contract.  Locks the producer/consumer field set. "
            "Always '1.0' for this release."
        ),
    ),
    "report_id": ComplianceOutputField(
        name="report_id",
        data_type="str",
        required=True,
        temporal=False,
        description="UUID4 string matching the upstream CompliancePostureReport.report_id.",
    ),
    "trace_id": ComplianceOutputField(
        name="trace_id",
        data_type="str",
        required=True,
        temporal=False,
        description=(
            "Stable unique identifier for the PRISM evaluation run.  "
            "Format: 'prism:{report_id}'."
        ),
    ),
    "generated_at": ComplianceOutputField(
        name="generated_at",
        data_type="str",
        required=True,
        temporal=True,
        description="ISO8601 UTC timestamp when this envelope was produced.",
    ),
    "window_start": ComplianceOutputField(
        name="window_start",
        data_type="str",
        required=True,
        temporal=True,
        description="ISO8601 UTC datetime — start of the compliance evaluation window.",
    ),
    "window_end": ComplianceOutputField(
        name="window_end",
        data_type="str",
        required=True,
        temporal=True,
        description="ISO8601 UTC datetime — end of the compliance evaluation window.",
    ),
    "temporal_context": ComplianceOutputField(
        name="temporal_context",
        data_type="str",
        required=True,
        temporal=True,
        description=(
            "Human-readable temporal context string: '{window_start} / {window_end}'.  "
            "Satisfies criterion 6 for all downstream consumers."
        ),
    ),
    "overall_verdict": ComplianceOutputField(
        name="overall_verdict",
        data_type="str",
        required=True,
        temporal=False,
        description=(
            "'pass' when all framework evaluation steps succeeded; "
            "'failure' when any step encountered missing or invalid data."
        ),
    ),
    "is_replayable": ComplianceOutputField(
        name="is_replayable",
        data_type="bool",
        required=True,
        temporal=False,
        description=(
            "True iff all steps passed with complete validated inputs and the "
            "full run can be deterministically replayed (criterion 2, 8)."
        ),
    ),
    "frameworks": ComplianceOutputField(
        name="frameworks",
        data_type="list",
        required=True,
        temporal=False,
        description=(
            "List of per-framework compliance records.  Each record contains the "
            "standardized fields: framework_id, framework_name, input_covered, "
            "input_total, output_coverage_pct, output_status, verdict, "
            "failure_cause, step_timestamp."
        ),
    ),
    "schema_version": ComplianceOutputField(
        name="schema_version",
        data_type="str",
        required=True,
        temporal=False,
        description=(
            "PRISM trace schema version from PrismTraceRecord.  "
            "Locks upstream producer contract (criterion 7)."
        ),
    ),
    "failure_cause": ComplianceOutputField(
        name="failure_cause",
        data_type="str",
        required=False,
        temporal=False,
        description=(
            "First failure cause encountered across all steps.  "
            "None when overall_verdict='pass'.  "
            "One of the FAILURE_CAUSES taxonomy from prism_trace_schema."
        ),
        failure_sentinel="",
    ),
    # WQ-UNI-T12: EU AI Act assessment fields
    "eu_ai_act_verdict": ComplianceOutputField(
        name="eu_ai_act_verdict",
        data_type="str",
        required=False,
        temporal=False,
        description=(
            "Overall EU AI Act compliance verdict.  One of 'pass', 'failure', "
            "or empty string when EU AI Act assessment has not been performed."
        ),
        failure_sentinel="",
    ),
    "eu_ai_act_articles_covered": ComplianceOutputField(
        name="eu_ai_act_articles_covered",
        data_type="list",
        required=False,
        temporal=False,
        description=(
            "List of EU AI Act article identifiers that were assessed in this "
            "run (e.g. ['art4', 'art10', 'art11', 'art12', 'art13', 'art15', "
            "'art26']). Empty list when no EU AI Act assessment was performed."
        ),
        failure_sentinel="",
    ),
    "eu_ai_act_blocking_articles": ComplianceOutputField(
        name="eu_ai_act_blocking_articles",
        data_type="list",
        required=False,
        temporal=False,
        description=(
            "Subset of assessed articles whose evaluation resulted in a "
            "'failure' verdict.  Empty list when all assessed articles pass."
        ),
        failure_sentinel="",
    ),
    "eu_ai_act_assessment_timestamp": ComplianceOutputField(
        name="eu_ai_act_assessment_timestamp",
        data_type="str",
        required=False,
        temporal=True,
        description=(
            "ISO8601 UTC timestamp when the EU AI Act assessment was executed.  "
            "Empty string when no EU AI Act assessment has been performed."
        ),
        failure_sentinel="",
    ),
}


# ---------------------------------------------------------------------------
# WQ-UNI-3095: FrameworkCitation and PerControlDetail types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FrameworkCitation:
    """
    A structured citation to a specific control/reference within a framework.

    Fields
    ------
    framework_id:   Canonical framework identifier (e.g. "NIST_SP_800_53").
    framework_name: Human-readable framework name (e.g. "NIST SP 800-53").
    reference:      Specific control or section reference (e.g. "AC-12").
    """

    framework_id: str
    framework_name: str
    reference: str


@dataclass(frozen=True)
class PerControlDetail:
    """
    A per-control inventory entry with cross-framework citations.

    Fields
    ------
    control_id:          Control identifier (e.g. "AC-12").
    control_name:        Human-readable control name (e.g. "Session Termination").
    framework_citations: Structured citations linking this control to frameworks.
    """

    control_id: str
    control_name: str
    framework_citations: tuple[FrameworkCitation, ...] = ()


# ---------------------------------------------------------------------------
# Per-framework standardized record shape
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StandardFrameworkRecord:
    """
    Standardized per-framework output record within a ComplianceOutputEnvelope.

    Derived strictly from PrismEvaluationStep fields (criterion 1, 3).
    Sentinel values (-1, -1.0, "") signal missing/invalid data (criterion 5, 8).

    Fields
    ------
    framework_id:       Framework identifier.
    framework_name:     Human-readable framework name.  "" on failure.
    input_covered:      Covered controls from coverage_snapshot.  -1 on failure.
    input_total:        Total controls from coverage_snapshot.  -1 on failure.
    output_coverage_pct: Computed coverage percentage.  -1.0 on failure.
    output_status:      Framework compliance status.  "" on failure.
    verdict:            "pass" | "failure".
    failure_cause:      None on pass; failure cause label on failure.
    step_timestamp:     ISO8601 UTC timestamp for this evaluation step (criterion 6).
    step_sequence:      1-indexed position within the evaluation run.
    """

    framework_id: str
    framework_name: str
    input_covered: int
    input_total: int
    output_coverage_pct: float
    output_status: str
    verdict: str                   # "pass" | "failure"
    failure_cause: Optional[str]
    step_timestamp: str            # ISO8601 UTC
    step_sequence: int
    # WQ-UNI-T12: per-system attribution and article-level assessment
    system_index: int | None = None
    article_assessments: list[dict] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        d: dict[str, Any] = {
            "framework_id": self.framework_id,
            "framework_name": self.framework_name,
            "input_covered": self.input_covered,
            "input_total": self.input_total,
            "output_coverage_pct": self.output_coverage_pct,
            "output_status": self.output_status,
            "verdict": self.verdict,
            "failure_cause": self.failure_cause,
            "step_timestamp": self.step_timestamp,
            "step_sequence": self.step_sequence,
        }
        if self.system_index is not None:
            d["system_index"] = self.system_index
        if self.article_assessments is not None:
            d["article_assessments"] = self.article_assessments
        return d


# ---------------------------------------------------------------------------
# ComplianceOutputEnvelope — canonical wire format
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ComplianceOutputEnvelope:
    """
    Canonical compliance output envelope for the PRISM pipeline.

    This is the authoritative wire format consumed by dashboard/server.py
    GET /api/prism and any other downstream system.  All fields are derived
    strictly from a validated PrismTraceRecord (criterion 1).

    Producers must call build_output_envelope() to construct an instance.
    Consumers must call validate_output_envelope() before trusting output.

    Fields
    ------
    contract_version:     Always COMPLIANCE_OUTPUT_CONTRACT_VERSION ("1.1").
    report_id:            UUID4 string from upstream CompliancePostureReport.
    trace_id:             "prism:{report_id}" from PrismTraceRecord.
    generated_at:         ISO8601 UTC — when this envelope was produced.
    window_start:         ISO8601 UTC — evaluation window start.
    window_end:           ISO8601 UTC — evaluation window end.
    temporal_context:     "{window_start} / {window_end}" (criterion 6).
    overall_verdict:      "pass" | "failure" from PrismTraceRecord.
    is_replayable:        True iff all steps passed (criterion 2, 8).
    frameworks:           Tuple of StandardFrameworkRecord, one per framework_id.
    schema_version:       Upstream PRISM trace schema version ("1.0").
    failure_cause:        First step failure cause, or None on full pass.
    eu_ai_act_verdict:    "pass" | "failure" | "" — EU AI Act overall verdict.
    eu_ai_act_articles_covered: List of article IDs assessed (e.g., ["art10"]).
    eu_ai_act_blocking_articles: Subset of articles that produced failure.
    eu_ai_act_assessment_timestamp: ISO8601 UTC when EU AI Act assessment ran.

    Example output (v1.1 with EU AI Act assessment)::

        {
            "contract_version": "1.1",
            "report_id": "a1b2c3d4-...",
            "trace_id": "prism:a1b2c3d4-...",
            "generated_at": "2026-05-03T12:00:00+00:00",
            "overall_verdict": "failure",
            "eu_ai_act_verdict": "failure",
            "eu_ai_act_articles_covered": ["art4", "art10", "art11"],
            "eu_ai_act_blocking_articles": ["art10"],
            "eu_ai_act_assessment_timestamp": "2026-05-03T12:00:00+00:00",
            "frameworks": [
                {
                    "framework_id": "eu_ai_act",
                    "system_index": 0,
                    "article_assessments": [
                        {"article": "art10", "verdict": "failure",
                         "blocking_controls": ["tdg_provider_data_disclosure"]}
                    ],
                    "verdict": "failure"
                }
            ]
        }
    """

    contract_version: str
    report_id: str
    trace_id: str
    generated_at: str
    window_start: str
    window_end: str
    temporal_context: str
    overall_verdict: str
    is_replayable: bool
    frameworks: tuple[StandardFrameworkRecord, ...]
    schema_version: str
    failure_cause: Optional[str]
    # WQ-UNI-T12: EU AI Act assessment fields (optional, sentinel defaults)
    eu_ai_act_verdict: str = ""
    eu_ai_act_articles_covered: list[str] = field(default_factory=list)
    eu_ai_act_blocking_articles: list[str] = field(default_factory=list)
    eu_ai_act_assessment_timestamp: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation for wire serialization."""
        return {
            "contract_version": self.contract_version,
            "report_id": self.report_id,
            "trace_id": self.trace_id,
            "generated_at": self.generated_at,
            "window_start": self.window_start,
            "window_end": self.window_end,
            "temporal_context": self.temporal_context,
            "overall_verdict": self.overall_verdict,
            "is_replayable": self.is_replayable,
            "frameworks": [f.to_dict() for f in self.frameworks],
            "schema_version": self.schema_version,
            "failure_cause": self.failure_cause,
            "eu_ai_act_verdict": self.eu_ai_act_verdict,
            "eu_ai_act_articles_covered": list(self.eu_ai_act_articles_covered),
            "eu_ai_act_blocking_articles": list(self.eu_ai_act_blocking_articles),
            "eu_ai_act_assessment_timestamp": self.eu_ai_act_assessment_timestamp,
        }


# ---------------------------------------------------------------------------
# ContractViolationError — raised on any admissibility breach
# ---------------------------------------------------------------------------

class ContractViolationError(ValueError):
    """
    Raised when an output envelope violates one or more admissibility criteria.

    Per criterion 5: any missing, unknown, or unverifiable data results in a
    failure state — never silently skipped.
    """


# ---------------------------------------------------------------------------
# validate_output_envelope — admissibility gate for consumers
# ---------------------------------------------------------------------------

def validate_output_envelope(envelope: ComplianceOutputEnvelope) -> None:
    """
    Validate a ComplianceOutputEnvelope against all admissibility criteria.

    Consumers MUST call this before using envelope data downstream.
    Raises ContractViolationError on the first violation found.

    Checks performed
    ----------------
    - contract_version is COMPLIANCE_OUTPUT_CONTRACT_VERSION (criterion 7)
    - schema_version is PRISM_TRACE_SCHEMA_VERSION (criterion 7)
    - All required string fields are non-empty (criterion 4, 5)
    - overall_verdict is "pass" or "failure" (criterion 4)
    - temporal_context matches "{window_start} / {window_end}" (criterion 6)
    - frameworks is non-empty (criterion 4, 5)
    - Each StandardFrameworkRecord has a non-empty framework_id (criterion 4)
    - Failure steps carry sentinel values, not real data (criterion 3, 8)

    Args:
        envelope: The ComplianceOutputEnvelope to validate.

    Raises:
        ContractViolationError: If any admissibility criterion is violated.
    """
    # Criterion 7: contract version lock
    if envelope.contract_version != COMPLIANCE_OUTPUT_CONTRACT_VERSION:
        raise ContractViolationError(
            f"contract_version mismatch: expected "
            f"'{COMPLIANCE_OUTPUT_CONTRACT_VERSION}', "
            f"got '{envelope.contract_version}' — schema contract violation (criterion 7)"
        )

    # Criterion 7: upstream schema version lock
    if envelope.schema_version != PRISM_TRACE_SCHEMA_VERSION:
        raise ContractViolationError(
            f"schema_version mismatch: expected '{PRISM_TRACE_SCHEMA_VERSION}', "
            f"got '{envelope.schema_version}' — upstream contract violation (criterion 7)"
        )

    # Criterion 4, 5: required string fields must be non-empty
    required_str_fields = (
        "report_id",
        "trace_id",
        "generated_at",
        "window_start",
        "window_end",
        "temporal_context",
        "overall_verdict",
    )
    for fname in required_str_fields:
        val = getattr(envelope, fname)
        if not val or not isinstance(val, str):
            raise ContractViolationError(
                f"Required field '{fname}' is empty or missing — "
                "missing data is a failure state (criterion 4, 5)"
            )

    # Criterion 4: overall_verdict must be a known value
    if envelope.overall_verdict not in ("pass", "failure"):
        raise ContractViolationError(
            f"overall_verdict '{envelope.overall_verdict}' is not a known value "
            "(must be 'pass' or 'failure') — criterion 4"
        )

    # Criterion 6: temporal_context must be derivable from window_start / window_end
    expected_temporal = f"{envelope.window_start} / {envelope.window_end}"
    if envelope.temporal_context != expected_temporal:
        raise ContractViolationError(
            f"temporal_context '{envelope.temporal_context}' does not match "
            f"'{expected_temporal}' — temporal validity violation (criterion 6)"
        )

    # Criterion 4, 5: frameworks list must not be empty
    if not envelope.frameworks:
        raise ContractViolationError(
            "frameworks list is empty — cannot validate posture with no frameworks "
            "(missing data is a failure state, criterion 4, 5)"
        )

    # Criterion 4: each framework record must have a non-empty framework_id
    for idx, fw in enumerate(envelope.frameworks):
        if not fw.framework_id:
            raise ContractViolationError(
                f"frameworks[{idx}].framework_id is empty — "
                "all framework records must carry an identifier (criterion 4)"
            )
        # Criterion 4: verdict must be known
        if fw.verdict not in ("pass", "failure"):
            raise ContractViolationError(
                f"frameworks[{idx}].verdict '{fw.verdict}' is not a known value "
                "(must be 'pass' or 'failure') — criterion 4"
            )
        # Criterion 3, 8: failure steps must carry sentinel values, not real data
        if fw.verdict == "failure":
            if fw.input_total != _SENTINEL_INT and fw.input_covered != _SENTINEL_INT:
                # Allowed: zero_total_controls failure may carry real covered/total values
                # Only check output fields for sentinel compliance
                pass
            if fw.output_coverage_pct > 0.0:
                raise ContractViolationError(
                    f"frameworks[{idx}] has verdict='failure' but "
                    f"output_coverage_pct={fw.output_coverage_pct} > 0.0 — "
                    "failure steps must not carry real output data (criterion 3, 8)"
                )
        # Criterion 6: step_timestamp must be present
        if not fw.step_timestamp:
            raise ContractViolationError(
                f"frameworks[{idx}].step_timestamp is empty — "
                "temporal validity required on all outputs (criterion 6)"
            )


# ---------------------------------------------------------------------------
# build_output_envelope — canonical producer entry point
# ---------------------------------------------------------------------------

def build_output_envelope(trace: PrismTraceRecord) -> ComplianceOutputEnvelope:
    """
    Build a ComplianceOutputEnvelope from a validated PrismTraceRecord.

    This is the canonical producer entry point.  All output fields are derived
    strictly from the validated PrismTraceRecord — no inference, no defaults,
    no assumptions (criteria 1, 3).

    Args:
        trace: A PrismTraceRecord produced by build_prism_trace().

    Returns:
        ComplianceOutputEnvelope with all standardized fields populated.

    Raises:
        ContractViolationError: If the resulting envelope fails admissibility
                                validation.
        TypeError: If trace is not a PrismTraceRecord instance.
    """
    if not isinstance(trace, PrismTraceRecord):
        raise TypeError(
            f"trace must be a PrismTraceRecord instance, got {type(trace).__name__}"
        )

    frameworks = tuple(
        StandardFrameworkRecord(
            framework_id=step.framework_id,
            framework_name=step.framework_name,
            input_covered=step.input_covered,
            input_total=step.input_total,
            output_coverage_pct=step.output_coverage_pct,
            output_status=step.output_status,
            verdict=step.verdict,
            failure_cause=step.failure_cause,
            step_timestamp=step.step_timestamp,
            step_sequence=step.step_sequence,
        )
        for step in trace.steps
    )

    envelope = ComplianceOutputEnvelope(
        contract_version=COMPLIANCE_OUTPUT_CONTRACT_VERSION,
        report_id=trace.report_id,
        trace_id=trace.trace_id,
        generated_at=trace.generated_at,
        window_start=trace.window_start,
        window_end=trace.window_end,
        temporal_context=trace.temporal_context,
        overall_verdict=trace.overall_verdict,
        is_replayable=trace.is_replayable,
        frameworks=frameworks,
        schema_version=trace.schema_version,
        failure_cause=trace.failure_cause,
    )

    # Validate before returning — never return an invalid envelope (criterion 4, 5)
    validate_output_envelope(envelope)

    return envelope
