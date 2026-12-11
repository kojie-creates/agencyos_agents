"""WQ-UNI-3154 — Tests for canonical V110 -> V275 projection, CV auto-promote, and lint."""
from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    canonical_incident_emit,
)
from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
from src.protocols.runtime.compliance.incident_response.schema import (
    DetectionInput,
    EvidenceReference,
    IncidentCategory,
    IncidentPhase,
    IncidentRecord as CanonicalIncidentRecord,
    IncidentSeverity as CanonicalSeverity,
    IncidentSource,
)
from src.protocols.runtime.incident.projection import (
    _ESCALATION_BY_SEVERITY,
    _SEVERITY_DOWNMAP,
    _parse_iso,
    project_canonical_to_v275,
)
from src.protocols.runtime.incident.schema import (
    EscalationAction,
    IncidentRecord as V275IncidentRecord,
    IncidentSeverity as V275Severity,
)
from src.protocols.runtime.oncalls.escalation import SLAViolationEscalator


REPO_ROOT = Path(__file__).resolve().parents[1]


def _canonical(
    severity: CanonicalSeverity = CanonicalSeverity.HIGH,
    phase: IncidentPhase = IncidentPhase.DETECTION,
    detection_inputs: tuple = (),
    description: str = "synthetic incident",
) -> CanonicalIncidentRecord:
    return CanonicalIncidentRecord(
        incident_id="inc-001",
        title="Synthetic",
        description=description,
        category=IncidentCategory.CONTROL_VIOLATION,
        severity=severity,
        current_phase=phase,
        detected_at="2026-05-02T10:00:00+00:00",
        created_at="2026-05-02T10:00:00+00:00",
        updated_at="2026-05-02T11:00:00+00:00",
        detection_inputs=detection_inputs,
        evidence=(),
        assigned_responder="role-incident-commander",
        escalation_level=0,
        sec_reg_sci_flag=False,
        ucl_014_binding="ucl_014:audit:abc",
    )


def _detection_input(control_id: str = "ucl_ctrl_004") -> DetectionInput:
    return DetectionInput(
        input_id="di-1",
        source=IncidentSource.WQ_UNI_007_UCL,
        source_alert_id="rule-x",
        detected_at="2026-05-02T10:00:00+00:00",
        surface_id=None,
        control_id=control_id,
        description="violation",
        raw_payload={},
    )


# ---------------------------------------------------------------------------
# Projection tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "canonical_sev,expected",
    [
        (CanonicalSeverity.CRITICAL, V275Severity.critical),
        (CanonicalSeverity.HIGH, V275Severity.high),
        (CanonicalSeverity.MEDIUM, V275Severity.medium),
        (CanonicalSeverity.LOW, V275Severity.low),
        (CanonicalSeverity.INFORMATIONAL, V275Severity.low),
    ],
)
def test_severity_downmap_total(canonical_sev, expected):
    assert _SEVERITY_DOWNMAP[canonical_sev] == expected


def test_escalation_by_severity_total():
    assert _ESCALATION_BY_SEVERITY[V275Severity.critical] == EscalationAction.require_approval
    assert _ESCALATION_BY_SEVERITY[V275Severity.high] == EscalationAction.block
    assert _ESCALATION_BY_SEVERITY[V275Severity.medium] == EscalationAction.notify
    assert _ESCALATION_BY_SEVERITY[V275Severity.low] == EscalationAction.notify


def test_parse_iso_with_z_suffix():
    dt = _parse_iso("2026-05-02T10:00:00Z")
    assert dt.tzinfo is timezone.utc


def test_parse_iso_naive_coerced_to_utc():
    dt = _parse_iso("2026-05-02T10:00:00")
    assert dt.tzinfo is timezone.utc


def test_project_basic_high_severity_with_input():
    canonical = _canonical(detection_inputs=(_detection_input(),))
    v275 = project_canonical_to_v275(canonical)
    assert isinstance(v275, V275IncidentRecord)
    assert v275.incident_id == "inc-001"
    assert v275.rule_id == "ucl_ctrl_004"
    assert v275.decision_id == "ucl_014:audit:abc"
    assert v275.severity == V275Severity.high
    assert v275.escalation_action == EscalationAction.block
    assert v275.detail == "synthetic incident"
    assert v275.resolved_at is None
    assert v275.resolution_note is None


def test_project_no_inputs_falls_back():
    canonical = _canonical(detection_inputs=())
    v275 = project_canonical_to_v275(canonical)
    assert v275.rule_id == "ucl_unknown"


def test_project_input_with_blank_control_falls_back():
    di = DetectionInput(
        input_id="di-1",
        source=IncidentSource.MANUAL_REPORT,
        source_alert_id="x",
        detected_at="2026-05-02T10:00:00+00:00",
        surface_id=None,
        control_id=None,
        description="",
        raw_payload={},
    )
    canonical = _canonical(detection_inputs=(di,))
    v275 = project_canonical_to_v275(canonical)
    assert v275.rule_id == "ucl_unknown"


def test_project_resolved_lessons_learned_phase():
    canonical = _canonical(phase=IncidentPhase.LESSONS_LEARNED)
    v275 = project_canonical_to_v275(canonical)
    assert v275.resolved_at is not None
    assert v275.resolution_note == "phase=lessons_learned"


def test_project_critical_severity_promotes_to_require_approval():
    canonical = _canonical(severity=CanonicalSeverity.CRITICAL)
    v275 = project_canonical_to_v275(canonical)
    assert v275.severity == V275Severity.critical
    assert v275.escalation_action == EscalationAction.require_approval


def test_project_informational_downmaps_to_low_notify():
    canonical = _canonical(severity=CanonicalSeverity.INFORMATIONAL)
    v275 = project_canonical_to_v275(canonical)
    assert v275.severity == V275Severity.low
    assert v275.escalation_action == EscalationAction.notify


# ---------------------------------------------------------------------------
# Oncalls escalator compatibility
# ---------------------------------------------------------------------------

def test_projected_v275_consumed_by_sla_escalator():
    canonical = _canonical(detection_inputs=(_detection_input(),))
    v275 = project_canonical_to_v275(canonical)

    tracker = MagicMock()
    tracker.get_record.return_value = None
    sla_store = MagicMock()
    on_violation = MagicMock()
    on_ack = MagicMock()
    escalator = SLAViolationEscalator(
        tracker=tracker,
        sla_store=sla_store,
        on_violation=on_violation,
        on_ack=on_ack,
    )

    # Should accept the projected V275 record without raising.
    escalator.send(v275)
    on_ack.assert_called_once()
    on_violation.assert_not_called()
    tracker.get_record.assert_called_once_with("inc-001")


# ---------------------------------------------------------------------------
# ControlViolationRecord auto-promote
# ---------------------------------------------------------------------------

def _good_violation(blocked: bool = True) -> ControlViolationRecord:
    return ControlViolationRecord(
        control_id="ucl_ctrl_004",
        rule_id="rule-x",
        actor_id="actor-1",
        violation_type="prohibited_action",
        detected_at="2026-05-02T10:00:00+00:00",
        blocked=blocked,
        consequence_owner="product steward",
        accountable_role="product steward",
        ownership_basis="role_descriptions.md product_steward owns this control",
    )


def test_canonical_incident_emit_blocked_flag():
    engine = IncidentResponseEngine()
    incident = canonical_incident_emit(_good_violation(blocked=True), engine=engine)
    assert isinstance(incident, CanonicalIncidentRecord)
    assert incident.category == IncidentCategory.CONTROL_VIOLATION
    assert incident.escalation_level == 1
    assert incident.detection_inputs[0].control_id == "ucl_ctrl_004"
    assert incident.assigned_responder == "product steward"


def test_canonical_incident_emit_unblocked_lower_escalation():
    engine = IncidentResponseEngine()
    incident = canonical_incident_emit(_good_violation(blocked=False), engine=engine)
    assert incident.escalation_level == 0


def test_canonical_incident_emit_round_trip_to_v275():
    engine = IncidentResponseEngine()
    canonical = canonical_incident_emit(_good_violation(), engine=engine)
    v275 = project_canonical_to_v275(canonical)
    # Field equivalence preserved across promote+project.
    assert v275.rule_id == "ucl_ctrl_004"
    assert v275.detail.startswith("prohibited_action on ucl_ctrl_004")


# ---------------------------------------------------------------------------
# Lint
# ---------------------------------------------------------------------------

def test_lint_runs_clean_warn_mode():
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "tools" / "lint" / "incident_canonical_writer_lint.py")],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
    )
    assert proc.returncode == 0, f"lint must be warn-mode (exit 0). stderr={proc.stderr}"
    # In warn-mode the output is informational; ensure it produced output.
    assert "[incident-canonical-lint]" in proc.stdout
