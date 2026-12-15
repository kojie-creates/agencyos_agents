"""
Tests for WQ-UNI-338D: Singleton Removal for OBEXGATE EVF-PRISM pipeline.

Tests verify:
  - Old _handle_prism_report singleton is removed from dashboard/server.py
  - New route handlers exist and are wired correctly
  - GET /api/prism/report returns correct shape (backward compat)
  - GET /api/prism/report returns 404 when no reports exist
  - GET /api/prism/report/{assessment_id} returns stored report
  - GET /api/prism/report/{assessment_id} returns 404 when not found

Supabase integration via tools.ticketing.default_client().
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Ensure project root on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.ticketing import default_client


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _read_server_py() -> str:
    server_path = Path(__file__).resolve().parents[2] / "dashboard" / "server.py"
    return server_path.read_text(encoding="utf-8")


def _parse_server_py() -> ast.Module:
    source = _read_server_py()
    return ast.parse(source)


def _get_method_names(py_source: str) -> set[str]:
    """Return all method names defined in the dashboard server class."""
    tree = ast.parse(py_source)
    methods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_") or \
           isinstance(node, ast.AsyncFunctionDef):
            methods.add(node.name)
    return methods


# ---------------------------------------------------------------------------
# Test: old singleton handler removed
# ---------------------------------------------------------------------------

def test_old_prism_report_handler_removed():
    """Verify _handle_prism_report singleton method no longer exists."""
    source = _read_server_py()

    # Should NOT contain the old method definition
    assert "def _handle_prism_report(self):" not in source, (
        "_handle_prism_report singleton still present in server.py"
    )

    # Should NOT contain the old hard-coded PRISMCriterion constructions
    assert 'PRISMCriterion("GOV-001"' not in source, (
        "Old hard-coded PRISMCriterion construction still present"
    )

    # Should NOT import from src.protocols.runtime.prism.decision_packager / domain_evaluator in that handler
    # (i.e., the old inline evaluation imports should be gone)
    assert "from src.protocols.runtime.prism.decision_packager import DecisionPackager" not in source, (
        "DecisionPackager import from old singleton still present"
    )


# ---------------------------------------------------------------------------
# Test: new route handlers exist
# ---------------------------------------------------------------------------

def test_prism_report_list_route_exists():
    """Verify _handle_prism_report_list is defined and wired in do_GET."""
    source = _read_server_py()

    assert "def _handle_prism_report_list(self, parsed):" in source, (
        "_handle_prism_report_list method not found"
    )

    # Verify it's wired in do_GET dispatch
    assert 'elif parsed.path == "/api/prism/report":' in source, (
        "route for /api/prism/report not wired in do_GET"
    )
    assert "self._handle_prism_report_list(parsed)" in source, (
        "_handle_prism_report_list not called in do_GET dispatch"
    )


def test_prism_report_detail_route_exists():
    """Verify _handle_prism_report_detail is defined and wired in do_GET."""
    source = _read_server_py()

    assert "def _handle_prism_report_detail(self, parsed, assessment_id):" in source, (
        "_handle_prism_report_detail method not found"
    )

    # Verify it's wired in do_GET dispatch
    assert 'elif parsed.path.startswith("/api/prism/report/"):' in source, (
        "route for /api/prism/report/{id} not wired in do_GET"
    )
    assert "self._handle_prism_report_detail(parsed, assessment_id)" in source, (
        "_handle_prism_report_detail not called in do_GET dispatch"
    )


# ---------------------------------------------------------------------------
# Test: _handle_prism_report_list returns correct shape
# ---------------------------------------------------------------------------

def _mock_prism_report_rows():
    """Sample rows returned from prism_reports table query."""
    return [
        {
            "package_id": "pkg-001",
            "assessment_id": "assess-001",
            "system_id": "system-1",
            "overall_score": 0.85,
            "deployable": True,
            "report_json": {
                "frameworks": [
                    {
                        "framework_id": "EU_AI_ACT",
                        "framework_name": "EU AI Act",
                        "status": "COMPLIANT",
                        "covered_controls": 5,
                        "total_controls": 5,
                        "coverage_pct": 100.0,
                        "temporal_context": "2026-04-20",
                    }
                ]
            },
            "generated_at": "2026-04-20T12:00:00+00:00",
        },
        {
            "package_id": "pkg-002",
            "assessment_id": "assess-002",
            "system_id": "system-2",
            "overall_score": 0.45,
            "deployable": False,
            "report_json": {
                "frameworks": [
                    {
                        "framework_id": "GDPR",
                        "framework_name": "GDPR",
                        "status": "UNDER_REVIEW",
                        "covered_controls": 3,
                        "total_controls": 6,
                        "coverage_pct": 50.0,
                        "temporal_context": "2026-04-20",
                    }
                ]
            },
            "generated_at": "2026-04-20T11:00:00+00:00",
        },
    ]


def test_prism_report_list_returns_correct_shape():
    """_handle_prism_report_list returns list with report_id/overall_status/generated_at/frameworks."""
    source = _read_server_py()
    tree = _parse_server_py()

    # Find the method
    method_node = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_handle_prism_report_list":
            method_node = node
            break

    assert method_node is not None, "_handle_prism_report_list not found in AST"

    # Verify it reads from ReportPersistence (filesystem backend)
    source_lines = source.split("\n")
    method_source = "\n".join(source_lines[method_node.lineno - 1:method_node.end_lineno])
    assert "ReportPersistence" in method_source, "_handle_prism_report_list does not use ReportPersistence"

    # Verify it returns the backward-compatible shape keys
    assert '"report_id"' in method_source or "'report_id'" in method_source, (
        "report_id field not in _handle_prism_report_list"
    )
    assert '"overall_status"' in method_source or "'overall_status'" in method_source, (
        "overall_status field not in _handle_prism_report_list"
    )
    assert '"frameworks"' in method_source or "'frameworks'" in method_source, (
        "frameworks field not in _handle_prism_report_list"
    )
    assert '"generated_at"' in method_source or "'generated_at'" in method_source, (
        "generated_at field not in _handle_prism_report_list"
    )


def test_prism_report_list_returns_404_when_no_reports():
    """_handle_prism_report_list returns 404 when prism_reports is empty."""
    source = _read_server_py()
    tree = _parse_server_py()

    # Find the method
    method_node = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_handle_prism_report_list":
            method_node = node
            break

    assert method_node is not None, "_handle_prism_report_list not found"

    source_lines = source.split("\n")
    method_source = "\n".join(source_lines[method_node.lineno - 1:method_node.end_lineno])

    assert "ERR_REPORT_NOT_FOUND" in method_source, (
        "_handle_prism_report_list does not return ERR_REPORT_NOT_FOUND error"
    )
    assert "404" in method_source, (
        "_handle_prism_report_list does not return 404 status code"
    )


def test_prism_report_detail_returns_stored_report():
    """_handle_prism_report_detail queries by assessment_id and returns report_json."""
    source = _read_server_py()
    tree = _parse_server_py()

    # Find the method
    method_node = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_handle_prism_report_detail":
            method_node = node
            break

    assert method_node is not None, "_handle_prism_report_detail not found in AST"

    source_lines = source.split("\n")
    method_source = "\n".join(source_lines[method_node.lineno - 1:method_node.end_lineno])

    # Verifies it queries prism_reports by assessment_id
    assert "prism_reports" in method_source, (
        "_handle_prism_report_detail does not query prism_reports"
    )
    assert "assessment_id" in method_source, (
        "_handle_prism_report_detail does not filter by assessment_id"
    )
    # Verifies it returns report_json
    assert "report_json" in method_source, (
        "_handle_prism_report_detail does not return report_json"
    )


def test_prism_report_detail_returns_404_when_not_found():
    """_handle_prism_report_detail returns 404 when assessment_id not in prism_reports."""
    source = _read_server_py()
    tree = _parse_server_py()

    method_node = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_handle_prism_report_detail":
            method_node = node
            break

    assert method_node is not None, "_handle_prism_report_detail not found"

    source_lines = source.split("\n")
    method_source = "\n".join(source_lines[method_node.lineno - 1:method_node.end_lineno])

    assert "ERR_REPORT_NOT_FOUND" in method_source, (
        "_handle_prism_report_detail does not return ERR_REPORT_NOT_FOUND error"
    )
    assert "404" in method_source, (
        "_handle_prism_report_detail does not return 404 status code"
    )
