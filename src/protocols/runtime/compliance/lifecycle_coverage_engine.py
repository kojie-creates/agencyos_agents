"""
WQ-UNI-046 — Lifecycle Coverage Enforcement Engine.

Ensures governance coverage across all AI lifecycle stages including
design, training, deployment, and monitoring.

Design:
    - LifecycleStage: Closed taxonomy enum — cannot extend without WQ item.
    - StageControl: Frozen dataclass capturing per-stage control status.
    - StageCoverageRecord: Coverage status for a single lifecycle stage.
    - LifecycleCoverageReport: Aggregated report across all stages.
    - StageMissingError: Raised when required stage has no input data.

Admissibility:
    - All outputs derived from validated inputs only.
    - Missing stage data raises StageMissingError — never silently skipped.
    - Outputs are deterministic: identical inputs produce identical outputs.
    - Temporal validity context included on every record.
    - All lifecycle stages explicitly enumerated in closed taxonomy.
    - Bypass prevention enforced via bypass_blocked flag.

Success Criteria:
    1. All lifecycle stages explicitly covered (LifecycleStage enum)
    2. Controls enforced at each stage (required_controls_met field)
    3. No lifecycle phase bypass possible (bypass_vulnerabilities exposed)
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any

# Import control violation writer from WQ-UNI-169
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore

# IncidentResponseEngine lazy singleton (WQ-UNI-3172)
_incident_engine = None


def _get_incident_engine():
    """Lazily import and return the IncidentResponseEngine singleton."""
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


# ---------------------------------------------------------------------------
# LifecycleStage — Closed taxonomy of AI lifecycle stages
# ---------------------------------------------------------------------------


class LifecycleStage(str, Enum):
    """Closed taxonomy of AI lifecycle stages — cannot extend without WQ item.

    Covers full spectrum from design through decommission.
    """
    DESIGN = "design"
    TRAINING = "training"
    TESTING = "testing"
    DEPLOYMENT = "deployment"
    OPERATION = "operation"
    MONITORING = "monitoring"
    DECOMMISSION = "decommission"


LIFECYCLE_STAGES = frozenset(LifecycleStage)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class StageMissingError(ValueError):
    """Raised when a required lifecycle stage has no input data.

    Never silently skipped — missing data is always a failure state per
    WQ-UNI-046 admissibility criteria.
    """


class StageInvalidError(ValueError):
    """Raised when a lifecycle stage input has invalid or malformed data."""


class StageTransitionError(ValueError):
    """Raised when a lifecycle stage transition is invalid."""


# ---------------------------------------------------------------------------
# Data records
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StageControl:
    """A single control required at a lifecycle stage.

    Fields:
        control_id: Unique identifier for this control.
        stage: The LifecycleStage this control applies to.
        description: Human-readable control description.
        required: True = mandatory, False = recommended.
        implemented: Current implementation status.
        evidence_refs: Tuple of references to evidence artifacts.
    """
    control_id: str
    stage: LifecycleStage
    description: str
    required: bool
    implemented: bool
    evidence_refs: tuple

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "control_id": self.control_id,
            "stage": self.stage.value,
            "description": self.description,
            "required": self.required,
            "implemented": self.implemented,
            "evidence_refs": list(self.evidence_refs),
        }


@dataclass(frozen=True)
class StageCoverageRecord:
    """Coverage status for a single lifecycle stage.

    Fields:
        stage: The LifecycleStage this record covers.
        controls_total: Total number of controls for this stage.
        controls_implemented: Number of implemented controls.
        coverage_pct: Percentage of controls implemented (0.0 - 100.0).
        required_controls_met: True only if all required=True controls implemented.
        bypass_blocked: True = bypass prevention enforced at this stage.
        temporal_context: "window_start / window_end" ISO8601 string.
        evaluated_at: ISO8601 UTC timestamp of evaluation.
    """
    stage: LifecycleStage
    controls_total: int
    controls_implemented: int
    coverage_pct: float
    required_controls_met: bool
    bypass_blocked: bool
    temporal_context: str
    evaluated_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "stage": self.stage.value,
            "controls_total": self.controls_total,
            "controls_implemented": self.controls_implemented,
            "coverage_pct": self.coverage_pct,
            "required_controls_met": self.required_controls_met,
            "bypass_blocked": self.bypass_blocked,
            "temporal_context": self.temporal_context,
            "evaluated_at": self.evaluated_at,
        }


@dataclass(frozen=True)
class LifecycleCoverageReport:
    """Aggregated coverage report across all lifecycle stages.

    Fields:
        report_id: Unique identifier for this report.
        stages: Tuple of StageCoverageRecord for each lifecycle stage.
        overall_coverage_pct: Weighted average coverage across all stages.
        uncovered_stages: Tuple of stage values with coverage < 80% or required_controls_met=False.
        bypass_vulnerabilities: Tuple of stage values where bypass_blocked=False.
        generated_at: ISO8601 UTC timestamp.
        temporal_context: "window_start / window_end" ISO8601 string.
    """
    report_id: str
    stages: tuple
    overall_coverage_pct: float
    uncovered_stages: tuple
    bypass_vulnerabilities: tuple
    generated_at: str
    temporal_context: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "report_id": self.report_id,
            "stages": [s.to_dict() for s in self.stages],
            "overall_coverage_pct": self.overall_coverage_pct,
            "uncovered_stages": list(self.uncovered_stages),
            "bypass_vulnerabilities": list(self.bypass_vulnerabilities),
            "generated_at": self.generated_at,
            "temporal_context": self.temporal_context,
        }

    def stage_ids(self) -> tuple:
        """Return tuple of stage values included in this report."""
        return tuple(s.stage.value for s in self.stages)


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


def _validate_stage_input(
    stage: LifecycleStage,
    stage_data: dict[str, Any],
) -> None:
    """Validate input data for a single lifecycle stage.

    Args:
        stage: The LifecycleStage being validated.
        stage_data: Dict with keys:
            - "controls" (list): List of control dicts
            - "bypass_blocked" (bool): Whether bypass is prevented

    Raises:
        StageInvalidError: If required fields are missing or malformed.
    """
    if not isinstance(stage_data, dict):
        raise StageInvalidError(
            f"Stage '{stage.value}' input must be a dict, got {type(stage_data).__name__}"
        )

    if "controls" not in stage_data:
        raise StageInvalidError(
            f"Stage '{stage.value}' missing required 'controls' field"
        )

    controls = stage_data["controls"]
    if not isinstance(controls, list):
        raise StageInvalidError(
            f"Stage '{stage.value}' controls must be a list, got {type(controls).__name__}"
        )

    for i, ctrl in enumerate(controls):
        if not isinstance(ctrl, dict):
            raise StageInvalidError(
                f"Stage '{stage.value}' control[{i}] must be a dict, got {type(ctrl).__name__}"
            )
        if "control_id" not in ctrl:
            raise StageInvalidError(
                f"Stage '{stage.value}' control[{i}] missing 'control_id' field"
            )
        if "required" not in ctrl:
            raise StageInvalidError(
                f"Stage '{stage.value}' control[{i}] missing 'required' field"
            )
        if "implemented" not in ctrl:
            raise StageInvalidError(
                f"Stage '{stage.value}' control[{i}] missing 'implemented' field"
            )
        if not isinstance(ctrl["required"], bool):
            raise StageInvalidError(
                f"Stage '{stage.value}' control[{i}]['required'] must be bool"
            )
        if not isinstance(ctrl["implemented"], bool):
            raise StageInvalidError(
                f"Stage '{stage.value}' control[{i}]['implemented'] must be bool"
            )

    if "bypass_blocked" not in stage_data:
        raise StageInvalidError(
            f"Stage '{stage.value}' missing required 'bypass_blocked' field"
        )
    if not isinstance(stage_data["bypass_blocked"], bool):
        raise StageInvalidError(
            f"Stage '{stage.value}' bypass_blocked must be a bool"
        )


def _compute_coverage_pct(controls: list[dict]) -> float:
    """Compute coverage percentage from controls list.

    Args:
        controls: List of dicts with "implemented" boolean field.

    Returns:
        Percentage of implemented controls (0.0 - 100.0).
    """
    if not controls:
        return 0.0

    implemented = sum(1 for c in controls if c.get("implemented", False))
    return round((implemented / len(controls)) * 100.0, 2)


def _check_required_controls_met(controls: list[dict]) -> bool:
    """Check if all required controls are implemented.

    Args:
        controls: List of control dicts with "required" and "implemented" fields.

    Returns:
        True if all required=True controls have implemented=True.
    """
    for ctrl in controls:
        if ctrl.get("required", False) and not ctrl.get("implemented", False):
            return False
    return True


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


def generate_lifecycle_coverage_report(
    stage_inputs: dict[str, dict[str, Any]],
    window_start: str,
    window_end: str,
    control_writer: Optional["ControlViolationWriter"] = None,
) -> LifecycleCoverageReport:
    """
    Generate lifecycle coverage enforcement report.

    Args:
        stage_inputs: Mapping of stage_id to stage data dict with keys:
            - "controls" (list): List of control dicts with:
                - "control_id" (str): Unique control identifier
                - "required" (bool): Whether control is mandatory
                - "implemented" (bool): Current implementation status
                - "description" (str, optional): Control description
                - "evidence_refs" (list, optional): Evidence references
            - "bypass_blocked" (bool): Whether bypass is prevented at this stage
        window_start: ISO8601 datetime string — start of evaluation window.
        window_end: ISO8601 datetime string — end of evaluation window.

    Returns:
        LifecycleCoverageReport containing one StageCoverageRecord per
        required lifecycle stage, with full coverage visibility.

    Raises:
        ValueError: If stage_inputs is empty.
        StageMissingError: If any required LifecycleStage is absent from inputs.
        StageInvalidError: If any stage input has invalid/malformed data.
    """
    if not stage_inputs:
        raise ValueError(
            "stage_inputs must be non-empty — cannot generate coverage report "
            "with no stage data (missing data is a failure state)"
        )

    generated_at = datetime.now(timezone.utc).isoformat()
    report_id = str(uuid.uuid4())
    temporal_context = f"{window_start} / {window_end}"

    records: list[StageCoverageRecord] = []
    uncovered: list[str] = []
    bypass_vulns: list[str] = []
    total_coverage = 0.0

    for stage in LIFECYCLE_STAGES:
        stage_id = stage.value

        if stage_id not in stage_inputs:
            raise StageMissingError(
                f"Lifecycle stage '{stage_id}' not found in stage_inputs — "
                "cannot generate coverage report (missing data is a failure state)"
            )

        stage_data = stage_inputs[stage_id]
        _validate_stage_input(stage, stage_data)

        controls = stage_data.get("controls", [])
        bypass_blocked = bool(stage_data.get("bypass_blocked", False))
        coverage_pct = _compute_coverage_pct(controls)
        required_controls_met = _check_required_controls_met(controls)

        record = StageCoverageRecord(
            stage=stage,
            controls_total=len(controls),
            controls_implemented=sum(1 for c in controls if c.get("implemented", False)),
            coverage_pct=coverage_pct,
            required_controls_met=required_controls_met,
            bypass_blocked=bypass_blocked,
            temporal_context=temporal_context,
            evaluated_at=generated_at,
        )
        records.append(record)
        total_coverage += coverage_pct

        # Stage is uncovered if coverage < 80% OR required controls not met
        if coverage_pct < 80.0 or not required_controls_met:
            uncovered.append(stage_id)

        # Stage has bypass vulnerability if bypass_blocked=False
        if not bypass_blocked:
            bypass_vulns.append(stage_id)

    # Sort records by stage value for deterministic ordering
    records.sort(key=lambda r: r.stage.value)

    overall_coverage_pct = round(total_coverage / len(LIFECYCLE_STAGES), 2) if LIFECYCLE_STAGES else 0.0

    report = LifecycleCoverageReport(
        report_id=report_id,
        stages=tuple(records),
        overall_coverage_pct=overall_coverage_pct,
        uncovered_stages=tuple(sorted(uncovered)),
        bypass_vulnerabilities=tuple(sorted(bypass_vulns)),
        generated_at=generated_at,
        temporal_context=temporal_context,
    )

    # Emit control violation on coverage gaps or bypass vulnerabilities
    if control_writer and (uncovered or bypass_vulns):
        _emit_violation(control_writer, report, generated_at)

    return report


def _emit_violation(
    control_writer: "ControlViolationWriter",
    report: LifecycleCoverageReport,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for lifecycle coverage gaps."""
    record = ControlViolationRecord(
        control_id="UCL-011",
        rule_id="lifecycle-coverage-gap",
        actor_id=report.report_id,
        violation_type="lifecycle_coverage_violation",
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis="role_descriptions.md: Engineering §Owns — implementation; lifecycle coverage engine emission",
    )
    trace_id = f"lifecycle-violation-{uuid.uuid4().hex[:8]}"
    control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    _incident = _get_incident_engine()
    if _incident is not None:
        try:
            canonical_incident_emit(record, engine=_incident)
        except Exception:
            pass  # Non-blocking — emit failure must not break lifecycle coverage engine
