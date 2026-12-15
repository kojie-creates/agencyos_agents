"""
Unit tests for WQ-358: EnvironmentRecorder.

Validates that:
  - record() returns all required keys
  - all values are JSON-serialisable (str or None)
  - git_sha is sourced from ORIN_GIT_SHA, then GIT_SHA, then None
  - the module is importable from the package-level __init__.py
  - the recorder is stateless (two instances produce identical output
    for identical environments)
"""

from __future__ import annotations

import json
import os
import sys
import platform

import pytest

from src.protocols.runtime.determinism import EnvironmentRecorder
from src.protocols.runtime.determinism.environment_recorder import EnvironmentRecorder as DirectImport


# ---------------------------------------------------------------------------
# Required-key contract
# ---------------------------------------------------------------------------

REQUIRED_KEYS = {
    "python_version",
    "python_executable",
    "platform_system",
    "platform_release",
    "platform_version",
    "machine",
    "git_sha",
}


class TestEnvironmentRecorderKeys:
    def setup_method(self):
        self.recorder = EnvironmentRecorder()

    def test_returns_all_required_keys(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = self.recorder.record()
        assert REQUIRED_KEYS == set(result.keys())

    def test_no_extra_keys(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = self.recorder.record()
        assert set(result.keys()) == REQUIRED_KEYS

    def test_result_is_json_serialisable(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = self.recorder.record()
        # Must not raise
        serialised = json.dumps(result)
        assert isinstance(serialised, str)


# ---------------------------------------------------------------------------
# Field value correctness
# ---------------------------------------------------------------------------

class TestEnvironmentRecorderValues:
    def setup_method(self):
        self.recorder = EnvironmentRecorder()

    def test_python_version_matches_platform(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = self.recorder.record()
        assert result["python_version"] == platform.python_version()

    def test_python_executable_matches_sys(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = self.recorder.record()
        assert result["python_executable"] == sys.executable

    def test_platform_system_matches(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = self.recorder.record()
        assert result["platform_system"] == platform.system()

    def test_platform_release_matches(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = self.recorder.record()
        assert result["platform_release"] == platform.release()

    def test_machine_matches(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = self.recorder.record()
        assert result["machine"] == platform.machine()

    def test_all_string_values_are_str(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = self.recorder.record()
        for key in REQUIRED_KEYS - {"git_sha"}:
            assert isinstance(result[key], str), f"Expected str for {key}, got {type(result[key])}"


# ---------------------------------------------------------------------------
# git_sha resolution
# ---------------------------------------------------------------------------

class TestGitShaResolution:
    def setup_method(self):
        self.recorder = EnvironmentRecorder()

    def test_git_sha_none_when_both_absent(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = self.recorder.record()
        assert result["git_sha"] is None

    def test_git_sha_uses_orin_git_sha_first(self, monkeypatch):
        monkeypatch.setenv("ORIN_GIT_SHA", "abc123")
        monkeypatch.setenv("GIT_SHA", "xyz999")
        result = self.recorder.record()
        assert result["git_sha"] == "abc123"

    def test_git_sha_falls_back_to_git_sha(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.setenv("GIT_SHA", "deadbeef")
        result = self.recorder.record()
        assert result["git_sha"] == "deadbeef"

    def test_git_sha_is_none_when_orin_git_sha_set_to_empty(self, monkeypatch):
        monkeypatch.setenv("ORIN_GIT_SHA", "")
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = self.recorder.record()
        # Empty string is falsy — should resolve to None
        assert result["git_sha"] is None


# ---------------------------------------------------------------------------
# Statelessness
# ---------------------------------------------------------------------------

class TestStatelessness:
    def test_two_instances_produce_identical_output(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        r1 = EnvironmentRecorder()
        r2 = EnvironmentRecorder()
        assert r1.record() == r2.record()

    def test_repeated_calls_produce_identical_output(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        recorder = EnvironmentRecorder()
        assert recorder.record() == recorder.record()


# ---------------------------------------------------------------------------
# Package-level import
# ---------------------------------------------------------------------------

class TestPackageImport:
    def test_importable_from_package(self):
        # Already imported at top — just verify the type
        assert EnvironmentRecorder is DirectImport

    def test_in_all_exports(self):
        import runtime.determinism as det_pkg
        assert "EnvironmentRecorder" in det_pkg.__all__


# ---------------------------------------------------------------------------
# Integration: output is compatible with snapshot extra_metadata contract
# ---------------------------------------------------------------------------

class TestSnapshotCompatibility:
    """
    Verifies that EnvironmentRecorder output satisfies the extra_metadata
    contract expected by SnapshotCapturer.capture(extra_metadata=...).

    Criteria (from runtime/snapshot/capturer.py):
      - Must be a dict (or None).
      - All values must be JSON-serialisable.
    """

    def test_output_is_dict(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = EnvironmentRecorder().record()
        assert isinstance(result, dict)

    def test_output_survives_json_round_trip(self, monkeypatch):
        monkeypatch.delenv("ORIN_GIT_SHA", raising=False)
        monkeypatch.delenv("GIT_SHA", raising=False)
        result = EnvironmentRecorder().record()
        round_tripped = json.loads(json.dumps(result))
        # git_sha None -> null -> None
        assert round_tripped["git_sha"] is None
        for key in REQUIRED_KEYS - {"git_sha"}:
            assert round_tripped[key] == result[key]
