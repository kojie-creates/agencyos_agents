"""
Tests for WQ-UNI-338C: PRISM Report Persistence (DDL + write path).

Tests cover:
  - prism_reports DDL creates table
  - evf_prism_pipeline_jobs DDL creates table
  - persist_prism_package writes row and updates job to completed
  - persist_prism_package on error updates job to failed (no prism_reports written)
  - multiple packages for same assessment_id are allowed (1:N cardinality)

Supabase integration via tools.ticketing.default_client().
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

# Ensure project root on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.ticketing import default_client
from tools.ticketing.client import TicketingError
from tools.secret_loader import get_secret


# ---------------------------------------------------------------------------
# Supabase REST helpers (TicketingClient has no raw _request method)
# ---------------------------------------------------------------------------

def _sb_headers() -> dict:
    """Return Supabase REST headers from env."""
    key = get_secret("SUPABASE_SECRET_KEY")
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _sb_url() -> str:
    """Return Supabase REST base URL."""
    return get_secret("SUPABASE_URL").rstrip("/") + "/rest/v1/"


def _table_exists(schema: str, table: str) -> bool:
    """Check if a table exists in a given schema."""
    url = _sb_url() + "information_schema.tables"
    params = {"table_schema": f"eq.{schema}", "table_name": f"eq.{table}"}
    resp = httpx.get(url, headers=_sb_headers(), params=params)
    rows = resp.json()
    return len(rows) > 0


def _index_exists(schema: str, index_name: str) -> bool:
    """Check if an index exists."""
    url = _sb_url() + "pg_indexes"
    params = {"schemaname": f"eq.{schema}", "indexname": f"eq.{index_name}"}
    resp = httpx.get(url, headers=_sb_headers(), params=params)
    rows = resp.json()
    return len(rows) > 0


def _run_ddl_file(ddl_path: Path) -> None:
    """Run DDL file via Supabase RPC endpoint. Silently succeeds if already applied."""
    if not ddl_path.exists():
        pytest.skip(f"DDL file not found: {ddl_path}")
    sql = ddl_path.read_text()
    headers = _sb_headers()
    headers.pop("Content-Type", None)
    headers.pop("Accept", None)
    resp = httpx.post(
        get_secret("SUPABASE_URL").rstrip("/") + "/rest/v1/rpc",
        json={"sql": sql},
        headers=headers,
    )
    if resp.status_code >= 400 and "undefined function" not in resp.text:
        pass


def _sb_get(path: str, params: dict) -> httpx.Response:
    """Raw GET against a Supabase REST table."""
    return httpx.get(_sb_url() + path, headers=_sb_headers(), params=params)


def _sb_post(path: str, json_body: dict) -> httpx.Response:
    """Raw POST against a Supabase REST table."""
    return httpx.post(
        _sb_url() + path,
        headers=_sb_headers(),
        json=json_body,
    )


def _sb_delete(path: str, params: dict) -> httpx.Response:
    """Raw DELETE against a Supabase REST table."""
    headers = _sb_headers()
    headers["Prefer"] = "return=minimal"
    return httpx.delete(
        _sb_url() + path,
        headers=headers,
        params=params,
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def supabase_client():
    """Supabase client; skip if not configured."""
    try:
        client = default_client()
        client._get("tickets", params={"limit": "1"})
        return client
    except Exception:
        pytest.skip("SUPABASE_URL/SUPABASE_SECRET_KEY not configured or inaccessible")


@pytest.fixture
def test_prefix():
    """Unique per-session prefix for isolation."""
    return f"UNI338-{uuid.uuid4().hex[:8]}"


@pytest.fixture(autouse=True)
def cleanup_tables(test_prefix):
    """Teardown: delete test rows (tables are persistent across sessions)."""
    yield
    for table in ("prism_reports", "evf_prism_pipeline_jobs"):
        _sb_delete(table, {"assessment_id": f"like.{test_prefix}%"})


# ---------------------------------------------------------------------------
# DDL: prism_reports
# ---------------------------------------------------------------------------

def test_prism_reports_ddl_creates_table(test_prefix):
    """
    Verify prism_reports table can be created and exists.

    Runs the DDL migration, then verifies the table appears in
    information_schema and is accessible via REST.
    """
    ddl = Path(__file__).resolve().parents[2] / "supabase" / "migrations" / "uni338_prism_reports_ddl.sql"
    _run_ddl_file(ddl)

    assert _table_exists("public", "prism_reports"), \
        "prism_reports table not found in public schema"

    resp = _sb_get("prism_reports", {"limit": "0"})
    assert resp.status_code == 200, \
        f"prism_reports not accessible (status {resp.status_code})"


def test_prism_reports_indexes(test_prefix):
    """Verify indexes on prism_reports are created."""
    ddl = Path(__file__).resolve().parents[2] / "supabase" / "migrations" / "uni338_prism_reports_ddl.sql"
    _run_ddl_file(ddl)

    indexes = [
        "prism_reports_assessment_idx",
        "prism_reports_system_idx",
        "prism_reports_generated_at_idx",
    ]
    for idx in indexes:
        assert _index_exists("public", idx), \
            f"index {idx} not found"


# ---------------------------------------------------------------------------
# DDL: evf_prism_pipeline_jobs
# ---------------------------------------------------------------------------

def test_pipeline_jobs_ddl_creates_table(test_prefix):
    """
    Verify evf_prism_pipeline_jobs table can be created and exists.
    """
    ddl = Path(__file__).resolve().parents[2] / "supabase" / "migrations" / "uni338_evf_prism_pipeline_jobs_ddl.sql"
    _run_ddl_file(ddl)

    assert _table_exists("public", "evf_prism_pipeline_jobs"), \
        "evf_prism_pipeline_jobs table not found in public schema"

    resp = _sb_get("evf_prism_pipeline_jobs", {"limit": "0"})
    assert resp.status_code == 200, \
        f"evf_prism_pipeline_jobs not accessible (status {resp.status_code})"


# ---------------------------------------------------------------------------
# Write Path Tests
# ---------------------------------------------------------------------------

def _make_test_package_dict(package_id: str, system_id: str, overall_score: float) -> dict:
    """Build a minimal PRISMDecisionPackage-compatible dict for testing."""
    return {
        "package_id": package_id,
        "system_id": system_id,
        "domain_evaluations": [],
        "gaps": [],
        "remediation_actions": [],
        "overall_score": overall_score,
        "deployable": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _insert_job(job_id: str, assessment_id: str, session_id: str) -> None:
    """Insert a pipeline job row."""
    _sb_post("evf_prism_pipeline_jobs", {
        "job_id": job_id,
        "assessment_id": assessment_id,
        "session_id": session_id,
        "status": "queued",
    })


def _make_package_mock(package_id: str, system_id: str, overall_score: float):
    """
    Factory that produces a mock PRISMDecisionPackage-like object.
    Using a function factory (not inner class) to avoid class-body scope issues.
    """
    class MockPackage:
        def __init__(self, pid, sid, score):
            self.package_id = pid
            self.system_id = sid
            self.overall_score = score
            self.deployable = True
            self.generated_at = datetime.now(timezone.utc).isoformat()

        def to_dict(self):
            return _make_test_package_dict(self.package_id, self.system_id, self.overall_score)

    return MockPackage(package_id, system_id, overall_score)


def test_persist_prism_package_writes_row(test_prefix):
    """
    persist_prism_package writes a row to prism_reports.
    """
    from src.protocols.runtime.prism.api.pipeline_persister import persist_prism_package

    job_id = f"{test_prefix}-job-001"
    assessment_id = f"{test_prefix}-assess-001"
    session_id = f"{test_prefix}-session-001"
    package_id = f"{test_prefix}-pkg-001"
    system_id = f"{test_prefix}-sys-001"

    _insert_job(job_id, assessment_id, session_id)
    pkg = _make_package_mock(package_id, system_id, 0.85)

    result = persist_prism_package(
        job_id=job_id,
        assessment_id=assessment_id,
        package=pkg,
        report_type="initial",
    )

    assert result.package_id == package_id
    assert result.assessment_id == assessment_id
    assert result.job_id == job_id

    # Verify row exists in prism_reports
    resp = _sb_get("prism_reports", {"package_id": f"eq.{package_id}"})
    rows = resp.json()
    assert len(rows) == 1, f"Expected 1 row for package_id={package_id}, got {len(rows)}"
    assert rows[0]["assessment_id"] == assessment_id
    assert rows[0]["system_id"] == system_id
    assert rows[0]["deployable"] is True


def test_persist_prism_package_updates_job_status_to_completed(test_prefix):
    """
    After successful persist, evf_prism_pipeline_jobs status becomes 'completed'
    and package_id is set.
    """
    from src.protocols.runtime.prism.api.pipeline_persister import persist_prism_package

    job_id = f"{test_prefix}-job-002"
    assessment_id = f"{test_prefix}-assess-002"
    session_id = f"{test_prefix}-session-002"
    package_id = f"{test_prefix}-pkg-002"
    system_id = f"{test_prefix}-sys-002"

    _insert_job(job_id, assessment_id, session_id)
    pkg = _make_package_mock(package_id, system_id, 0.90)

    persist_prism_package(
        job_id=job_id,
        assessment_id=assessment_id,
        package=pkg,
    )

    # Verify job status
    resp = _sb_get("evf_prism_pipeline_jobs", {"job_id": f"eq.{job_id}"})
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["status"] == "completed"
    assert rows[0]["package_id"] == package_id
    assert rows[0]["completed_at"] is not None


def test_persist_prism_package_on_error_updates_job_to_failed(test_prefix):
    """
    When persist_prism_package fails, job status becomes 'failed' and
    prism_reports is NOT written.
    """
    from src.protocols.runtime.prism.api.pipeline_persister import (
        persist_prism_package,
        PipelinePersistError,
    )

    job_id = f"{test_prefix}-job-003"
    assessment_id = f"{test_prefix}-assess-003"
    session_id = f"{test_prefix}-session-003"
    system_id = f"{test_prefix}-sys-003"

    _insert_job(job_id, assessment_id, session_id)

    # BadPackage: package_id=None triggers Supabase primary-key violation
    _bad_pkg = _make_package_mock(None, system_id, 0.50)
    # Override to_dict to return null package_id
    orig_to_dict = _bad_pkg.to_dict
    def bad_to_dict():
        d = orig_to_dict()
        d["package_id"] = None
        return d
    _bad_pkg.to_dict = bad_to_dict
    # Force package.package_id to None so the code path sees the null value
    type(_bad_pkg).package_id = property(lambda self: None)

    error_raised = False
    try:
        persist_prism_package(
            job_id=job_id,
            assessment_id=assessment_id,
            package=_bad_pkg,
        )
    except PipelinePersistError:
        error_raised = True

    if not error_raised:
        pytest.fail("persist_prism_package did not raise PipelinePersistError on bad input")

    # Verify job is marked failed
    resp = _sb_get("evf_prism_pipeline_jobs", {"job_id": f"eq.{job_id}"})
    rows = resp.json()
    assert len(rows) == 1, f"job row missing; status={rows[0]['status'] if rows else 'none'}"
    assert rows[0]["status"] == "failed", \
        f"Expected status='failed', got {rows[0]['status']}"
    assert rows[0]["error"] is not None

    # Verify NO row in prism_reports (append-only, no partial writes)
    resp2 = _sb_get("prism_reports", {"system_id": f"eq.{system_id}"})
    rows2 = resp2.json()
    assert len(rows2) == 0, \
        f"Expected 0 prism_reports rows for failed write, got {len(rows2)}"


def test_multiple_packages_for_same_assessment_id_allowed(test_prefix):
    """
    1:N cardinality: multiple prism_reports rows may share the same assessment_id.
    This validates the design decision that assessment_id is NOT unique.
    """
    from src.protocols.runtime.prism.api.pipeline_persister import persist_prism_package

    assessment_id = f"{test_prefix}-assess-multi"
    session_id = f"{test_prefix}-session-multi"

    job1 = f"{test_prefix}-job-m1"
    job2 = f"{test_prefix}-job-m2"
    _insert_job(job1, assessment_id, session_id)
    _insert_job(job2, assessment_id, session_id)

    pkg1 = _make_package_mock(f"{test_prefix}-pkg-multi-1", f"{test_prefix}-sys-multi", 0.80)
    pkg2 = _make_package_mock(f"{test_prefix}-pkg-multi-2", f"{test_prefix}-sys-multi", 0.95)

    persist_prism_package(job_id=job1, assessment_id=assessment_id, package=pkg1)
    persist_prism_package(job_id=job2, assessment_id=assessment_id, package=pkg2)

    # Verify two rows in prism_reports with the same assessment_id
    resp = _sb_get("prism_reports", {"assessment_id": f"eq.{assessment_id}"})
    rows = resp.json()
    assert len(rows) == 2, \
        f"Expected 2 rows for assessment_id={assessment_id}, got {len(rows)}"
    package_ids = {r["package_id"] for r in rows}
    assert f"{test_prefix}-pkg-multi-1" in package_ids
    assert f"{test_prefix}-pkg-multi-2" in package_ids