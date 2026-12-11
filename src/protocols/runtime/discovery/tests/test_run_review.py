"""WQ-HARNESS-11 — one-command review runner tests.

Agent dispatch is a pluggable command template (model-agnostic). Tests use
a deterministic fake agent_cmd (a python -c that prints fixture JSON) — no
real LLM. A failed agent command fails loud, never a silent empty run.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from src.protocols.runtime.discovery.harness.run_review import main_review, run_review


def _repo(tmp_path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir(exist_ok=True)
    (repo / "sample.txt").write_text("hello evidence\n", encoding="utf-8")
    return repo


# A fake agent_cmd: prints a one-finding array for privacy, empty [] for the rest.
# Uses {kind}/{repo}; observed_value matches sample.txt line 1 so it CONFIRMS.
_FAKE_CMD = (
    sys.executable + " -c \""
    "import sys,json;"
    "k=sys.argv[1];"
    "f=[{'finding_id':'rev-1','claim':'c','severity':'low',"
    "'evidence_refs':[{'source_type':'file','source':'sample.txt',"
    "'locator':'line:1','observed_value':'hello evidence'}],"
    "'reproduction':'r','producing_agent':k}] if k=='privacy_data_exposure' else [];"
    "print(json.dumps(f))\" {kind}"
)


class TestAgentCmdPath:
    def test_dispatch_runs_and_confirms(self, tmp_path):
        result, ok, issues = run_review(
            repo_root=_repo(tmp_path), out_dir=tmp_path / "out",
            agent_cmd=_FAKE_CMD,
        )
        assert ok, issues
        assert [f.finding_id for f in result.triage.confirmed] == ["rev-1"]
        # captured agent JSON sits beside the report (self-documenting)
        assert (tmp_path / "out" / "agent_outputs" / "privacy_data_exposure.json").exists()
        assert (tmp_path / "out" / "report.json").exists()

    def test_failed_agent_cmd_fails_loud(self, tmp_path):
        bad = sys.executable + " -c \"import sys;sys.exit(3)\" {kind}"
        with pytest.raises(RuntimeError, match="agent command"):
            run_review(repo_root=_repo(tmp_path), out_dir=tmp_path / "o",
                       agent_cmd=bad)


class TestPrePopulatedPath:
    def test_agent_output_dir_path(self, tmp_path):
        agents = tmp_path / "agents"; agents.mkdir()
        (agents / "privacy_data_exposure.json").write_text(json.dumps([
            {"finding_id": "p-1", "claim": "c", "severity": "low",
             "evidence_refs": [{"source_type": "file", "source": "sample.txt",
                                "locator": "line:1", "observed_value": "hello evidence"}],
             "reproduction": "r", "producing_agent": "privacy_data_exposure"}
        ]), encoding="utf-8")
        result, ok, issues = run_review(
            repo_root=_repo(tmp_path), out_dir=tmp_path / "out2",
            agent_output_dir=agents,
        )
        assert ok, issues
        assert [f.finding_id for f in result.triage.confirmed] == ["p-1"]


class TestGuards:
    def test_requires_exactly_one_source(self, tmp_path):
        with pytest.raises(ValueError, match="exactly one"):
            run_review(repo_root=_repo(tmp_path), out_dir=tmp_path / "o")
        with pytest.raises(ValueError, match="exactly one"):
            run_review(repo_root=_repo(tmp_path), out_dir=tmp_path / "o",
                       agent_cmd="x", agent_output_dir=tmp_path)


class TestCli:
    def test_main_review_check_returns_0(self, tmp_path):
        rc = main_review([
            "--repo-root", str(_repo(tmp_path)),
            "--out-dir", str(tmp_path / "out"),
            "--agent-cmd", _FAKE_CMD,
            "--check",
        ])
        assert rc == 0

    def test_main_review_failed_dispatch_nonzero(self, tmp_path):
        rc = main_review([
            "--repo-root", str(_repo(tmp_path)),
            "--out-dir", str(tmp_path / "out"),
            "--agent-cmd", sys.executable + " -c \"import sys;sys.exit(2)\" {kind}",
        ])
        assert rc != 0

    def test_main_review_no_check_returns_0(self, tmp_path):
        rc = main_review([
            "--repo-root", str(_repo(tmp_path)),
            "--out-dir", str(tmp_path / "out"),
            "--agent-cmd", _FAKE_CMD,
        ])
        assert rc == 0

    def test_main_review_check_fail_prints_issues_returns_1(self, tmp_path, monkeypatch):
        import runtime.discovery.harness.run_review as rr
        monkeypatch.setattr(rr, "check_acceptance",
                            lambda out: (False, ["forced issue"]))
        rc = main_review([
            "--repo-root", str(_repo(tmp_path)),
            "--out-dir", str(tmp_path / "out"),
            "--agent-cmd", _FAKE_CMD, "--check",
        ])
        assert rc == 1
