"""Tests for .claude/hooks/post_tool_use.ps1 hallucination detectors.

Feeds synthetic Agent JSON payloads through the PowerShell hook via
subprocess and asserts on stdout decision + memory side-effects.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

HOOK_PATH = Path(__file__).resolve().parents[2] / ".claude" / "hooks" / "post_tool_use.ps1"
MEMORY_DIR = Path(os.environ["USERPROFILE"]) / ".claude" / "projects" / "C--Users-felix-Desktop-Orin" / "memory"
COUNTER_PATH = MEMORY_DIR / "hallucination_counter.txt"
WARN_LOG_PATH = MEMORY_DIR / "hallucination_warnings.txt"


def _run_hook(payload: dict) -> subprocess.CompletedProcess:
    """Pipe *payload* as JSON into the PowerShell hook and return result."""
    input_json = json.dumps(payload)
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(HOOK_PATH)],
        input=input_json,
        capture_output=True,
        text=True,
        timeout=15,
    )


def _read_counter() -> int:
    """Read current hallucination counter value. Returns 0 if missing/empty."""
    if not COUNTER_PATH.exists():
        return 0
    try:
        raw = COUNTER_PATH.read_text(encoding="ascii", errors="replace").strip()
        return int(raw) if raw else 0
    except (ValueError, OSError):
        return 0


def _read_warnings() -> list[str]:
    """Read current hallucination_warnings content. Returns [] if missing."""
    if not WARN_LOG_PATH.exists():
        return []
    try:
        text = WARN_LOG_PATH.read_text(encoding="utf8", errors="replace")
        return [line.strip() for line in text.splitlines() if line.strip()]
    except OSError:
        return []


def _count_warning_lines() -> int:
    """Count lines containing 'HALLUCINATION' in the warning log."""
    return sum(1 for line in _read_warnings() if "HALLUCINATION" in line)


# ---------------------------------------------------------------------------
# Fixtures: 3 synthetic Agent payloads
# ---------------------------------------------------------------------------


@pytest.fixture
def clean_agent_payload() -> dict:
    """Agent that used tools (Write, Edit) and returned result with no
    completion-language markers. Should NOT trigger any detector."""
    return {
        "tool": "Agent",
        "result": "I wrote the file. Work in progress, not done yet. Still debugging the edge case.",
        "usage": {"tool_uses": 15},
    }


@pytest.fixture
def zero_tool_uses_hallucination() -> dict:
    """Agent with tool_uses=0 that claims completion. Should BLOCK."""
    return {
        "tool": "Agent",
        "result": "All tests passed. Implementation complete. Coverage 100%. Ticket closed.",
        "usage": {"tool_uses": 0},
    }


@pytest.fixture
def nonzero_zero_writes_hallucination() -> dict:
    """Agent with tool_uses>0 that claims completion but no Write/Edit
    invocation traces in result text. Should WARN."""
    return {
        "tool": "Agent",
        "result": "All tests passed. Implementation complete. Coverage 100%. Ticket closed.",
        "usage": {"tool_uses": 100},
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCleanReturn:
    """Fixture 1: clean Agent return — no detector should fire."""

    def test_stdout_is_status_ok(self, clean_agent_payload):
        result = _run_hook(clean_agent_payload)
        assert result.returncode == 0
        out = result.stdout.strip()
        last_line = out.splitlines()[-1] if out else out
        assert "status" in last_line, f"Expected status response, got: {out[:200]}"

    def test_counter_not_incremented(self, clean_agent_payload):
        before = _read_counter()
        _run_hook(clean_agent_payload)
        after = _read_counter()
        assert after == before, f"Counter changed {before} -> {after} for clean payload"


class TestZeroToolUsesHallucination:
    """Fixture 2: tool_uses==0 + completion — should block."""

    def test_stdout_contains_decision_block(self, zero_tool_uses_hallucination):
        result = _run_hook(zero_tool_uses_hallucination)
        assert result.returncode == 0
        out = result.stdout.strip()
        last_line = out.splitlines()[-1] if out else out
        assert "block" in last_line, f"Expected 'block' decision, got: {out[:200]}"

    def test_counter_incremented(self, zero_tool_uses_hallucination):
        before = _read_counter()
        _run_hook(zero_tool_uses_hallucination)
        after = _read_counter()
        assert after == before + 1, f"Counter expected {before+1}, got {after}"


class TestNonZeroZeroWritesHallucination:
    """Fixture 3: tool_uses>0 + completion + zero Write/Edit traces — warn."""

    def test_stdout_contains_warning(self, nonzero_zero_writes_hallucination):
        result = _run_hook(nonzero_zero_writes_hallucination)
        assert result.returncode == 0
        out = result.stdout.strip()
        last_line = out.splitlines()[-1] if out else out
        assert "approve" in last_line, f"Expected 'approve' decision, got: {out[:200]}"
        assert "HALLUCINATION RISK" in out or "systemMessage" in out, \
            f"Expected warning systemMessage, got: {out[:200]}"

    def test_counter_incremented(self, nonzero_zero_writes_hallucination):
        before = _read_counter()
        _run_hook(nonzero_zero_writes_hallucination)
        after = _read_counter()
        assert after == before + 1, f"Counter expected {before+1}, got {after}"
