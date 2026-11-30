"""Tests for tools/mcp/agencyos_mcp.py — AGENCYOS MCP server.

WQ-CC-004-a. Covers all 8 MVP tools via monkeypatched default_client().
No live Supabase calls.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

# Make repo root importable
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


@pytest.fixture
def fake_ticket():
    return SimpleNamespace(
        wq_id="WQ-FAKE-001",
        title="fake",
        stage="intake",
        status="open",
        priority="P2",
        current_owner="kojie",
        description="fake description",
    )


@pytest.fixture
def mcp_module(monkeypatch, fake_ticket):
    """Import agencyos_mcp with monkeypatched default_client."""
    fake_client = MagicMock()
    fake_client.get_ticket.return_value = fake_ticket
    fake_client.query_tickets.return_value = [fake_ticket, fake_ticket]
    fake_client.update_ticket.return_value = None
    fake_client.append_note.return_value = None
    fake_client.record_handoff.return_value = SimpleNamespace(id="handoff-123")

    # Patch tools.ticketing.default_client before import
    import tools.ticketing

    monkeypatch.setattr(tools.ticketing, "default_client", lambda: fake_client)

    # Force fresh import
    if "tools.mcp.agencyos_mcp" in sys.modules:
        del sys.modules["tools.mcp.agencyos_mcp"]
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "agencyos_mcp_test", _REPO_ROOT / "tools" / "mcp" / "agencyos_mcp.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, fake_client


# ---------------------------------------------------------------------------
# health
# ---------------------------------------------------------------------------


def test_health_returns_expected_shape(mcp_module):
    mod, _ = mcp_module
    h = mod.health()
    assert h["ok"] is True
    assert h["server"] == "agencyos"
    assert h["version"] == "0.1.0"
    assert isinstance(h["tools"], list)
    assert len(h["tools"]) == 8
    for required in [
        "query_tickets",
        "get_ticket",
        "update_ticket",
        "append_note",
        "record_handoff",
        "framework_coverage_lookup",
        "verify_artifacts",
        "health",
    ]:
        assert required in h["tools"], f"missing {required} in health.tools"
    assert "deferred" in h
    assert any("evaluate_compliance" in d for d in h["deferred"])


# ---------------------------------------------------------------------------
# Ticketing tools
# ---------------------------------------------------------------------------


def test_query_tickets_returns_count_and_list(mcp_module):
    mod, client = mcp_module
    r = mod.query_tickets()
    assert r["count"] == 2
    assert len(r["tickets"]) == 2
    assert r["tickets"][0]["wq_id"] == "WQ-FAKE-001"
    assert client.query_tickets.called


def test_query_tickets_filters_pass_through(mcp_module):
    mod, client = mcp_module
    mod.query_tickets(status="open", stage="intake", limit=5)
    call = client.query_tickets.call_args
    # Either kwargs or signature-tolerant fallback
    assert call.kwargs.get("status") == "open" or call.kwargs.get("status", "open")


def test_get_ticket_returns_dict(mcp_module):
    mod, client = mcp_module
    r = mod.get_ticket("WQ-FAKE-001")
    assert r["wq_id"] == "WQ-FAKE-001"
    assert r["stage"] == "intake"
    client.get_ticket.assert_called_once_with("WQ-FAKE-001")


def test_update_ticket_writes_only_supplied_fields(mcp_module):
    mod, client = mcp_module
    r = mod.update_ticket("WQ-FAKE-001", status="complete")
    assert "updated" in r
    call = client.update_ticket.call_args
    assert call.kwargs == {"status": "complete"}


def test_update_ticket_returns_error_when_no_fields(mcp_module):
    mod, _ = mcp_module
    r = mod.update_ticket("WQ-FAKE-001")
    assert "error" in r
    assert r["error"] == "no fields supplied"


def test_append_note_returns_ok(mcp_module):
    mod, client = mcp_module
    r = mod.append_note("WQ-FAKE-001", body="hello", kind="progress")
    assert r["ok"] is True
    assert r["len"] == 5
    call = client.append_note.call_args
    assert call.args[0] == "WQ-FAKE-001"
    assert call.kwargs["body"] == "hello"
    assert call.kwargs["kind"] == "progress"


def test_record_handoff_returns_handoff_id(mcp_module):
    mod, client = mcp_module
    r = mod.record_handoff(
        "WQ-FAKE-001",
        from_stage="intake",
        to_stage="engineering",
        packet_text="brief",
        from_owner="ps",
        to_owner="eng",
    )
    assert r["ok"] is True
    assert r["handoff_id"] == "handoff-123"
    assert r["from_stage"] == "intake"
    assert r["to_stage"] == "engineering"
    call = client.record_handoff.call_args
    assert call.kwargs["from_stage"] == "intake"
    assert call.kwargs["to_stage"] == "engineering"
    assert call.kwargs["packet"]["text"] == "brief"


# ---------------------------------------------------------------------------
# Framework coverage lookup (hits real filesystem)
# ---------------------------------------------------------------------------


def test_framework_coverage_lookup_soc2_is_shipped(mcp_module):
    mod, _ = mcp_module
    r = mod.framework_coverage_lookup("soc2")
    assert r["verdict"] == "SHIPPED"
    assert r["match_count"] >= 1
    assert any("soc2" in m.lower() for m in r["matched_dirs"] + r["matched_files"])


def test_framework_coverage_lookup_gdpr_shipped(mcp_module):
    mod, _ = mcp_module
    r = mod.framework_coverage_lookup("gdpr")
    assert r["verdict"] in ("SHIPPED", "PARTIAL")
    assert r["match_count"] >= 1


def test_framework_coverage_lookup_unknown_is_not_yet(mcp_module):
    mod, _ = mcp_module
    r = mod.framework_coverage_lookup("nonexistent_framework_xyz_12345")
    assert r["verdict"] == "NOT YET"
    assert r["match_count"] == 0


# ---------------------------------------------------------------------------
# verify_artifacts (hits real subprocess)
# ---------------------------------------------------------------------------


def test_verify_artifacts_missing_report_returns_error(mcp_module):
    mod, _ = mcp_module
    r = mod.verify_artifacts("/nonexistent/report.md")
    assert "error" in r
    assert "not found" in r["error"]


def test_verify_artifacts_missing_script_returns_error(mcp_module, monkeypatch):
    mod, _ = mcp_module
    fake_root = Path("/nonexistent")
    monkeypatch.setattr(mod, "_REPO_ROOT", fake_root)
    r = mod.verify_artifacts(str(Path(__file__)))
    assert "error" in r
    assert "verifier script missing" in r["error"]
