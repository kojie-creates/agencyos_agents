"""
WQ-192 — Tests for environment parity wiring into /debug output.

Validates:
  1. Debug output includes an "Environment parity" section.
  2. Parity failures surface as informational text, never as exceptions.
"""

import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path

from src.protocols.runtime.entry.runtime_entrypoint_wired import (
    _environment_parity_section,
)
from src.protocols.runtime.diagnostics.environment_parity import (
    EnvironmentParity,
    ParityResult,
    Mismatch,
)


# ---------------------------------------------------------------------------
# Test 1: debug output includes environment parity section
# ---------------------------------------------------------------------------

class TestDebugIncludesParitySection:
    """The _environment_parity_section helper must return a string
    containing 'Environment parity' regardless of check outcome."""

    def test_section_header_present_when_config_missing(self):
        """When no config.yaml exists, section still appears with skip note."""
        with patch.object(Path, "exists", return_value=False):
            output = _environment_parity_section()
        assert "Environment parity" in output
        assert "skipped" in output

    def test_section_header_present_on_pass(self):
        """When parity check passes, section shows pass status."""
        fake_result = ParityResult(
            ok=True,
            mismatches=[],
            observations={"python_version": "3.12.0", "config_accessible": True},
        )
        with patch.object(EnvironmentParity, "check", return_value=fake_result):
            with patch.object(Path, "exists", return_value=True):
                output = _environment_parity_section()
        assert "Environment parity" in output
        assert "pass" in output

    def test_section_shows_failure_details(self):
        """When parity check finds mismatches, they appear in output."""
        fake_result = ParityResult(
            ok=False,
            mismatches=[
                Mismatch(
                    check="python_version",
                    expected=">= 3.10",
                    actual="3.9",
                    blocking=True,
                ),
                Mismatch(
                    check="outputs_dir_exists",
                    expected="outputs dir exists: /tmp/out",
                    actual="directory not found",
                    blocking=False,
                ),
            ],
            observations={
                "python_version": "3.9.1",
                "config_accessible": True,
                "outputs_dir": "/tmp/out",
            },
        )
        with patch.object(EnvironmentParity, "check", return_value=fake_result):
            with patch.object(Path, "exists", return_value=True):
                output = _environment_parity_section()
        assert "Environment parity" in output
        assert "fail" in output
        assert "[BLOCKING]" in output
        assert "[WARNING]" in output
        assert "python_version" in output


# ---------------------------------------------------------------------------
# Test 2: parity failure is info, never exception
# ---------------------------------------------------------------------------

class TestParityFailureNonBlocking:
    """Environment parity failures must never raise exceptions from the
    debug render path."""

    def test_check_exception_caught_gracefully(self):
        """If EnvironmentParity.check() raises, section returns skip text."""
        with patch.object(
            EnvironmentParity, "check", side_effect=RuntimeError("boom")
        ):
            with patch.object(Path, "exists", return_value=True):
                output = _environment_parity_section()
        assert "Environment parity" in output
        assert "skipped" in output
        assert "RuntimeError" in output

    def test_import_error_caught_gracefully(self):
        """If yaml is missing or similar import issue, no exception escapes."""
        with patch.object(
            EnvironmentParity, "__init__", side_effect=ImportError("no yaml")
        ):
            with patch.object(Path, "exists", return_value=True):
                output = _environment_parity_section()
        assert "Environment parity" in output
        assert "skipped" in output

    def test_blocking_mismatch_does_not_raise(self):
        """Even with blocking mismatches, the section returns text, not exception."""
        fake_result = ParityResult(
            ok=False,
            mismatches=[
                Mismatch(
                    check="config_keys",
                    expected="keys present: ['model', 'max_tokens_per_turn']",
                    actual="missing keys: ['model']",
                    blocking=True,
                ),
            ],
            observations={"config_accessible": True},
        )
        with patch.object(EnvironmentParity, "check", return_value=fake_result):
            with patch.object(Path, "exists", return_value=True):
                # Must not raise
                output = _environment_parity_section()
        assert "Environment parity" in output
        assert "fail" in output
        assert "[BLOCKING]" in output
