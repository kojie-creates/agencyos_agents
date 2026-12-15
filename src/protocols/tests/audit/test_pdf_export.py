"""Tests for audit.pdf_export and audit.export_cli."""
import os
import subprocess
import sys
import tempfile

import pytest

from audit.report_generator import AuditReport, GapSummaryEntry, StepReport
from audit.scorer import GapHit
from audit.pdf_export import generate_pdf


def _gapped_report() -> AuditReport:
    return AuditReport(
        workflow_name="Test Workflow",
        assessed_at="2026-04-08T12:00:00Z",
        total_steps=2,
        gaps_found=2,
        gap_summary=[
            GapSummaryEntry(
                gap_label="No Provenance",
                count=1,
                total_weight=0.30,
                description="The step cannot trace where its inputs came from.",
            ),
            GapSummaryEntry(
                gap_label="Assumed Authority",
                count=1,
                total_weight=0.25,
                description="Authority is assumed rather than declared.",
            ),
        ],
        step_reports=[
            StepReport(
                step_id="s1",
                step_name="Ingest Data",
                gaps_found=[GapHit(gap_label="No Provenance", rule_id="GOV-R001", weight=0.30, reason="No source record.", severity="critical")],
                clean=False,
                recommendation="Add an explicit source record to each input field.",
            ),
            StepReport(
                step_id="s2",
                step_name="Approve Decision",
                gaps_found=[GapHit(gap_label="Assumed Authority", rule_id="GOV-R002", weight=0.25, reason="Authority undeclared.", severity="critical")],
                clean=False,
                recommendation="Name the specific role that holds decision authority.",
            ),
        ],
        recommendations=[
            "Add an explicit source record to each input field.",
            "Name the specific role that holds decision authority.",
        ],
        authority_flow_diagram="graph LR\n  A[Ingest Data] --> B[Approve Decision]",
        clean=False,
    )


def _clean_report() -> AuditReport:
    return AuditReport(
        workflow_name="Clean Workflow",
        assessed_at="2026-04-08T12:00:00Z",
        total_steps=1,
        gaps_found=0,
        gap_summary=[],
        step_reports=[
            StepReport(
                step_id="s1",
                step_name="Verified Step",
                gaps_found=[],
                clean=True,
                recommendation="",
            ),
        ],
        recommendations=[],
        authority_flow_diagram="",
        clean=True,
    )


def test_generate_pdf_gapped_report():
    report = _gapped_report()
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        out = f.name
    try:
        generate_pdf(report, "Acme Corp", out)
        assert os.path.exists(out), "PDF file was not created"
        assert os.path.getsize(out) > 0, "PDF file is empty"
        # Check it starts with PDF magic bytes
        with open(out, "rb") as f:
            header = f.read(4)
        assert header == b"%PDF", f"File does not appear to be a PDF (header: {header!r})"
    finally:
        if os.path.exists(out):
            os.unlink(out)


def test_generate_pdf_clean_report():
    report = _clean_report()
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        out = f.name
    try:
        generate_pdf(report, "Beta Inc", out)
        assert os.path.exists(out), "PDF file was not created"
        assert os.path.getsize(out) > 0, "PDF file is empty"
    finally:
        if os.path.exists(out):
            os.unlink(out)


def test_export_cli_help():
    result = subprocess.run(
        [sys.executable, "-m", "audit.export_cli", "--help"],
        capture_output=True,
        text=True,
        cwd=str(__import__("pathlib").Path(__file__).resolve().parent.parent.parent),
    )
    assert result.returncode == 0, f"--help exited with {result.returncode}: {result.stderr}"
