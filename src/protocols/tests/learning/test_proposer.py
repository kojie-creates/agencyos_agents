"""Tests for tools/learning/proposer.py (WQ-INTEL-A2).

Covers the A2 contract: one DRAFT proposal per mined pattern, none-hint -> triage,
evidence carried verbatim, idempotent re-run, and the NON-NEGOTIABLE invariant that
the proposer writes ONLY under the proposals dir (never memory/hooks/skills/CLAUDE.md).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from tools.learning import proposer


def _patterns() -> list[dict]:
    return [
        {  # memory hint
            "pattern_id": "aaa111", "kind": "fabrication_signal",
            "signature": "agent completion-claims flagged as fabrication suspect",
            "occurrences": 70, "confidence": "high", "proposed_layer_hint": "memory",
            "evidence": [{"source": "memory/hallucination_warnings.txt", "ref": "suspect 1",
                          "quote": "[2026-05-07T21:43:25] HALLUCINATION SUSPECT - Agent tool_uses=0"}],
        },
        {  # hook hint
            "pattern_id": "bbb222", "kind": "stop_hook_flag",
            "signature": "stop-hook claim-without-evidence blocked",
            "occurrences": 9, "confidence": "high", "proposed_layer_hint": "hook",
            "evidence": [{"source": "memory/stop_hook_audit.txt", "ref": "line 1",
                          "quote": "[2026-05-29T22:02:22] STOP_HOOK mode=block"}],
        },
        {  # none hint -> triage
            "pattern_id": "ccc333", "kind": "subagent_dormancy",
            "signature": "subagent 'x' only ever logged tool_uses=0",
            "occurrences": 4, "confidence": "low", "proposed_layer_hint": "none",
            "evidence": [{"source": "memory/subagent_completion_log.txt", "ref": "run 1",
                          "quote": "[2026-05-31] SubagentStop subagent=x tool_uses=0"}],
        },
        {  # no evidence -> dropped
            "pattern_id": "ddd444", "kind": "ticket_pattern", "signature": "noev",
            "occurrences": 2, "confidence": "high", "proposed_layer_hint": "none",
            "evidence": [],
        },
    ]


def _write_patterns(tmp: Path) -> Path:
    p = tmp / "patterns" / "2026-05-30.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"date": "2026-05-30", "patterns": _patterns()}), encoding="utf-8")
    return p


def _run(tmp: Path) -> dict:
    return proposer.run(_write_patterns(tmp), tmp / "proposals", created_at="2026-06-03T00:00:00Z")


class TestProposalGeneration:
    def test_one_proposal_per_evidenced_pattern(self, tmp_path):
        res = _run(tmp_path)
        assert res["proposals"] == 3  # ddd444 dropped (no evidence)
        q = json.loads((tmp_path / "proposals" / "queue.json").read_text())["proposals"]
        by_src = {p["source_pattern_id"]: p for p in q}
        assert by_src["aaa111"]["target_layer"] == "memory"
        assert by_src["aaa111"]["status"] == "pending_review"
        assert by_src["bbb222"]["target_layer"] == "hook"
        assert by_src["ccc333"]["target_layer"] == "triage"
        assert by_src["ccc333"]["status"] == "needs_human_layer"

    def test_evidence_carried_verbatim(self, tmp_path):
        _run(tmp_path)
        q = json.loads((tmp_path / "proposals" / "queue.json").read_text())["proposals"]
        mem = next(p for p in q if p["source_pattern_id"] == "aaa111")
        assert mem["evidence"][0]["quote"] == \
            "[2026-05-07T21:43:25] HALLUCINATION SUSPECT - Agent tool_uses=0"

    def test_memory_draft_is_feedback_candidate(self, tmp_path):
        _run(tmp_path)
        q = json.loads((tmp_path / "proposals" / "queue.json").read_text())["proposals"]
        mem = next(p for p in q if p["source_pattern_id"] == "aaa111")
        body = mem["draft_artifact"]["body"]
        assert "type: feedback" in body and "DRAFT" in body
        assert mem["draft_artifact"]["path"].startswith("memory/feedback_")


class TestWriteInvariant:
    """THE invariant: proposer mutates the filesystem ONLY under the proposals dir."""

    def test_no_write_outside_proposals_dir(self, tmp_path):
        # patterns input written up-front (not part of what the proposer should mutate)
        patterns_path = _write_patterns(tmp_path)
        # sentinel files representing the real codify targets
        (tmp_path / "memory").mkdir()
        (tmp_path / "memory" / "feedback_existing.md").write_text("DO NOT TOUCH", encoding="utf-8")
        (tmp_path / ".claude" / "hooks").mkdir(parents=True)
        (tmp_path / ".claude" / "hooks" / "stop.ps1").write_text("DO NOT TOUCH", encoding="utf-8")
        (tmp_path / "CLAUDE.md").write_text("DO NOT TOUCH", encoding="utf-8")

        def snapshot() -> dict[str, str]:
            snap = {}
            for f in tmp_path.rglob("*"):
                if f.is_file() and "proposals" not in f.parts:
                    snap[str(f)] = hashlib.sha1(f.read_bytes()).hexdigest()
            return snap

        before = snapshot()
        proposer.run(patterns_path, tmp_path / "proposals", created_at="2026-06-03T00:00:00Z")
        after = snapshot()
        assert before == after, "proposer mutated a file outside the proposals dir"
        # and the queue WAS written
        assert (tmp_path / "proposals" / "queue.json").exists()


class TestIdempotency:
    def test_rerun_preserves_status_and_dedupes(self, tmp_path):
        _run(tmp_path)
        qpath = tmp_path / "proposals" / "queue.json"
        q = json.loads(qpath.read_text())["proposals"]
        # human reviews one proposal -> accepted
        target = next(p for p in q if p["source_pattern_id"] == "aaa111")
        target["status"] = "accepted"
        qpath.write_text(json.dumps({"proposals": q}), encoding="utf-8")
        # re-run miner->proposer on same patterns
        res2 = _run(tmp_path)
        assert res2["proposals"] == 3  # no duplicates
        assert res2["added"] == 0
        q2 = json.loads(qpath.read_text())["proposals"]
        again = next(p for p in q2 if p["source_pattern_id"] == "aaa111")
        assert again["status"] == "accepted", "re-run clobbered human review status"


class TestHelpersAndCli:
    def test_load_patterns_missing_returns_empty(self, tmp_path):
        assert proposer.load_patterns(tmp_path / "nope.json") == []

    def test_latest_patterns_picks_newest_and_fallback(self, tmp_path):
        pdir = tmp_path / "patterns"
        pdir.mkdir()
        assert proposer._latest_patterns(pdir).name == "latest.json"  # empty -> fallback
        (pdir / "2026-05-29.json").write_text("{}", encoding="utf-8")
        (pdir / "2026-05-30.json").write_text("{}", encoding="utf-8")
        assert proposer._latest_patterns(pdir).name == "2026-05-30.json"

    def test_cli_main_end_to_end(self, tmp_path, capsys):
        patterns_path = _write_patterns(tmp_path)
        out = tmp_path / "proposals"
        rc = proposer.main(["--patterns", str(patterns_path), "--out-dir", str(out)])
        assert rc == 0
        assert (out / "queue.json").exists()
        printed = json.loads(capsys.readouterr().out)
        assert printed["proposals"] == 3
