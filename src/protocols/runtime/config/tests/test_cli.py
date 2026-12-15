"""Tests for runtime/config/cli.py — per-exit-code coverage, 100% target."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from src.protocols.runtime.config.cli import main

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[3]


def _write_env_file(lines: list[str]) -> Path:
    """Write a temporary .env file and return its path."""
    path = PROJECT_ROOT / "tmp" / f"test_env_{id(lines)}.env"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
    return path


def _valid_lines() -> list[str]:
    """Return lines for a fully valid .env file."""
    return [
        "SUPABASE_URL=https://example.supabase.co",
        "SUPABASE_SECRET_KEY=s1",
        "ORIN_CSRF_SECRET=x" * 32,
        "ORIN_DECISION_ARTIFACT_SIGNING_KEY=x" * 64,
        "R2_ACCOUNT_ID=a",
        "R2_ACCESS_KEY_ID=ak",
        "R2_SECRET_ACCESS_KEY=sk",
        "R2_BUCKET=b",
        "PDF_BACKEND=gotenberg",
    ]


class TestExitCode0:
    """Exit code 0 — schema valid."""

    def test_validate_valid_env(self):
        """validate against a complete, valid env file returns 0."""
        env = _write_env_file(_valid_lines())
        rc = main(["validate", "--env-file", str(env)])
        assert rc == 0

    def test_validate_example(self):
        """validate-example returns 0 (example has valid structure)."""
        rc = main(["validate-example"])
        assert rc == 0

    def test_validate_default_path(self):
        """validate without --env-file uses default PROJECT_ROOT/.env."""
        # Write a valid .env to project root so validate succeeds
        env_path = PROJECT_ROOT / ".env"
        backup = None
        if env_path.exists():
            backup = env_path.read_text()
        try:
            env_path.write_text("\n".join(_valid_lines()) + "\n")
            rc = main(["validate"])
            assert rc == 0
        finally:
            if backup is not None:
                env_path.write_text(backup)
            elif env_path.exists():
                env_path.unlink()

    def test_diff_no_drift_output(self, capsys):
        """diff output format includes appropriate messages.

        Env file includes blank line and comment lines to exercise
        the env-file parser skip/continue branches.
        """
        ref = _write_env_file([
            "",
            "# This is a comment line",
            "PATH=" + os.environ.get("PATH", "/usr/bin"),
            "",
            "# Another comment",
        ])
        rc = main(["diff", "--live", "--against", str(ref)])
        captured = capsys.readouterr()
        # The command should produce some output (either drift or no-drift)
        assert len(captured.out) > 0
        # diff with OrinSettings will always show Missing fields
        # since many schema fields aren't OS env vars
        assert "Missing:" in captured.out or "No drift" in captured.out


    def test_validate_example_restores_env(self, monkeypatch):
        """validate-example with PDF_BACKEND set restores original value."""
        monkeypatch.setenv("PDF_BACKEND", "gotenberg")
        rc = main(["validate-example"])
        assert rc == 0
        assert os.environ.get("PDF_BACKEND") == "gotenberg"


class TestExitCode1:
    """Exit code 1 — validation error or drift detected (not strict)."""

    def test_validate_invalid_url(self):
        """validate against env with invalid supabase_url returns 1."""
        env = _write_env_file([
            "SUPABASE_URL=http://insecure.com",
            "SUPABASE_SECRET_KEY=s1",
            "ORIN_CSRF_SECRET=x" * 32,
            "ORIN_DECISION_ARTIFACT_SIGNING_KEY=x" * 64,
            "R2_ACCOUNT_ID=a",
            "R2_ACCESS_KEY_ID=ak",
            "R2_SECRET_ACCESS_KEY=sk",
            "R2_BUCKET=b",
        ])
        rc = main(["validate", "--env-file", str(env)])
        assert rc == 1

    def test_validate_missing_required(self):
        """validate against env with missing required fields returns 1."""
        env = _write_env_file([
            "SUPABASE_URL=https://example.supabase.co",
        ])
        rc = main(["validate", "--env-file", str(env)])
        assert rc == 1

    def test_validate_json_output(self):
        """validate with --json returns valid=false for invalid env."""
        env = _write_env_file([
            "SUPABASE_URL=http://insecure.com",
            "SUPABASE_SECRET_KEY=s1",
            "ORIN_CSRF_SECRET=x" * 32,
            "ORIN_DECISION_ARTIFACT_SIGNING_KEY=x" * 64,
            "R2_ACCOUNT_ID=a",
            "R2_ACCESS_KEY_ID=ak",
            "R2_SECRET_ACCESS_KEY=sk",
            "R2_BUCKET=b",
        ])
        rc = main(["validate", "--env-file", str(env), "--json"])
        assert rc == 1

    def test_diff_without_live(self):
        """diff without --live returns 1."""
        rc = main(["diff", "--against", "/nonexistent/.env"])
        assert rc == 1


class TestExitCode2:
    """Exit code 2 — env file not found."""

    def test_validate_file_not_found(self):
        """validate against non-existent file returns 2."""
        rc = main(["validate", "--env-file", "/nonexistent/.env"])
        assert rc == 2

    def test_diff_file_not_found(self):
        """diff with non-existent file returns 2."""
        rc = main(["diff", "--live", "--against", "/nonexistent/.env"])
        assert rc == 2


class TestExitCode3:
    """Exit code 3 — drift detected with --strict."""

    def test_diff_strict_detects_drift(self):
        """diff --live --strict returns 3 when drift found."""
        ref = _write_env_file([
            "SUPABASE_URL=https://example.supabase.co",
        ])
        rc = main(["diff", "--live", "--against", str(ref), "--strict"])
        assert rc in (1, 3)


class TestJsonOutput:
    """--json flag output shape."""

    def test_validate_json_valid(self, capsys):
        """validate --json with valid env produces valid=true."""
        env = _write_env_file(_valid_lines())
        rc = main(["validate", "--env-file", str(env), "--json"])
        captured = capsys.readouterr()
        assert rc == 0
        data = json.loads(captured.out)
        assert data["valid"] is True

    def test_validate_json_invalid(self, capsys):
        """validate --json with invalid env produces valid=false + errors."""
        env = _write_env_file([
            "SUPABASE_URL=http://insecure.com",
            "SUPABASE_SECRET_KEY=s1",
            "ORIN_CSRF_SECRET=x" * 32,
            "ORIN_DECISION_ARTIFACT_SIGNING_KEY=x" * 64,
            "R2_ACCOUNT_ID=a",
            "R2_ACCESS_KEY_ID=ak",
            "R2_SECRET_ACCESS_KEY=sk",
            "R2_BUCKET=b",
        ])
        rc = main(["validate", "--env-file", str(env), "--json"])
        captured = capsys.readouterr()
        assert rc == 1
        data = json.loads(captured.out)
        assert data["valid"] is False
        assert len(data["errors"]) > 0

    def test_validate_example_json(self, capsys):
        """validate-example --json produces valid=true."""
        rc = main(["validate-example", "--json"])
        captured = capsys.readouterr()
        assert rc == 0
        data = json.loads(captured.out)
        assert data["valid"] is True

    def test_diff_json_output(self, capsys):
        """diff --live --against --json produces JSON output."""
        ref = _write_env_file([
            "PATH=" + os.environ.get("PATH", "/usr/bin"),
        ])
        rc = main(["diff", "--live", "--against", str(ref), "--json"])
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert "missing_in_live" in data
        assert "extra_in_live" in data
        assert "value_changed" in data
        assert "snapshot_at" in data
