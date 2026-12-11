"""
Tests for WQ-UNI-025 — Compliance Posture Engine.

Validates all success criteria and admissibility constraints defined in the ticket.
"""

import pytest

from src.protocols.runtime.compliance.posture_engine import (
    CompliancePostureReport,
    FrameworkMissingError,
    FrameworkPosture,
    generate_posture_report,
)

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

REGISTRY = {
    "GDPR": {"name": "General Data Protection Regulation"},
    "EU_AI_ACT": {"name": "EU AI Act"},
}

SNAPSHOT = {
    "GDPR": {"covered": 8, "total": 10, "status": "COMPLIANT"},
    "EU_AI_ACT": {"covered": 3, "total": 10, "status": "NON_COMPLIANT"},
}

WINDOW_START = "2026-04-14T00:00:00Z"
WINDOW_END = "2026-04-14T23:59:59Z"
WINDOW = (WINDOW_START, WINDOW_END)


# ---------------------------------------------------------------------------
# Success criteria
# ---------------------------------------------------------------------------

def test_reports_generated_for_multiple_frameworks():
    """Success criterion: Reports generated (multi-framework)."""
    report = generate_posture_report(["GDPR", "EU_AI_ACT"], SNAPSHOT, REGISTRY, *WINDOW)
    assert isinstance(report, CompliancePostureReport)
    assert set(report.framework_ids()) == {"GDPR", "EU_AI_ACT"}
    assert len(report.frameworks) == 2


def test_framework_coverage_visible():
    """Success criterion: Framework coverage visible in posture output."""
    report = generate_posture_report(["GDPR"], SNAPSHOT, REGISTRY, *WINDOW)
    gdpr = report.frameworks[0]
    assert isinstance(gdpr, FrameworkPosture)
    assert gdpr.coverage_pct == 80.0
    assert gdpr.covered_controls == 8
    assert gdpr.total_controls == 10


# ---------------------------------------------------------------------------
# Overall status derivation
# ---------------------------------------------------------------------------

def test_overall_status_non_compliant_propagates():
    """NON_COMPLIANT in any framework makes overall status NON_COMPLIANT."""
    report = generate_posture_report(["GDPR", "EU_AI_ACT"], SNAPSHOT, REGISTRY, *WINDOW)
    assert report.overall_status() == "NON_COMPLIANT"


def test_overall_status_compliant_when_all_compliant():
    """COMPLIANT overall only when every framework is COMPLIANT."""
    snap = {"GDPR": {"covered": 10, "total": 10, "status": "COMPLIANT"}}
    report = generate_posture_report(["GDPR"], snap, REGISTRY, *WINDOW)
    assert report.overall_status() == "COMPLIANT"


def test_overall_status_under_review_when_no_non_compliant():
    """UNDER_REVIEW propagates when no NON_COMPLIANT present."""
    snap = {
        "GDPR": {"covered": 10, "total": 10, "status": "COMPLIANT"},
        "EU_AI_ACT": {"covered": 5, "total": 10, "status": "UNDER_REVIEW"},
    }
    report = generate_posture_report(["GDPR", "EU_AI_ACT"], snap, REGISTRY, *WINDOW)
    assert report.overall_status() == "UNDER_REVIEW"


# ---------------------------------------------------------------------------
# Failure states — admissibility enforcement
# ---------------------------------------------------------------------------

def test_missing_framework_in_registry_raises():
    """Framework absent from registry must raise FrameworkMissingError."""
    with pytest.raises(FrameworkMissingError, match="not found in framework_registry"):
        generate_posture_report(["UNKNOWN"], SNAPSHOT, REGISTRY, *WINDOW)


def test_missing_framework_in_snapshot_raises():
    """Framework absent from coverage_snapshot must raise FrameworkMissingError."""
    snap = {}
    with pytest.raises(FrameworkMissingError, match="no entry in coverage_snapshot"):
        generate_posture_report(["GDPR"], snap, REGISTRY, *WINDOW)


def test_zero_total_controls_raises():
    """Framework with zero total controls must raise FrameworkMissingError."""
    snap = {"GDPR": {"covered": 0, "total": 0, "status": "UNDER_REVIEW"}}
    with pytest.raises(FrameworkMissingError, match="total_controls=0"):
        generate_posture_report(["GDPR"], snap, REGISTRY, *WINDOW)


def test_empty_framework_ids_raises():
    """Empty framework_ids list must raise ValueError immediately."""
    with pytest.raises(ValueError, match="framework_ids must be non-empty"):
        generate_posture_report([], SNAPSHOT, REGISTRY, *WINDOW)


# ---------------------------------------------------------------------------
# Admissibility: temporal context and determinism
# ---------------------------------------------------------------------------

def test_temporal_context_included():
    """Every FrameworkPosture must include temporal_context from the window."""
    report = generate_posture_report(["GDPR"], SNAPSHOT, REGISTRY, *WINDOW)
    posture = report.frameworks[0]
    assert WINDOW_START in posture.temporal_context
    assert WINDOW_END in posture.temporal_context


def test_deterministic_output():
    """Identical inputs must produce identical computed fields."""
    r1 = generate_posture_report(["GDPR"], SNAPSHOT, REGISTRY, *WINDOW)
    r2 = generate_posture_report(["GDPR"], SNAPSHOT, REGISTRY, *WINDOW)
    assert r1.frameworks[0].coverage_pct == r2.frameworks[0].coverage_pct
    assert r1.frameworks[0].status == r2.frameworks[0].status
    assert r1.frameworks[0].covered_controls == r2.frameworks[0].covered_controls
    assert r1.frameworks[0].total_controls == r2.frameworks[0].total_controls
