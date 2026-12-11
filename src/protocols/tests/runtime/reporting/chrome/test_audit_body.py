"""Tests for audit body HTML builder."""

from src.protocols.runtime.reporting.chrome._audit_body import build_audit_body


def test_build_audit_body_clean_report():
    html = build_audit_body(
        workflow_name="Test Workflow",
        assessed_at="2026-05-05T00:00:00",
        org_name="Test Org",
        total_steps=10,
        gaps_found=0,
        gap_summary=[],
        recommendations=[],
        step_reports=[],
    )
    assert "No Gaps Found" in html
    assert "10" in html
    assert "no recommendations" in html.lower()
    assert "class=\"audit-summary" in html
    assert "Test Org" in html
    assert "Test Workflow" in html
    assert "Assessment Date" in html


def test_build_audit_body_with_gaps():
    html = build_audit_body(
        workflow_name="Test",
        assessed_at="2026-05-05T00:00:00",
        org_name="Org",
        total_steps=10,
        gaps_found=2,
        gap_summary=[
            {"category": "Scope Creep", "occurrences": 2, "weight_pct": 30, "description": "desc"},
        ],
        recommendations=["Fix scope", "Add gate"],
        step_reports=[
            {
                "step_name": "Step 1",
                "is_gap": True,
                "gap_details": [{"category": "Scope", "weight_pct": 30, "description": "desc"}],
                "recommendations": ["Fix it"],
            },
        ],
    )
    assert "2 Gap(s) Found" in html
    assert "Scope Creep" in html
    assert "Fix scope" in html
    assert "Step 1" in html
    assert 'class="gap-badge gap-yes"' in html
    assert "class=\"audit-metadata" in html


def test_build_audit_body_xss_escaping():
    html = build_audit_body(
        workflow_name="Test",
        assessed_at="2026-05-05T00:00:00",
        org_name="Org",
        total_steps=5,
        gaps_found=1,
        gap_summary=[
            {"category": "<script>alert('xss')</script>", "occurrences": 1, "weight_pct": 100, "description": "<script>"},
        ],
        recommendations=["<script>alert('xss')</script>"],
        step_reports=[],
    )
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_build_audit_body_authority_flow():
    diagram = "Node1 -> Node2\nNode2 -> Node3"
    html = build_audit_body(
        workflow_name="Test",
        assessed_at="2026-05-05T00:00:00",
        org_name="Org",
        total_steps=5,
        gaps_found=0,
        gap_summary=[],
        recommendations=[],
        step_reports=[],
        authority_flow_diagram=diagram,
    )
    assert "Node1 -&gt; Node2" in html
    assert 'class="authority-flow"' in html
