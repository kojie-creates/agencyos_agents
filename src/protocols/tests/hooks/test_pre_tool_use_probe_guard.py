"""Tests for the verification-probe silent-default guard in pre_tool_use.ps1.

Runs the real hook via subprocess, piping a PreToolUse JSON payload on stdin and
asserting the block/warn/allow decision. Covers the exact 2026-06-03 failure
(`hasattr(...) else []`) plus boundary cases that must NOT be blocked.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[2] / ".claude" / "hooks" / "pre_tool_use.ps1"


def _run(command: str) -> dict:
    payload = json.dumps({"tool": "Bash", "tool_input": {"command": command}})
    r = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(HOOK)],
        input=payload, capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip())


def test_blocks_hasattr_else_empty_list():
    cmd = "python -c \"notes = c.get_notes('X') if hasattr(c,'get_notes') else []; print(len(notes))\""
    out = _run(cmd)
    assert out["decision"] == "block"
    assert "VERIFICATION PROBE BLOCKED" in out["reason"]


def test_blocks_hasattr_else_none():
    cmd = "python -c \"v = c.thing() if hasattr(c,'thing') else None\""
    out = _run(cmd)
    assert out["decision"] == "block"


def test_warns_on_except_swallow():
    cmd = "python -c \"try:\n    x=probe()\nexcept Exception: pass\""
    out = _run(cmd)
    assert out["decision"] == "approve"
    assert "VERIFICATION PROBE WARNING" in out["systemMessage"]


def test_allows_fail_loud_probe():
    # The corrected form — no fallback, lets a wrong method raise — must pass.
    cmd = "python -c \"notes = c.list_notes('X'); print(len(notes))\""
    out = _run(cmd)
    assert out.get("status") == "allowed"


def test_does_not_touch_non_python_c_bash():
    # hasattr-else text outside a python -c block is not a verification probe.
    cmd = "grep -rn 'hasattr(x) else []' src/"
    out = _run(cmd)
    assert out.get("status") == "allowed"


def test_existing_dangerous_blocker_still_fires():
    # Regression: the pre-existing dangerous-command block must be unaffected.
    out = _run("rm -rf /")
    assert out["decision"] == "block"
    assert "Dangerous command blocked" in out["reason"]
