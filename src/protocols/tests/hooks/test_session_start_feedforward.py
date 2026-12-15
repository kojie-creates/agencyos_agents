"""Tests for the WQ-INTEL-A4 feed-forward block in .claude/hooks/session_start.ps1.

Runs the hook via subprocess with an isolated USERPROFILE (memory dir) and an injected
queue path (ORIN_LEARNING_QUEUE), asserting the surfaced systemMessage carries the
unreviewed-proposal count and the proof-gate metric trend, with graceful degradation and
no change to the existing memory-assertion behavior.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[2] / ".claude" / "hooks" / "session_start.ps1"
MEM_SUBPATH = Path(".claude") / "projects" / "C--Users-felix-Desktop-Orin" / "memory"
REQUIRED = (
    "feedback_subagent_zero_tool_uses_pattern",
    "feedback_verify_subagent_supabase_writes",
    "feedback_delegate_expensive_work",
)


def _queue(*statuses: str) -> dict:
    return {"proposals": [
        {"proposal_id": f"p{i}", "status": s,
         "draft_artifact": {"path": "memory/x.md", "body": "b"}}
        for i, s in enumerate(statuses)
    ]}


@pytest.fixture
def env(tmp_path: Path):
    profile = tmp_path / "home"
    mem = profile / MEM_SUBPATH
    mem.mkdir(parents=True)
    # MEMORY.md must list the 3 required memories so the normal (non-warning) path runs.
    (mem / "MEMORY.md").write_text("\n".join(REQUIRED), encoding="utf-8")
    return profile, mem


def _run(profile: Path, queue_path: Path, counter: int | None) -> dict:
    if counter is not None:
        (profile / MEM_SUBPATH / "hallucination_counter.txt").write_text(str(counter), encoding="ascii")
    e = os.environ.copy()
    e["USERPROFILE"] = str(profile)
    e["ORIN_LEARNING_QUEUE"] = str(queue_path)
    r = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(HOOK)],
        capture_output=True, text=True, timeout=30, env=e,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip())


def test_surfaces_unreviewed_count_and_metric(env, tmp_path):
    profile, _ = env
    q = tmp_path / "queue.json"
    q.write_text(json.dumps(_queue("pending_review", "needs_human_layer", "codified")), encoding="utf-8")
    out = _run(profile, q, counter=7)
    msg = out["systemMessage"]
    assert "2 unreviewed proposal(s)" in msg, msg          # codified not counted
    assert "proof-gate metric 7" in msg, msg
    assert "Anti-hallucination memories loaded (3/3)" in msg  # existing behavior preserved


def test_trend_flat_then_up(env, tmp_path):
    profile, mem = env
    q = tmp_path / "queue.json"
    q.write_text(json.dumps(_queue()), encoding="utf-8")
    _run(profile, q, counter=5)                       # first run: writes last=5
    assert (mem / "proof_gate_metric_last.txt").read_text(encoding="ascii").strip() == "5"
    out2 = _run(profile, q, counter=5)                # same -> flat
    assert "trend: flat" in out2["systemMessage"]
    out3 = _run(profile, q, counter=8)                # +3 -> up
    assert "trend: up +3" in out3["systemMessage"]


def test_graceful_on_missing_queue(env, tmp_path):
    profile, _ = env
    missing = tmp_path / "nope.json"
    out = _run(profile, missing, counter=2)
    assert "0 unreviewed proposal(s)" in out["systemMessage"]
    assert "trend: n/a" in out["systemMessage"]       # no prior last-file -> n/a
