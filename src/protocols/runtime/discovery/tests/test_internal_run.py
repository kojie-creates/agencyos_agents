"""WQ-HARNESS-08 — Internal harness run tests.

The runnable entrypoint: live scan (injectable), agent-output JSON intake,
file resolver that re-reads cited repo lines, artifact persistence, and the
machine-checkable acceptance gate.
"""
from __future__ import annotations

import json

import pytest

from src.protocols.runtime.discovery.harness.internal_run import (
    check_acceptance,
    file_resolver_for,
    load_agent_outputs,
    run_internal,
)
from src.protocols.runtime.discovery.schema import DiscoveredAgent, ScanResult, ScanSummary
from src.protocols.runtime.discovery.verification import EvidenceRef


def _scan(agents=()):
    return ScanResult(
        scan_id="s-1", environment_id="env-1",
        scanned_at="2026-06-10T00:00:00+00:00",
        providers_used=("host_process",),
        discovered_agents=tuple(agents), risk_classifications=(),
        summary=ScanSummary(len(agents), 0, 0, 0, len(agents)),
        provider_statuses={"aws_cloud": "not_scanned"},
    )


def _finding_json(fid="f-1", source="sample.txt", locator="line:1",
                  observed="hello evidence", agent="privacy_data_exposure"):
    return {
        "finding_id": fid, "claim": f"claim-{fid}", "severity": "high",
        "evidence_refs": [{"source_type": "file", "source": source,
                           "locator": locator, "observed_value": observed}],
        "reproduction": f"read {source} {locator}",
        "producing_agent": agent,
    }


class TestAgentOutputLoading:
    def test_loads_valid_findings(self, tmp_path):
        (tmp_path / "privacy_data_exposure.json").write_text(
            json.dumps([_finding_json()]), encoding="utf-8")
        runners, missing = load_agent_outputs(tmp_path)
        assert "privacy_data_exposure" not in missing
        findings = runners["privacy_data_exposure"]
        assert findings[0].finding_id == "f-1"

    def test_missing_file_reported_not_silent(self, tmp_path):
        runners, missing = load_agent_outputs(tmp_path)
        assert "privacy_data_exposure" in missing
        assert "control_design" in missing

    def test_malformed_json_fails_loud(self, tmp_path):
        (tmp_path / "jurisdiction.json").write_text("{not json", encoding="utf-8")
        with pytest.raises(ValueError, match="jurisdiction"):
            load_agent_outputs(tmp_path)

    def test_schema_violation_fails_loud(self, tmp_path):
        bad = _finding_json(); del bad["evidence_refs"]
        (tmp_path / "evidence_gap.json").write_text(
            json.dumps([bad]), encoding="utf-8")
        with pytest.raises((ValueError, TypeError)):
            load_agent_outputs(tmp_path)


class TestFileResolver:
    def test_matching_line_rederives(self, tmp_path):
        f = tmp_path / "sample.txt"
        f.write_text("hello evidence\nsecond line\n", encoding="utf-8")
        resolver = file_resolver_for(tmp_path)
        ref = EvidenceRef(source_type="file", source="sample.txt",
                          locator="line:1", observed_value="hello evidence")
        assert resolver(ref) == "hello evidence"

    def test_missing_file_raises(self, tmp_path):
        resolver = file_resolver_for(tmp_path)
        ref = EvidenceRef(source_type="file", source="ghost.txt",
                          locator="line:1", observed_value="x")
        with pytest.raises(FileNotFoundError):
            resolver(ref)

    def test_bad_locator_raises(self, tmp_path):
        (tmp_path / "sample.txt").write_text("only\n", encoding="utf-8")
        resolver = file_resolver_for(tmp_path)
        ref = EvidenceRef(source_type="file", source="sample.txt",
                          locator="page:9", observed_value="x")
        with pytest.raises(ValueError, match="locator"):
            resolver(ref)


class TestRunAndAcceptance:
    def _setup(self, tmp_path, agent_outputs):
        repo = tmp_path / "repo"; repo.mkdir()
        (repo / "sample.txt").write_text("hello evidence\n", encoding="utf-8")
        outdir = tmp_path / "agent_out"; outdir.mkdir()
        for kind, findings in agent_outputs.items():
            (outdir / f"{kind}.json").write_text(
                json.dumps(findings), encoding="utf-8")
        artifacts = tmp_path / "artifacts"
        return repo, outdir, artifacts

    def test_real_evidence_confirmed_fabricated_refuted(self, tmp_path):
        repo, outdir, artifacts = self._setup(tmp_path, {
            "privacy_data_exposure": [
                _finding_json("f-real", observed="hello evidence"),
                _finding_json("f-fab", observed="text that is not in the file"),
            ],
        })
        result = run_internal(
            scan=lambda: _scan([DiscoveredAgent(
                agent_id="a-1", agent_name="n", agent_type="llm",
                discovered_at="2026-06-10T00:00:00+00:00",
                source_provider="host_process")]),
            agent_output_dir=outdir, repo_root=repo, out_dir=artifacts,
        )
        assert [f.finding_id for f in result.triage.confirmed] == ["f-real"]
        assert [f.finding_id for f in result.triage.refuted_dropped] == ["f-fab"]
        assert (artifacts / "report.json").exists()
        assert (artifacts / "run_log.json").exists()

    def test_acceptance_passes_on_clean_run(self, tmp_path):
        repo, outdir, artifacts = self._setup(tmp_path, {
            "privacy_data_exposure": [_finding_json("f-real")],
        })
        run_internal(scan=lambda: _scan(), agent_output_dir=outdir,
                     repo_root=repo, out_dir=artifacts)
        ok, issues = check_acceptance(artifacts)
        assert ok, issues

    def test_acceptance_fails_when_unconfirmed_presented_as_fact(self, tmp_path):
        repo, outdir, artifacts = self._setup(tmp_path, {})
        run_internal(scan=lambda: _scan(), agent_output_dir=outdir,
                     repo_root=repo, out_dir=artifacts)
        # tamper: inject an unlabelled unconfirmed claim into a report row
        report = json.loads((artifacts / "report.json").read_text(encoding="utf-8"))
        report["verification_summary"]["unconfirmed"] = 1
        report["discovered_agents"] = [{
            "agent_name": "n", "agent_type": "llm", "risk_level": "low",
            "risk_score": 0.0, "risk_factors": [],
            "suggested_remediation": "finding f-unk: definitely true fact",
            "auto_register_witness": False,
        }]
        (artifacts / "report.json").write_text(json.dumps(report), encoding="utf-8")
        ok, issues = check_acceptance(artifacts)
        assert not ok
        assert any("unconfirmed" in i.lower() for i in issues)

    def test_run_log_records_not_scanned_and_unavailable(self, tmp_path):
        repo, outdir, artifacts = self._setup(tmp_path, {})
        run_internal(scan=lambda: _scan(), agent_output_dir=outdir,
                     repo_root=repo, out_dir=artifacts)
        log = json.loads((artifacts / "run_log.json").read_text(encoding="utf-8"))
        assert "privacy_data_exposure" in log["agents_unavailable"]
        assert log["provider_statuses"]["aws_cloud"] == "not_scanned"

    def test_control_design_output_consumed(self, tmp_path):
        repo, outdir, artifacts = self._setup(tmp_path, {
            "privacy_data_exposure": [_finding_json("f-real")],
            "control_design": [_finding_json("g-gate", agent="control_design")],
        })
        result = run_internal(scan=lambda: _scan(), agent_output_dir=outdir,
                              repo_root=repo, out_dir=artifacts)
        assert [f.finding_id for f in result.control_findings] == ["g-gate"]

    def test_acceptance_fails_when_artifacts_missing(self, tmp_path):
        ok, issues = check_acceptance(tmp_path)
        assert not ok and issues

    def test_acceptance_flags_v1_count_drift_and_missing_log_fields(self, tmp_path):
        repo, outdir, artifacts = self._setup(tmp_path, {
            "privacy_data_exposure": [_finding_json("f-real")]})
        run_internal(scan=lambda: _scan(), agent_output_dir=outdir,
                     repo_root=repo, out_dir=artifacts)
        report = json.loads((artifacts / "report.json").read_text(encoding="utf-8"))
        report["schema_version"] = "shadow_discovery_report.v1"
        report["verification_summary"]["confirmed"] = 99  # count drift
        (artifacts / "report.json").write_text(json.dumps(report), encoding="utf-8")
        log = json.loads((artifacts / "run_log.json").read_text(encoding="utf-8"))
        del log["agents_unavailable"]
        (artifacts / "run_log.json").write_text(json.dumps(log), encoding="utf-8")
        ok, issues = check_acceptance(artifacts)
        assert not ok
        joined = " ".join(issues)
        assert "not v2" in joined and "disagree" in joined and "capability" in joined

    def test_resolver_line_out_of_range_raises(self, tmp_path):
        f = tmp_path / "sample.txt"; f.write_text("one\n", encoding="utf-8")
        resolver = file_resolver_for(tmp_path)
        ref = EvidenceRef(source_type="file", source="sample.txt",
                          locator="line:99", observed_value="x")
        with pytest.raises(ValueError, match="out of range"):
            resolver(ref)


class TestLiveScanRedaction:
    """WQ-UNI-3562 (REQ-3562-002): planted secret must never reach report.json
    through the live_host_scan bypass path."""

    def test_planted_secret_redacted_end_to_end(self, tmp_path, monkeypatch):
        import runtime.discovery.scanners.host_process as hp
        from src.protocols.runtime.discovery.harness.internal_run import live_host_scan

        # Real ACTION_CLASS_SIGNALS text — action_classifier rejects unknown
        # signal keys, so the secret rides in the value.
        signal = "tool/function-calling enabled in agent config"
        metadata_secret = "sk-plantedmetadatasecret1234567890AB"
        name_secret = "sk-plantednamesecret9876543210ZYXWVU"

        class StubScanner:
            def scan(self, environment_id):
                return [DiscoveredAgent(
                    agent_id="a-planted",
                    agent_name=f"{name_secret} (host_process)",
                    agent_type="llm",
                    discovered_at="2026-07-02T00:00:00+00:00",
                    source_provider="host_process",
                    metadata={"observed_signals": {signal: metadata_secret}},
                )]

        monkeypatch.setattr(hp, "HostProcessScanner", StubScanner)

        outdir = tmp_path / "agent_out"; outdir.mkdir()
        artifacts = tmp_path / "artifacts"
        run_internal(scan=live_host_scan, agent_output_dir=outdir,
                     repo_root=tmp_path, out_dir=artifacts)

        report_text = (artifacts / "report.json").read_text(encoding="utf-8")
        assert metadata_secret not in report_text
        assert name_secret not in report_text
        assert "[REDACTED:secret-format]" in report_text
        # REQ-3562-003: redaction markers must not trip check_acceptance
        ok, issues = check_acceptance(artifacts)
        assert ok, issues


class TestLiveScanAndCli:
    def test_live_host_scan_shape(self):
        # real psutil pass over this machine — read-only by construction
        from src.protocols.runtime.discovery.harness.internal_run import live_host_scan
        sr = live_host_scan()
        assert sr.providers_used == ("host_process",)
        assert sr.provider_statuses["aws_cloud"] == "not_scanned"
        assert sr.summary.total_agents_found == len(sr.discovered_agents)

    def test_cli_check_pass_and_fail(self, tmp_path):
        from src.protocols.runtime.discovery.harness.internal_run import main
        repo = tmp_path / "repo"; repo.mkdir()
        (repo / "sample.txt").write_text("hello evidence\n", encoding="utf-8")
        outdir = tmp_path / "agent_out"; outdir.mkdir()
        (outdir / "privacy_data_exposure.json").write_text(
            json.dumps([_finding_json("f-real")]), encoding="utf-8")
        artifacts = tmp_path / "artifacts"
        rc = main(["--agent-output-dir", str(outdir), "--repo-root", str(repo),
                   "--out-dir", str(artifacts), "--check"])
        assert rc == 0
        # break the artifact -> --check on a rerun-less dir still flags
        (artifacts / "run_log.json").unlink()
        ok, issues = check_acceptance(artifacts)
        assert not ok
        # main without --check returns 0 and skips acceptance
        rc2 = main(["--agent-output-dir", str(outdir), "--repo-root", str(repo),
                    "--out-dir", str(artifacts)])
        assert rc2 == 0

    def test_cli_check_fail_exit_code(self, tmp_path):
        from src.protocols.runtime.discovery.harness.internal_run import main
        repo = tmp_path / "repo"; repo.mkdir()
        (repo / "sample.txt").write_text("hello evidence\n", encoding="utf-8")
        outdir = tmp_path / "agent_out"; outdir.mkdir()
        artifacts = tmp_path / "artifacts"
        # run, then corrupt the report version so --check fails on rerun
        main(["--agent-output-dir", str(outdir), "--repo-root", str(repo),
              "--out-dir", str(artifacts)])
        report = json.loads((artifacts / "report.json").read_text(encoding="utf-8"))
        report["schema_version"] = "shadow_discovery_report.v1"
        (artifacts / "report.json").write_text(json.dumps(report), encoding="utf-8")
        ok, issues = check_acceptance(artifacts)
        assert not ok and any("not v2" in i for i in issues)

    def test_cli_check_failure_returns_1(self, tmp_path, monkeypatch):
        import runtime.discovery.harness.internal_run as ir
        repo = tmp_path / "repo"; repo.mkdir()
        outdir = tmp_path / "agent_out"; outdir.mkdir()
        monkeypatch.setattr(ir, "check_acceptance",
                            lambda out: (False, ["forced failure"]))
        rc = ir.main(["--agent-output-dir", str(outdir), "--repo-root",
                      str(repo), "--out-dir", str(tmp_path / "a"), "--check"])
        assert rc == 1
