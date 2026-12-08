"""Tests for tools/learning/codifier.py (WQ-INTEL-A3).

Covers the ratify->codify closure: accepted+concrete codifies to a strong layer,
accepted+placeholder blocks, rejected archives with reason, pending is untouched, the
write-only-for-accepted+concrete invariant, and idempotent re-run.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.learning import codifier

NOW = "2026-06-03T00:00:00Z"


def _queue() -> dict:
    return {"proposals": [
        {"proposal_id": "mem1", "kind": "fabrication_signal", "target_layer": "memory",
         "status": "accepted",
         "draft_artifact": {"path": "memory/feedback_x.md", "body": "real feedback body\n"}},
        {"proposal_id": "hook1", "kind": "stop_hook_flag", "target_layer": "hook",
         "status": "accepted",
         "draft_artifact": {"path": ".claude/hooks/stop.ps1",
                            "body": "Proposed action: <human/A3 to specify>"}},
        {"proposal_id": "empty1", "kind": "x", "target_layer": "triage",
         "status": "accepted", "draft_artifact": {"path": "", "body": "has body no path"}},
        {"proposal_id": "rej1", "kind": "subagent_dormancy", "target_layer": "triage",
         "status": "rejected", "rejection_reason": "obsolete, fixed by A1b",
         "draft_artifact": {"path": "", "body": "x"}},
        {"proposal_id": "pend1", "kind": "x", "target_layer": "memory",
         "status": "pending_review",
         "draft_artifact": {"path": "memory/feedback_y.md", "body": "later"}},
    ]}


@pytest.fixture
def env(tmp_path: Path):
    queue = tmp_path / "queue.json"
    queue.write_text(json.dumps(_queue()), encoding="utf-8")
    layer_root = tmp_path / "repo"
    layer_root.mkdir()
    archive = tmp_path / "archive"
    return queue, layer_root, archive


def _run(env):
    queue, layer_root, archive = env
    return codifier.run(queue, layer_root, archive, now=NOW), queue, layer_root, archive


class TestActions:
    def test_summary_routes_each_status(self, env):
        res, *_ = _run(env)
        assert res["codified"] == ["mem1"]
        assert set(res["blocked"]) == {"hook1", "empty1"}
        assert res["archived"] == ["rej1"]
        assert res["kept"] == ["pend1"]

    def test_accepted_concrete_codified_to_layer(self, env):
        _, queue, layer_root, _ = _run(env)
        f = layer_root / "memory" / "feedback_x.md"
        assert f.exists() and f.read_text(encoding="utf-8") == "real feedback body\n"
        q = {p["proposal_id"]: p for p in json.loads(queue.read_text())["proposals"]}
        assert q["mem1"]["status"] == "codified" and q["mem1"]["codified_at"] == NOW

    def test_placeholder_and_empty_blocked_no_write(self, env):
        _, queue, layer_root, _ = _run(env)
        assert not (layer_root / ".claude" / "hooks" / "stop.ps1").exists()
        q = {p["proposal_id"]: p for p in json.loads(queue.read_text())["proposals"]}
        assert q["hook1"]["status"] == "blocked" and "blocked_reason" in q["hook1"]
        assert q["empty1"]["status"] == "blocked"

    def test_rejected_archived_with_reason_and_dropped(self, env):
        _, queue, _, archive = _run(env)
        rec = json.loads((archive / "rej1.json").read_text())
        assert rec["rejection_reason"] == "obsolete, fixed by A1b"
        assert rec["archived_at"] == NOW
        ids = [p["proposal_id"] for p in json.loads(queue.read_text())["proposals"]]
        assert "rej1" not in ids  # dropped from active queue

    def test_pending_untouched(self, env):
        _, queue, layer_root, _ = _run(env)
        assert not (layer_root / "memory" / "feedback_y.md").exists()
        q = {p["proposal_id"]: p for p in json.loads(queue.read_text())["proposals"]}
        assert q["pend1"]["status"] == "pending_review"


class TestInvariant:
    """Codifier writes a strong layer ONLY for accepted+concrete proposals."""

    def test_only_codified_file_written(self, env):
        _, _, layer_root, _ = _run(env)
        written = [p for p in layer_root.rglob("*") if p.is_file()]
        assert len(written) == 1
        assert written[0].name == "feedback_x.md"


class TestIdempotency:
    def test_rerun_does_not_rewrite_or_dup(self, env):
        res1, queue, layer_root, archive = _run(env)
        f = layer_root / "memory" / "feedback_x.md"
        f.write_text("HUMAN EDITED AFTER CODIFY\n", encoding="utf-8")  # post-codify edit
        res2 = codifier.run(queue, layer_root, archive, now="2026-06-04T00:00:00Z")
        assert res2["codified"] == []  # nothing re-codified
        assert f.read_text(encoding="utf-8") == "HUMAN EDITED AFTER CODIFY\n"  # not clobbered
        # rej1 already archived + dropped; not re-processed
        assert res2["archived"] == []


def test_cli_main(tmp_path, capsys):
    queue = tmp_path / "queue.json"
    queue.write_text(json.dumps(_queue()), encoding="utf-8")
    rc = codifier.main(["--queue", str(queue), "--layer-root", str(tmp_path / "repo"),
                        "--archive-dir", str(tmp_path / "archive")])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["codified"] == ["mem1"]
