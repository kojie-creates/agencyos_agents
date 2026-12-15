"""WQ-193 — Persistence I/O health in /debug surface."""

import os
import sys
import types
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

# ---------------------------------------------------------------------------
# Minimal stub environment so _persistence_health can be imported in isolation
# ---------------------------------------------------------------------------

RUNTIME_ROOT = Path(__file__).resolve().parents[2]
STATE_ROOT = RUNTIME_ROOT / "runtime_state"


def _make_persistence_health():
    """Return a standalone copy of _persistence_health bound to our STATE_ROOT."""
    from src.protocols.runtime.entry.runtime_entrypoint_wired import _persistence_health
    return _persistence_health


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestPersistenceHealthOutput:
    """Debug output includes 'Persistence health' section."""

    def test_section_header_present(self):
        fn = _make_persistence_health()
        output = fn()
        # Each persistence file should appear on its own line
        assert "persistent_context.md:" in output
        assert "persistent_context_meta.json:" in output
        assert "memory_events.jsonl:" in output

    def test_existing_files_report_exists_true(self):
        fn = _make_persistence_health()
        output = fn()
        # The real runtime_state/memory/ has these files per git status
        for fname in [
            "persistent_context.md",
            "persistent_context_meta.json",
            "memory_events.jsonl",
        ]:
            line = [l for l in output.splitlines() if fname in l]
            assert line, f"{fname} not found in output"
            assert "exists=True" in line[0], f"{fname} should exist"
            assert "readable=True" in line[0], f"{fname} should be readable"
            assert "last_modified=" in line[0]


class TestPersistenceHealthMissingFiles:
    """Missing persistence files show exists=False without crash."""

    def test_missing_files_no_crash(self, tmp_path):
        """Point STATE_ROOT at an empty dir — all files should be exists=False."""
        import runtime.entry.runtime_entrypoint_wired as mod

        original = mod.STATE_ROOT
        try:
            mod.STATE_ROOT = tmp_path
            output = mod._persistence_health()
            for fname in [
                "persistent_context.md",
                "persistent_context_meta.json",
                "memory_events.jsonl",
            ]:
                line = [l for l in output.splitlines() if fname in l]
                assert line, f"{fname} not found in output"
                assert "exists=False" in line[0]
                assert "readable=False" in line[0]
                assert "last_modified=n/a" in line[0]
        finally:
            mod.STATE_ROOT = original

    def test_partial_missing(self, tmp_path):
        """One file present, others missing — no crash, mixed output."""
        import runtime.entry.runtime_entrypoint_wired as mod

        mem_dir = tmp_path / "memory"
        mem_dir.mkdir()
        (mem_dir / "persistent_context.md").write_text("# facts")

        original = mod.STATE_ROOT
        try:
            mod.STATE_ROOT = tmp_path
            output = mod._persistence_health()
            lines = {
                l.split(":")[0].strip("- "): l for l in output.splitlines()
            }
            assert "exists=True" in lines["persistent_context.md"]
            assert "exists=False" in lines["persistent_context_meta.json"]
            assert "exists=False" in lines["memory_events.jsonl"]
        finally:
            mod.STATE_ROOT = original
