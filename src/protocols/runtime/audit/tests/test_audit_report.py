"""
Tests for WQ-UNI-027 — Audit Report Generation.

Validates:
  - Reports are exportable (serializable to JSON)
  - Evidence is included and required
  - Admissibility criteria enforced (deterministic, no implicit assumptions,
    missing inputs raise failure state, temporal validity context present)
"""

import json
import pytest

from src.protocols.runtime.audit.audit_report import (
    AuditReport,
    EvidenceItem,
    EvidenceMissingError,
    export_audit_report_json,
    generate_audit_report,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

WINDOW = ("2026-04-14T00:00:00+00:00", "2026-04-14T23:59:59+00:00")

POSTURE = {
    "report_id": "abc-123",
    "generated_at": "2026-04-14T12:00:00+00:00",
    "frameworks": [
        {
            "framework_id": "GDPR",
            "status": "COMPLIANT",
            "coverage_pct": 100.0,
        }
    ],
}

EVIDENCE_ITEM = EvidenceItem(
    evidence_id="ev-001",
    evidence_type="execution_trace",
    source="runtime/compliance/posture_engine.py",
    description="Full execution trace of posture generation",
    generated_at="2026-04-14T12:00:00+00:00",
    content_hash="a" * 64,
    payload={"trace_steps": 10, "outcome": "pass"},
)


def make_report(**kwargs) -> AuditReport:
    defaults = dict(
        org_id="org-test",
        subject="Compliance posture Q1-2026",
        summary="All frameworks compliant.",
        window_start=WINDOW[0],
        window_end=WINDOW[1],
        posture_snapshot=POSTURE,
        evidence=[EVIDENCE_ITEM],
    )
    defaults.update(kwargs)
    return generate_audit_report(**defaults)


# ---------------------------------------------------------------------------
# Success criteria: reports exportable
# ---------------------------------------------------------------------------


def test_report_is_exportable():
    report = make_report()
    assert report.exportable is True


def test_export_to_json_produces_string():
    report = make_report()
    result = export_audit_report_json(report)
    assert isinstance(result, str)


def test_exported_json_is_valid():
    report = make_report()
    result = export_audit_report_json(report)
    parsed = json.loads(result)
    assert parsed["report_id"] == report.report_id
    assert parsed["exportable"] is True


def test_exported_json_contains_required_fields():
    report = make_report()
    parsed = json.loads(export_audit_report_json(report))
    for key in (
        "report_id",
        "schema_version",
        "generated_at",
        "window_start",
        "window_end",
        "org_id",
        "subject",
        "summary",
        "posture_snapshot",
        "evidence",
        "exportable",
    ):
        assert key in parsed, f"Missing key: {key}"


# ---------------------------------------------------------------------------
# Success criteria: evidence included
# ---------------------------------------------------------------------------


def test_evidence_present_in_report():
    report = make_report()
    assert len(report.evidence) == 1
    assert report.evidence[0].evidence_id == "ev-001"


def test_evidence_serialised_in_json_export():
    report = make_report()
    parsed = json.loads(export_audit_report_json(report))
    assert len(parsed["evidence"]) == 1
    ev = parsed["evidence"][0]
    assert ev["evidence_id"] == "ev-001"
    assert ev["content_hash"] == "a" * 64


def test_evidence_payload_included_in_export():
    report = make_report()
    parsed = json.loads(export_audit_report_json(report))
    assert parsed["evidence"][0]["payload"]["outcome"] == "pass"


# ---------------------------------------------------------------------------
# Admissibility: missing inputs raise failure state
# ---------------------------------------------------------------------------


def test_empty_org_id_raises():
    with pytest.raises(EvidenceMissingError):
        generate_audit_report(
            org_id="",
            subject="s",
            summary="s",
            window_start=WINDOW[0],
            window_end=WINDOW[1],
            posture_snapshot=POSTURE,
            evidence=[EVIDENCE_ITEM],
        )


def test_empty_subject_raises():
    with pytest.raises(EvidenceMissingError):
        make_report(subject="")


def test_empty_summary_raises():
    with pytest.raises(EvidenceMissingError):
        make_report(summary="")


def test_empty_window_start_raises():
    with pytest.raises(EvidenceMissingError):
        make_report(window_start="")


def test_empty_window_end_raises():
    with pytest.raises(EvidenceMissingError):
        make_report(window_end="")


def test_empty_posture_snapshot_raises():
    with pytest.raises(EvidenceMissingError):
        make_report(posture_snapshot={})


def test_empty_evidence_list_raises():
    with pytest.raises(EvidenceMissingError):
        make_report(evidence=[])


def test_invalid_evidence_item_type_raises():
    with pytest.raises(EvidenceMissingError):
        make_report(evidence=["not-an-evidence-item"])


# ---------------------------------------------------------------------------
# Admissibility: deterministic outputs
# ---------------------------------------------------------------------------


def test_deterministic_posture_snapshot():
    r1 = make_report()
    r2 = make_report()
    # posture_snapshot contents are identical
    assert r1.posture_snapshot == r2.posture_snapshot


def test_deterministic_evidence_content():
    r1 = make_report()
    r2 = make_report()
    assert r1.evidence[0].content_hash == r2.evidence[0].content_hash
    assert r1.evidence[0].payload == r2.evidence[0].payload


def test_deterministic_export_structure():
    r1 = make_report()
    r2 = make_report()
    p1 = json.loads(export_audit_report_json(r1))
    p2 = json.loads(export_audit_report_json(r2))
    # Structural keys and evidence are identical (report_id will differ per call)
    assert p1["schema_version"] == p2["schema_version"]
    assert p1["org_id"] == p2["org_id"]
    assert p1["evidence"][0]["content_hash"] == p2["evidence"][0]["content_hash"]


# ---------------------------------------------------------------------------
# Admissibility: temporal validity context
# ---------------------------------------------------------------------------


def test_temporal_context_present_in_report():
    report = make_report()
    assert report.window_start == WINDOW[0]
    assert report.window_end == WINDOW[1]


def test_temporal_context_in_json_export():
    report = make_report()
    parsed = json.loads(export_audit_report_json(report))
    assert parsed["window_start"] == WINDOW[0]
    assert parsed["window_end"] == WINDOW[1]


# ---------------------------------------------------------------------------
# Admissibility: schema version present
# ---------------------------------------------------------------------------


def test_schema_version_in_report():
    report = make_report()
    assert report.schema_version == "1.0"


def test_schema_version_in_export():
    report = make_report()
    parsed = json.loads(export_audit_report_json(report))
    assert parsed["schema_version"] == "1.0"
