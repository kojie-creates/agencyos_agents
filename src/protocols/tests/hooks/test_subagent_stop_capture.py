"""Tests for .claude/hooks/subagent_stop.ps1 SubagentStop capture (WQ-INTEL-A1b).

Verifies the hook sources subagent identity from the real payload `agent_type`
field and tool_uses + result text from the `transcript_path` JSONL — not from
the non-existent top-level fields the old hook guessed at.

Isolation: each run points $env:USERPROFILE at a temp dir so the hook writes
its memory side-effects there, never the real ~/.claude memory.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

HOOK_PATH = Path(__file__).resolve().parents[2] / ".claude" / "hooks" / "subagent_stop.ps1"
MEM_SUBPATH = Path(".claude") / "projects" / "C--Users-felix-Desktop-Orin" / "memory"


def _run_hook(payload: dict, user_profile: Path) -> subprocess.CompletedProcess:
    """Pipe *payload* JSON into the hook with USERPROFILE overridden to isolate
    memory writes into the temp dir."""
    env = os.environ.copy()
    env["USERPROFILE"] = str(user_profile)
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(HOOK_PATH)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=20,
        env=env,
    )


def _make_transcript(path: Path, *, n_tool_uses: int, final_text: str | None) -> None:
    """Write a JSONL transcript with *n_tool_uses* tool_use blocks and an
    optional final assistant text message, matching real transcript shape."""
    lines: list[dict] = [
        {"type": "user", "message": {"role": "user", "content": "go"}},
        {"type": "assistant", "message": {"role": "assistant",
            "content": [{"type": "thinking", "thinking": "planning"}]}},
    ]
    for i in range(n_tool_uses):
        lines.append({"type": "assistant", "message": {"role": "assistant",
            "content": [{"type": "tool_use", "name": f"Tool{i}", "input": {}}]}})
    if final_text is not None:
        lines.append({"type": "assistant", "message": {"role": "assistant",
            "content": [{"type": "text", "text": final_text}]}})
    path.write_text("\n".join(json.dumps(o) for o in lines), encoding="utf-8")


@pytest.fixture
def env(tmp_path: Path):
    """Temp USERPROFILE with the memory dir pre-created (hook exits early if absent)."""
    profile = tmp_path / "home"
    mem = profile / MEM_SUBPATH
    mem.mkdir(parents=True)
    return profile, mem


def _last_log_line(mem: Path) -> str:
    log = mem / "subagent_completion_log.txt"
    assert log.exists(), "completion log was not written"
    lines = [l for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert lines, "completion log is empty"
    return lines[-1]


class TestRealCapture:
    """Happy path: agent_type + transcript parsing populate the log line."""

    def test_subagent_and_tool_uses_captured(self, env):
        profile, mem = env
        transcript = profile / "t_real.jsonl"
        _make_transcript(transcript, n_tool_uses=3, final_text="All tests passed. Complete.")
        payload = {
            "hook_event_name": "SubagentStop",
            "agent_type": "code-developer",
            "transcript_path": str(transcript),
        }
        result = _run_hook(payload, profile)
        assert result.returncode == 0
        line = _last_log_line(mem)
        assert "subagent=code-developer" in line, line
        assert "tool_uses=3" in line, line
        assert "result_len=0" not in line, line  # final text present -> nonzero


class TestMissingTranscript:
    """Negative: bad/absent transcript_path -> tool_uses=0, no throw, line written."""

    def test_missing_transcript_falls_back(self, env):
        profile, mem = env
        payload = {
            "hook_event_name": "SubagentStop",
            "agent_type": "qa-tester",
            "transcript_path": str(profile / "does_not_exist.jsonl"),
        }
        result = _run_hook(payload, profile)
        assert result.returncode == 0
        line = _last_log_line(mem)
        assert "subagent=qa-tester" in line, line
        assert "tool_uses=0" in line, line


class TestSuspectPathStillFires:
    """R5: downstream hallucination detection unchanged, now fed real data.
    A subagent with 0 real tool_use blocks but completion-language final text
    must still be logged as a suspect + bump the counter."""

    def test_zero_tooluse_completion_language_flagged(self, env):
        profile, mem = env
        transcript = profile / "t_empty.jsonl"
        _make_transcript(transcript, n_tool_uses=0,
                         final_text="All tests passed. Implementation complete. Coverage 100%.")
        payload = {
            "hook_event_name": "SubagentStop",
            "agent_type": "ghost",
            "transcript_path": str(transcript),
        }
        result = _run_hook(payload, profile)
        assert result.returncode == 0
        line = _last_log_line(mem)
        assert "subagent=ghost" in line and "tool_uses=0" in line, line
        warnings = (mem / "hallucination_warnings.txt").read_text(encoding="utf-8")
        assert "SUBAGENT_STOP_HALLUCINATION_SUSPECT" in warnings
        counter = (mem / "hallucination_counter.txt").read_text(encoding="ascii").strip()
        assert counter == "1", counter
