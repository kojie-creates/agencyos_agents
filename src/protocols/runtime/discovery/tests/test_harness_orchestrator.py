"""WQ-HARNESS-05 — Orchestration harness tests.

map -> profile -> dispatch -> verify -> triage -> control -> report.
Deterministic control flow; AI lives only inside injected bounded steps;
every AI output is gated by D0.3 before it influences later steps;
Control-Design sees only CONFIRMED findings; capability-honest run log.
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.discovery.action_profile import ActionProfile
from src.protocols.runtime.discovery.agent_contracts import ContractViolation, HarnessAgentKind
from src.protocols.runtime.discovery.harness import HarnessResult, HarnessRunLog, run_harness
from src.protocols.runtime.discovery.schema import (
    DiscoveredAgent,
    ScanResult,
    ScanSummary,
    ShadowAgentDiscoveryReport,
)
from src.protocols.runtime.discovery.verification import EvidenceRef, Finding


# ---------------------------------------------------------------------------
# Fakes (deterministic — no AI, no network)
# ---------------------------------------------------------------------------

def _scan_result() -> ScanResult:
    return ScanResult(
        scan_id="s-1", environment_id="env-1",
        scanned_at="2026-06-10T00:00:00+00:00",
        providers_used=("cloud_api",),
        discovered_agents=(DiscoveredAgent(
            agent_id="agent-1", agent_name="bot", agent_type="llm",
            discovered_at="2026-06-10T00:00:00+00:00",
            source_provider="cloud_api"),),
        risk_classifications=(), summary=ScanSummary(1, 0, 0, 0, 1),
    )


def _profiler(scan_result: ScanResult) -> tuple[ActionProfile, ...]:
    return (ActionProfile(
        agent_id="agent-1", actions=(),
        profiled_at="2026-06-10T00:00:00+00:00"),)


def _ref(value="observed"):
    return EvidenceRef(source_type="scan", source="s-1",
                       locator="agent-1/iam", observed_value=value)


def _finding(fid, kind, value="observed"):
    return Finding(
        finding_id=fid, claim=f"claim-{fid}", severity="high",
        evidence_refs=(_ref(value),), reproduction="re-read scan-1",
        producing_agent=kind.value,
    )


def _resolvers(present=("observed",)):
    # confirms refs whose observed_value is in `present`; refutes others
    return {"scan": lambda ref: ref.observed_value
            if ref.observed_value in present else "SOMETHING-ELSE"}


def _runners(privacy=(), jurisdiction=(), evidence_gap=(), control=()):
    return {
        HarnessAgentKind.privacy_data_exposure: lambda ctx: privacy,
        HarnessAgentKind.jurisdiction: lambda ctx: jurisdiction,
        HarnessAgentKind.evidence_gap: lambda ctx: evidence_gap,
        HarnessAgentKind.control_design: lambda confirmed: control,
    }


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

class TestHappyPath:
    def test_confirmed_finding_flows_to_control_and_report(self):
        good = _finding("f-good", HarnessAgentKind.privacy_data_exposure)
        gate = _finding("f-gate", HarnessAgentKind.control_design)
        seen_by_control = []

        runners = _runners(privacy=(good,), control=(gate,))
        def control(confirmed):
            seen_by_control.extend(confirmed)
            return (gate,)
        runners[HarnessAgentKind.control_design] = control

        result = run_harness(
            scan=_scan_result, profiler=_profiler,
            agent_runners=runners, resolvers=_resolvers(),
        )
        assert isinstance(result, HarnessResult)
        assert [f.finding_id for f in result.triage.confirmed] == ["f-good"]
        assert [f.finding_id for f in seen_by_control] == ["f-good"]
        assert [f.finding_id for f in result.control_findings] == ["f-gate"]

    def test_report_is_v2_with_profiles_and_verification_summary(self):
        result = run_harness(
            scan=_scan_result, profiler=_profiler,
            agent_runners=_runners(
                privacy=(_finding("f1", HarnessAgentKind.privacy_data_exposure),)),
            resolvers=_resolvers(),
        )
        report = result.report
        assert isinstance(report, ShadowAgentDiscoveryReport)
        assert report.schema_version == "shadow_discovery_report.v2"
        d = report.to_dict()
        assert d["action_profiles"][0]["agent_id"] == "agent-1"
        assert d["verification_summary"]["confirmed"] == 1
        assert d["harness_run_log"]["agents_run"]

    def test_deterministic(self):
        kwargs = dict(scan=_scan_result, profiler=_profiler,
                      agent_runners=_runners(), resolvers=_resolvers())
        r1, r2 = run_harness(**kwargs), run_harness(**kwargs)
        assert r1.run_log.to_dict()["agents_run"] == r2.run_log.to_dict()["agents_run"]
        assert len(r1.triage.confirmed) == len(r2.triage.confirmed) == 0


# ---------------------------------------------------------------------------
# Verification gating
# ---------------------------------------------------------------------------

class TestGating:
    def test_refuted_finding_never_reaches_control(self):
        bad = _finding("f-bad", HarnessAgentKind.privacy_data_exposure,
                       value="fabricated")
        seen_by_control = []
        runners = _runners(privacy=(bad,))
        runners[HarnessAgentKind.control_design] = (
            lambda confirmed: seen_by_control.extend(confirmed) or ())

        result = run_harness(scan=_scan_result, profiler=_profiler,
                             agent_runners=runners, resolvers=_resolvers())
        assert seen_by_control == []
        assert [f.finding_id for f in result.triage.refuted_dropped] == ["f-bad"]

    def test_unconfirmed_labelled_not_passed_to_control(self):
        # source_type "cloud" has no resolver -> COULD_NOT_CHECK
        cnc = Finding(
            finding_id="f-unk", claim="c", severity="low",
            evidence_refs=(EvidenceRef(source_type="cloud", source="x",
                                       locator="y", observed_value="z"),),
            reproduction="r",
            producing_agent=HarnessAgentKind.jurisdiction.value,
        )
        seen_by_control = []
        runners = _runners(jurisdiction=(cnc,))
        runners[HarnessAgentKind.control_design] = (
            lambda confirmed: seen_by_control.extend(confirmed) or ())

        result = run_harness(scan=_scan_result, profiler=_profiler,
                             agent_runners=runners, resolvers=_resolvers())
        assert seen_by_control == []
        assert [f.finding_id for f in result.triage.unconfirmed] == ["f-unk"]

    def test_control_findings_are_also_verified(self):
        # control emits an unverifiable finding -> not in confirmed control set
        unverifiable = Finding(
            finding_id="g-unk", claim="needs consent gate", severity="high",
            evidence_refs=(EvidenceRef(source_type="cloud", source="x",
                                       locator="y", observed_value="z"),),
            reproduction="r",
            producing_agent=HarnessAgentKind.control_design.value,
        )
        runners = _runners()
        runners[HarnessAgentKind.control_design] = lambda confirmed: (unverifiable,)
        result = run_harness(scan=_scan_result, profiler=_profiler,
                             agent_runners=runners, resolvers=_resolvers())
        assert result.control_findings == ()

    def test_contract_violation_fails_loud(self):
        zero_evidence = Finding(
            finding_id="f-naked", claim="c", severity="low",
            evidence_refs=(), reproduction="r",
            producing_agent=HarnessAgentKind.privacy_data_exposure.value,
        )
        with pytest.raises(ContractViolation):
            run_harness(scan=_scan_result, profiler=_profiler,
                        agent_runners=_runners(privacy=(zero_evidence,)),
                        resolvers=_resolvers())


# ---------------------------------------------------------------------------
# Capability honesty
# ---------------------------------------------------------------------------

class TestCapabilityHonesty:
    def test_missing_runner_logged_not_silent(self):
        runners = _runners()
        del runners[HarnessAgentKind.evidence_gap]
        result = run_harness(scan=_scan_result, profiler=_profiler,
                             agent_runners=runners, resolvers=_resolvers())
        assert "evidence_gap" in result.run_log.agents_unavailable
        assert "evidence_gap" not in result.run_log.agents_run

    def test_missing_control_runner_logged_not_silent(self):
        runners = _runners()
        del runners[HarnessAgentKind.control_design]
        result = run_harness(scan=_scan_result, profiler=_profiler,
                             agent_runners=runners, resolvers=_resolvers())
        assert "control_design" in result.run_log.agents_unavailable
        assert result.control_findings == ()

    def test_run_log_counts(self):
        good = _finding("f1", HarnessAgentKind.privacy_data_exposure)
        bad = _finding("f2", HarnessAgentKind.jurisdiction, value="fabricated")
        result = run_harness(
            scan=_scan_result, profiler=_profiler,
            agent_runners=_runners(privacy=(good,), jurisdiction=(bad,)),
            resolvers=_resolvers(),
        )
        log = result.run_log
        assert isinstance(log, HarnessRunLog)
        assert log.findings_total == 2
        assert log.confirmed_count == 1
        assert log.refuted_count == 1
        assert log.unconfirmed_count == 0


# ---------------------------------------------------------------------------
# Report v1 backward compatibility
# ---------------------------------------------------------------------------

class TestReportBackCompat:
    def test_v1_report_to_dict_has_no_new_keys(self):
        report = ShadowAgentDiscoveryReport(
            report_id="r-1", scan_id="s-1",
            generated_at="2026-06-10T00:00:00+00:00",
            environment_id="env-1", environment_name="Env",
            summary=ScanSummary(0, 0, 0, 0, 0),
            discovered_agents=(), executive_summary="none",
        )
        d = report.to_dict()
        assert report.schema_version == "shadow_discovery_report.v1"
        for key in ("action_profiles", "verification_summary", "harness_run_log"):
            assert key not in d
