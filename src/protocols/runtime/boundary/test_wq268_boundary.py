"""
Tests for WQ-268: Execution Boundary Enforcement Reporting.

Covers:
- BoundaryVerdict enum values
- BoundaryCheckRecord construction and immutability
- BoundaryEnforcementWriter.write() happy path
- BoundaryEnforcementWriter.write() fire-and-forget on log failure
- BoundaryEnforcementWriter.record_check() convenience method
- BoundaryReporter.get_summary() with enforced, violated, not_applicable checks
- BoundaryReporter.get_summary() unknown when no events
- BoundaryReporter.get_summary() overall_verdict priority (violated wins)
- BoundaryReporter.get_all_decision_ids()
- Multiple decision_ids are independent
- checked_at defaults to UTC now when not provided
- Detail field is optional (None)
- BoundaryDecisionSummary fields are correct
- counts are accurate across mixed verdicts
- log read failure returns safe empty summary
"""

from __future__ import annotations

import sys
import os
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch
import tempfile
import pytest

# Resolve repo root so runtime.* imports work
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src.protocols.runtime.boundary.schema import BoundaryVerdict, BoundaryCheckRecord
from src.protocols.runtime.boundary.writer import BoundaryEnforcementWriter
from src.protocols.runtime.boundary.reporter import BoundaryReporter, BoundaryDecisionSummary
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_log(tmp_path: Path) -> ImmutableEventLog:
    return ImmutableEventLog(tmp_path / "boundary_test.jsonl")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------

def test_boundary_verdict_values():
    assert BoundaryVerdict.enforced.value == "enforced"
    assert BoundaryVerdict.violated.value == "violated"
    assert BoundaryVerdict.not_applicable.value == "not_applicable"


def test_boundary_verdict_enum_members():
    members = {v.value for v in BoundaryVerdict}
    assert members == {"enforced", "violated", "not_applicable"}


def test_boundary_check_record_is_frozen():
    rec = BoundaryCheckRecord(
        decision_id="d1",
        boundary_type="execution",
        verdict=BoundaryVerdict.enforced,
        detail="ok",
        checked_at=_utc_now(),
    )
    with pytest.raises((AttributeError, TypeError)):
        rec.decision_id = "other"  # type: ignore[misc]


def test_boundary_check_record_none_detail():
    rec = BoundaryCheckRecord(
        decision_id="d2",
        boundary_type="scope",
        verdict=BoundaryVerdict.not_applicable,
        detail=None,
        checked_at=_utc_now(),
    )
    assert rec.detail is None


def test_boundary_check_record_fields():
    ts = _utc_now()
    rec = BoundaryCheckRecord(
        decision_id="dec-abc",
        boundary_type="authorization",
        verdict=BoundaryVerdict.violated,
        detail="unauthorized action",
        checked_at=ts,
    )
    assert rec.decision_id == "dec-abc"
    assert rec.boundary_type == "authorization"
    assert rec.verdict == BoundaryVerdict.violated
    assert rec.detail == "unauthorized action"
    assert rec.checked_at == ts


# ---------------------------------------------------------------------------
# BoundaryEnforcementWriter tests
# ---------------------------------------------------------------------------

def test_writer_write_happy_path(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    rec = BoundaryCheckRecord(
        decision_id="dec-1",
        boundary_type="execution",
        verdict=BoundaryVerdict.enforced,
        detail=None,
        checked_at=_utc_now(),
    )
    writer.write(rec)
    events = log.get_events(trace_id="dec-1")
    assert len(events) == 1
    assert events[0].event_type == "boundary_check"
    assert events[0].payload["decision_id"] == "dec-1"
    assert events[0].payload["verdict"] == "enforced"


def test_writer_write_fire_and_forget_on_failure():
    broken_log = MagicMock()
    broken_log.append_event.side_effect = RuntimeError("disk full")
    writer = BoundaryEnforcementWriter(event_log=broken_log)
    rec = BoundaryCheckRecord(
        decision_id="dec-fail",
        boundary_type="execution",
        verdict=BoundaryVerdict.enforced,
        detail=None,
        checked_at=_utc_now(),
    )
    # Must not raise
    writer.write(rec)


def test_writer_record_check_returns_record(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    rec = writer.record_check(
        decision_id="dec-2",
        boundary_type="scope",
        verdict=BoundaryVerdict.violated,
        detail="out of scope",
    )
    assert isinstance(rec, BoundaryCheckRecord)
    assert rec.decision_id == "dec-2"
    assert rec.verdict == BoundaryVerdict.violated


def test_writer_record_check_defaults_checked_at(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    before = _utc_now()
    rec = writer.record_check(
        decision_id="dec-3",
        boundary_type="execution",
        verdict=BoundaryVerdict.enforced,
    )
    after = _utc_now()
    assert before <= rec.checked_at <= after


def test_writer_record_check_persists_event(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    writer.record_check("dec-4", "execution", BoundaryVerdict.not_applicable)
    events = log.get_events(trace_id="dec-4")
    assert len(events) == 1
    assert events[0].payload["verdict"] == "not_applicable"


# ---------------------------------------------------------------------------
# BoundaryReporter tests
# ---------------------------------------------------------------------------

def test_reporter_summary_no_events(tmp_path):
    log = _make_log(tmp_path)
    reporter = BoundaryReporter(event_log=log)
    summary = reporter.get_summary("nonexistent")
    assert summary.total_checks == 0
    assert summary.overall_verdict == "unknown"
    assert summary.enforced_count == 0
    assert summary.violated_count == 0
    assert summary.not_applicable_count == 0


def test_reporter_summary_enforced(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    writer.record_check("dec-e", "execution", BoundaryVerdict.enforced)
    reporter = BoundaryReporter(event_log=log)
    summary = reporter.get_summary("dec-e")
    assert summary.total_checks == 1
    assert summary.enforced_count == 1
    assert summary.overall_verdict == "enforced"


def test_reporter_summary_violated(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    writer.record_check("dec-v", "authorization", BoundaryVerdict.violated, detail="denied")
    reporter = BoundaryReporter(event_log=log)
    summary = reporter.get_summary("dec-v")
    assert summary.violated_count == 1
    assert summary.overall_verdict == "violated"


def test_reporter_summary_violated_wins_over_enforced(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    writer.record_check("dec-mix", "execution", BoundaryVerdict.enforced)
    writer.record_check("dec-mix", "scope", BoundaryVerdict.violated)
    reporter = BoundaryReporter(event_log=log)
    summary = reporter.get_summary("dec-mix")
    assert summary.overall_verdict == "violated"
    assert summary.enforced_count == 1
    assert summary.violated_count == 1
    assert summary.total_checks == 2


def test_reporter_summary_counts_accurate(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    writer.record_check("dec-cnt", "execution", BoundaryVerdict.enforced)
    writer.record_check("dec-cnt", "scope", BoundaryVerdict.enforced)
    writer.record_check("dec-cnt", "authorization", BoundaryVerdict.not_applicable)
    reporter = BoundaryReporter(event_log=log)
    summary = reporter.get_summary("dec-cnt")
    assert summary.enforced_count == 2
    assert summary.not_applicable_count == 1
    assert summary.violated_count == 0
    assert summary.total_checks == 3


def test_reporter_multiple_decisions_independent(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    writer.record_check("dec-A", "execution", BoundaryVerdict.enforced)
    writer.record_check("dec-B", "scope", BoundaryVerdict.violated)
    reporter = BoundaryReporter(event_log=log)
    sumA = reporter.get_summary("dec-A")
    sumB = reporter.get_summary("dec-B")
    assert sumA.overall_verdict == "enforced"
    assert sumB.overall_verdict == "violated"
    assert sumA.total_checks == 1
    assert sumB.total_checks == 1


def test_reporter_get_all_decision_ids(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    writer.record_check("dec-X", "execution", BoundaryVerdict.enforced)
    writer.record_check("dec-Y", "scope", BoundaryVerdict.not_applicable)
    reporter = BoundaryReporter(event_log=log)
    ids = reporter.get_all_decision_ids()
    assert "dec-X" in ids
    assert "dec-Y" in ids


def test_reporter_read_failure_returns_safe_summary():
    broken_log = MagicMock()
    broken_log.get_events.side_effect = RuntimeError("read error")
    reporter = BoundaryReporter(event_log=broken_log)
    summary = reporter.get_summary("dec-broken")
    assert summary.total_checks == 0
    assert summary.overall_verdict == "unknown"


def test_reporter_summary_checks_ordered_by_checked_at(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    t1 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    writer.write(BoundaryCheckRecord("dec-ord", "execution", BoundaryVerdict.enforced, None, t2))
    writer.write(BoundaryCheckRecord("dec-ord", "scope", BoundaryVerdict.enforced, None, t1))
    reporter = BoundaryReporter(event_log=log)
    summary = reporter.get_summary("dec-ord")
    assert summary.checks[0].checked_at == t1
    assert summary.checks[1].checked_at == t2


def test_violated_wins_over_not_applicable(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    writer.record_check("dec-vna", "execution", BoundaryVerdict.violated)
    writer.record_check("dec-vna", "scope", BoundaryVerdict.not_applicable)
    reporter = BoundaryReporter(event_log=log)
    summary = reporter.get_summary("dec-vna")
    assert summary.overall_verdict == "violated"


def test_violated_wins_all_three(tmp_path):
    log = _make_log(tmp_path)
    writer = BoundaryEnforcementWriter(event_log=log)
    writer.record_check("dec-all3", "execution", BoundaryVerdict.enforced)
    writer.record_check("dec-all3", "scope", BoundaryVerdict.violated)
    writer.record_check("dec-all3", "authorization", BoundaryVerdict.not_applicable)
    reporter = BoundaryReporter(event_log=log)
    summary = reporter.get_summary("dec-all3")
    assert summary.overall_verdict == "violated"


# ---------------------------------------------------------------------------
# HTTP endpoint tests (TestClient)
# ---------------------------------------------------------------------------

import importlib
import uuid as _uuid_mod

@pytest.fixture(scope="module")
def boundary_api_client(tmp_path_factory):
    """Create a TestClient with a patched token and return (client, main_mod)."""
    tmp = tmp_path_factory.mktemp("boundary_api")
    os.environ["INNERLIGHT_API_TOKEN"] = "test-boundary-token"
    import tools.mcp.server.main as _main_mod
    _main_mod._INNERLIGHT_API_TOKEN = "test-boundary-token"
    from fastapi.testclient import TestClient
    client = TestClient(_main_mod.app, raise_server_exceptions=False)
    yield client, _main_mod


class TestBoundaryEndpoint:

    def test_boundary_endpoint_401(self, boundary_api_client):
        client, _ = boundary_api_client
        resp = client.get("/api/boundary/some-decision-id")
        assert resp.status_code == 401

    def test_boundary_endpoint_401_wrong_token(self, boundary_api_client):
        client, _ = boundary_api_client
        resp = client.get(
            "/api/boundary/some-decision-id",
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert resp.status_code == 401

    def test_boundary_endpoint_404(self, boundary_api_client):
        client, _ = boundary_api_client
        resp = client.get(
            "/api/boundary/nonexistent-decision-id",
            headers={"Authorization": "Bearer test-boundary-token"},
        )
        assert resp.status_code == 404

    def test_boundary_endpoint_200(self, boundary_api_client, tmp_path):
        client, _main_mod = boundary_api_client
        # Pre-populate _BOUNDARY_REPORTER via its underlying writer
        dec_id = "dec-http-200-" + str(_uuid_mod.uuid4())[:8]
        writer = BoundaryEnforcementWriter(event_log=_main_mod._BOUNDARY_LOG)
        writer.record_check(dec_id, "execution", BoundaryVerdict.enforced)
        resp = client.get(
            f"/api/boundary/{dec_id}",
            headers={"Authorization": "Bearer test-boundary-token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "overall_verdict" in data
        assert data["overall_verdict"] == "enforced"
