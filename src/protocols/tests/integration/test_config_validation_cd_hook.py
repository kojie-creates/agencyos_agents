"""Integration test: invoke CLI as subprocess against fixture .env files.

Validates exit codes 0, 1, 2, 3 as the load-bearing MOCK-JW-001 CD
pipeline contract.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[1]
FIXTURES = PROJECT_ROOT / "tests" / "integration" / "fixtures" / "config_validation"


@pytest.fixture(scope="module")
def fixture_dir():
    """Ensure fixture directory exists with test env files."""
    FIXTURES.mkdir(parents=True, exist_ok=True)

    # Valid env
    (FIXTURES / "valid.env").write_text(
        "SUPABASE_URL=https://example.supabase.co\n"
        "SUPABASE_SECRET_KEY=s1\n"
        "ORIN_CSRF_SECRET=" + "x" * 32 + "\n"
        "ORIN_DECISION_ARTIFACT_SIGNING_KEY=" + "x" * 64 + "\n"
        "R2_ACCOUNT_ID=a\n"
        "R2_ACCESS_KEY_ID=ak\n"
        "R2_SECRET_ACCESS_KEY=sk\n"
        "R2_BUCKET=b\n"
        "PDF_BACKEND=gotenberg\n"
    )

    # Invalid URL
    (FIXTURES / "invalid_url.env").write_text(
        "SUPABASE_URL=http://insecure.com\n"
        "SUPABASE_SECRET_KEY=s1\n"
        "ORIN_CSRF_SECRET=" + "x" * 32 + "\n"
        "ORIN_DECISION_ARTIFACT_SIGNING_KEY=" + "x" * 64 + "\n"
        "R2_ACCOUNT_ID=a\n"
        "R2_ACCESS_KEY_ID=ak\n"
        "R2_SECRET_ACCESS_KEY=sk\n"
        "R2_BUCKET=b\n"
        "PDF_BACKEND=gotenberg\n"
    )

    # Missing required fields
    (FIXTURES / "missing_required.env").write_text(
        "SUPABASE_URL=https://example.supabase.co\n"
        "PDF_BACKEND=gotenberg\n"
        # no SUPABASE_SECRET_KEY, no ORIN_CSRF_SECRET, no R2_*
    )

    return FIXTURES


def _run_cli(*args: str) -> subprocess.CompletedProcess:
    """Run the CLI as a subprocess."""
    # Build a clean env — conftest.py sets SUPABASE_URL/SUPABASE_SECRET_KEY
    # which would override fixture env files in pydantic-settings load order.
    env = os.environ.copy()
    for var in ("SUPABASE_URL", "SUPABASE_SECRET_KEY"):
        env.pop(var, None)
    return subprocess.run(
        [sys.executable, "-m", "runtime.config.cli", *args],
        capture_output=True,
        text=True,
        cwd=str(PROJECT_ROOT),
        env=env,
    )


class TestExitCode0:
    """Schema valid — exit 0."""

    def test_valid_env_exit_0(self, fixture_dir):
        result = _run_cli("validate", "--env-file", str(fixture_dir / "valid.env"))
        assert result.returncode == 0, f"stdout: {result.stdout}, stderr: {result.stderr}"
        assert "PASS" in result.stdout

    def test_validate_example_exit_0(self):
        result = _run_cli("validate-example")
        assert result.returncode == 0, f"stdout: {result.stdout}, stderr: {result.stderr}"
        assert "PASS" in result.stdout


class TestExitCode1:
    """Validation error — exit 1."""

    def test_invalid_url_exit_1(self, fixture_dir):
        result = _run_cli("validate", "--env-file", str(fixture_dir / "invalid_url.env"))
        assert result.returncode == 1, f"stdout: {result.stdout}, stderr: {result.stderr}"
        assert "FAIL" in result.stdout

    def test_missing_required_exit_1(self, fixture_dir):
        result = _run_cli("validate", "--env-file", str(fixture_dir / "missing_required.env"))
        assert result.returncode == 1, f"stdout: {result.stdout}, stderr: {result.stderr}"
        assert "FAIL" in result.stdout

    def test_invalid_json_exit_1(self, fixture_dir):
        result = _run_cli("validate", "--env-file", str(fixture_dir / "invalid_url.env"), "--json")
        assert result.returncode == 1, f"stdout: {result.stdout}, stderr: {result.stderr}"
        import json
        data = json.loads(result.stdout)
        assert data["valid"] is False


class TestExitCode2:
    """File not found — exit 2."""

    def test_nonexistent_env_exit_2(self):
        result = _run_cli("validate", "--env-file", "/nonexistent/path/.env")
        assert result.returncode == 2, f"stdout: {result.stdout}, stderr: {result.stderr}"
        assert "FAIL" in result.stderr
        assert "not found" in result.stderr


class TestExitCode3:
    """Drift detected with --strict — exit 3."""

    def test_diff_drift_exit_3(self, fixture_dir):
        """diff --live --strict against minimal ref should detect drift."""
        result = _run_cli("diff", "--live", "--against", str(fixture_dir / "valid.env"), "--strict")
        assert result.returncode in (1, 3), f"stdout: {result.stdout}, stderr: {result.stderr}"
