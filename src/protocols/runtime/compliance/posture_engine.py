"""
Compliance Posture Engine — WQ-UNI-025.

Generates multi-framework compliance posture reports with framework
coverage visibility. Consumes upstream inputs from:

  - runtime/compliance/regulatory_framework.py (WQ-258) — framework registry
  - runtime/audit/control_coverage.py (WQ-250) — control coverage snapshots
  - runtime/audit/compliance_report.py (WQ-240) — per-framework event aggregation

Admissibility rules enforced:
  - All outputs derived from validated upstream data only
  - Missing framework data raises FrameworkMissingError (never silently skipped)
  - Outputs are deterministic: identical inputs produce identical outputs
  - Temporal validity context included in every posture record
  - Posture output gated on caller-supplied framework list (deployability gating
    is the caller's responsibility; this engine does not classify systems)
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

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

# Import per-control inventory types from compliance output contract (WQ-UNI-3095)
from src.protocols.runtime.compliance.compliance_output_contract import PerControlDetail


class FrameworkMissingError(ValueError):
    """Raised when a requested framework has no registered data.

    Never silently skipped — missing data is always a failure state per
    WQ-UNI-025 admissibility criteria.
    """


@dataclass(frozen=True)
class FrameworkPosture:
    """Posture record for a single regulatory framework."""

    framework_id: str
    framework_name: str
    status: str              # COMPLIANT | NON_COMPLIANT | UNDER_REVIEW
    covered_controls: int
    total_controls: int
    coverage_pct: float      # 0.0 – 100.0
    generated_at: str        # ISO8601 datetime
    temporal_context: str    # e.g. "2026-04-14T00:00:00Z / 2026-04-14T23:59:59Z"
    # WQ-UNI-3095: Per-control inventory with cross-framework citations
    controls: tuple[PerControlDetail, ...] = ()


@dataclass
class CompliancePostureReport:
    """Aggregated multi-framework posture report."""

    report_id: str
    generated_at: str
    frameworks: list[FrameworkPosture] = field(default_factory=list)

    def framework_ids(self) -> list[str]:
        """Return the list of framework IDs included in this report."""
        return [f.framework_id for f in self.frameworks]

    def overall_status(self) -> str:
        """
        Derive overall posture status from constituent framework statuses.

        Precedence (highest severity wins):
          NON_COMPLIANT > UNDER_REVIEW > COMPLIANT
        """
        statuses = {f.status for f in self.frameworks}
        if "NON_COMPLIANT" in statuses:
            return "NON_COMPLIANT"
        if "UNDER_REVIEW" in statuses:
            return "UNDER_REVIEW"
        return "COMPLIANT"


def generate_posture_report(
    framework_ids: list[str],
    coverage_snapshot: dict[str, dict[str, Any]],
    framework_registry: dict[str, dict[str, Any]],
    window_start: str,
    window_end: str,
    control_writer: Optional["ControlViolationWriter"] = None,
) -> CompliancePostureReport:
    """
    Generate a multi-framework compliance posture report.

    Args:
        framework_ids: Non-empty list of framework IDs to include in the report.
        coverage_snapshot: Mapping of framework_id to coverage data dict with keys:
            - "covered" (int): number of controls covered
            - "total" (int): total number of controls for the framework
            - "status" (str): COMPLIANT | NON_COMPLIANT | UNDER_REVIEW
            Sourced from runtime/audit/control_coverage.py CoverageSnapshot.
        framework_registry: Mapping of framework_id to registry entry dict with keys:
            - "name" (str): human-readable framework name
            Sourced from runtime/compliance/regulatory_framework.py
            RegulatoryFrameworkStore.
        window_start: ISO8601 datetime string — start of the evaluation window.
        window_end: ISO8601 datetime string — end of the evaluation window.

    Returns:
        CompliancePostureReport containing one FrameworkPosture per requested
        framework_id, with framework coverage visible in each record.

    Raises:
        ValueError: If framework_ids is empty.
        FrameworkMissingError: If any requested framework_id is absent from
            framework_registry or coverage_snapshot, or if total_controls is
            zero for any framework. Never silently skips missing data.
    """
    if not framework_ids:
        raise ValueError(
            "framework_ids must be non-empty — cannot generate posture report "
            "with no frameworks specified"
        )

    generated_at = datetime.now(timezone.utc).isoformat()
    report_id = str(uuid.uuid4())
    temporal_context = f"{window_start} / {window_end}"

    postures: list[FrameworkPosture] = []

    for fid in framework_ids:
        if fid not in framework_registry:
            raise FrameworkMissingError(
                f"Framework '{fid}' not found in framework_registry — "
                "cannot generate posture (missing data is a failure state)"
            )
        if fid not in coverage_snapshot:
            raise FrameworkMissingError(
                f"Framework '{fid}' has no entry in coverage_snapshot — "
                "cannot generate posture (missing data is a failure state)"
            )

        reg = framework_registry[fid]
        snap = coverage_snapshot[fid]

        covered = int(snap.get("covered", 0))
        total = int(snap.get("total", 0))

        if total == 0:
            raise FrameworkMissingError(
                f"Framework '{fid}' has total_controls=0 — "
                "coverage percentage is undefined (missing data is a failure state)"
            )

        coverage_pct = round((covered / total) * 100.0, 2)
        status = str(snap.get("status", "UNDER_REVIEW"))

        postures.append(FrameworkPosture(
            framework_id=fid,
            framework_name=str(reg.get("name", fid)),
            status=status,
            covered_controls=covered,
            total_controls=total,
            coverage_pct=coverage_pct,
            generated_at=generated_at,
            temporal_context=temporal_context,
        ))

    report = CompliancePostureReport(
        report_id=report_id,
        generated_at=generated_at,
        frameworks=postures,
    )

    # Emit control violation when overall posture is NON_COMPLIANT
    if control_writer and report.overall_status() == "NON_COMPLIANT":
        _emit_violation(control_writer, report, generated_at)

    return report


def _emit_violation(
    control_writer: "ControlViolationWriter",
    report: CompliancePostureReport,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for multi-framework posture non-compliance."""
    record = ControlViolationRecord(
        control_id="UCL-013",
        rule_id="posture-non-compliant",
        actor_id=report.report_id,
        violation_type="posture_non_compliance",
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis="role_descriptions.md: Engineering §Owns — implementation; posture engine emission",
    )
    trace_id = f"posture-violation-{uuid.uuid4().hex[:8]}"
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
            pass  # Non-blocking — emit failure must not break posture engine
