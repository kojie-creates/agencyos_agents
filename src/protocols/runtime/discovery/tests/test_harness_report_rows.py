"""WQ-HARNESS-07 — Harness report-row wiring tests.

build_harness_report_rows joins scan + risk + ActionProfile + verification
into per-agent DiscoveredAgentRecord rows; unconfirmed findings appear only
with an explicit label, refuted findings not at all.
"""
from __future__ import annotations

from src.protocols.runtime.discovery.action_profile import ActionAssessment, ActionProfile
from src.protocols.runtime.discovery.action_taxonomy import ActionClass
from src.protocols.runtime.discovery.agent_contracts import HarnessAgentKind
from src.protocols.runtime.discovery.harness import run_harness
from src.protocols.runtime.discovery.report_generator import build_harness_report_rows
from src.protocols.runtime.discovery.schema import (
    AgentRiskLevel,
    DiscoveredAgent,
    DiscoveredAgentRecord,
    RiskClassification,
    ScanResult,
    ScanSummary,
)
from src.protocols.runtime.discovery.verification import (
    EvidenceRef,
    Finding,
    triage_findings,
    verify_finding,
)


def _agent(agent_id="agent-1"):
    return DiscoveredAgent(
        agent_id=agent_id, agent_name=f"bot-{agent_id}", agent_type="llm",
        discovered_at="2026-06-10T00:00:00+00:00", source_provider="cloud_api",
    )


def _scan(agents, risks=()):
    return ScanResult(
        scan_id="s-1", environment_id="env-1",
        scanned_at="2026-06-10T00:00:00+00:00", providers_used=("cloud_api",),
        discovered_agents=tuple(agents), risk_classifications=tuple(risks),
        summary=ScanSummary(len(agents), 0, 0, 0, len(agents)),
    )


def _risk(agent_id="agent-1"):
    return RiskClassification(
        agent_id=agent_id, risk_level=AgentRiskLevel.HIGH, risk_score=0.8,
        risk_factors=("ungoverned",), recommended_action="register in Witness",
    )


def _profile(agent_id="agent-1"):
    return ActionProfile(
        agent_id=agent_id,
        actions=(ActionAssessment(
            action_class=ActionClass.move_data, present=True, confidence=0.5,
            evidence_refs=("iam scope grants storage/database read-write :: observed=v",),
            verification_status="deterministic"),),
        profiled_at="2026-06-10T00:00:00+00:00",
    )


def _finding(fid, agent_id="agent-1", value="observed"):
    return Finding(
        finding_id=fid, claim=f"claim-{fid}", severity="high",
        evidence_refs=(EvidenceRef(source_type="scan", source="s-1",
                                   locator=f"{agent_id}/iam",
                                   observed_value=value),),
        reproduction="re-read", producing_agent="privacy_data_exposure",
    )


def _triaged(findings, resolvers):
    results = tuple(verify_finding(f, resolvers=resolvers) for f in findings)
    return triage_findings(findings=tuple(findings), results=results), results


GOOD_RESOLVERS = {"scan": lambda ref: ref.observed_value}
BAD_RESOLVERS = {"scan": lambda ref: "reality-differs"}


class TestRowBuilding:
    def test_row_joins_risk_and_action_surface(self):
        triage, results = _triaged([], {})
        rows = build_harness_report_rows(
            _scan([_agent()], risks=[_risk()]), (_profile(),), triage, results,
        )
        assert len(rows) == 1
        row = rows[0]
        assert isinstance(row, DiscoveredAgentRecord)
        assert row.agent_id == "agent-1"
        assert row.risk_level == AgentRiskLevel.HIGH
        assert row.action_surface[0]["action_class"] == "move_data"

    def test_unclassified_agent_labelled_not_fabricated(self):
        triage, results = _triaged([], {})
        rows = build_harness_report_rows(_scan([_agent()]), (), triage, results)
        assert rows[0].risk_level == AgentRiskLevel.LOW
        assert rows[0].risk_score == 0.0
        assert "unclassified" in rows[0].risk_factors

    def test_confirmed_finding_referenced_as_fact(self):
        triage, results = _triaged([_finding("f-conf")], GOOD_RESOLVERS)
        rows = build_harness_report_rows(
            _scan([_agent()], risks=[_risk()]), (), triage, results,
        )
        assert "f-conf" in rows[0].suggested_remediation
        assert "unconfirmed" not in rows[0].suggested_remediation.lower()

    def test_unconfirmed_finding_explicitly_labelled(self):
        triage, results = _triaged([_finding("f-unk")], {})  # no resolver -> CNC
        rows = build_harness_report_rows(
            _scan([_agent()], risks=[_risk()]), (), triage, results,
        )
        assert "f-unk" in rows[0].suggested_remediation
        assert "unconfirmed" in rows[0].suggested_remediation.lower()

    def test_refuted_finding_never_referenced(self):
        triage, results = _triaged([_finding("f-ref")], BAD_RESOLVERS)
        rows = build_harness_report_rows(
            _scan([_agent()], risks=[_risk()]), (), triage, results,
        )
        assert "f-ref" not in rows[0].suggested_remediation

    def test_finding_attaches_only_to_matching_agent(self):
        triage, results = _triaged([_finding("f-1", agent_id="agent-1")],
                                   GOOD_RESOLVERS)
        rows = build_harness_report_rows(
            _scan([_agent("agent-1"), _agent("agent-2")]), (), triage, results,
        )
        by_id = {r.agent_id: r for r in rows}
        assert "f-1" in by_id["agent-1"].suggested_remediation
        assert "f-1" not in by_id["agent-2"].suggested_remediation


class TestBackCompat:
    def test_v1_record_to_dict_has_no_new_keys(self):
        record = DiscoveredAgentRecord(
            agent_name="a", agent_type="llm", risk_level=AgentRiskLevel.LOW,
            risk_score=0.1, risk_factors=(), suggested_remediation="none",
        )
        d = record.to_dict()
        assert "agent_id" not in d
        assert "action_surface" not in d


class TestOrchestratorIntegration:
    def test_harness_report_carries_rows(self):
        result = run_harness(
            scan=lambda: _scan([_agent()], risks=[_risk()]),
            profiler=lambda sr: (_profile(),),
            agent_runners={k: (lambda confirmed: ()) if k == HarnessAgentKind.control_design
                           else (lambda ctx: ()) for k in HarnessAgentKind},
            resolvers=GOOD_RESOLVERS,
        )
        d = result.report.to_dict()
        assert d["discovered_agents"][0]["agent_id"] == "agent-1"
        assert d["discovered_agents"][0]["action_surface"][0]["action_class"] == "move_data"
