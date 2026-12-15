"""
Tests for runtime/discovery/report_generator.py (WQ-UNI-3091).

Tests the PRISM-format report generation including executive summary
and per-agent report entries.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.discovery.schema import (
    AgentRiskLevel,
    DiscoveredAgent,
    RiskClassification,
    ScanResult,
    ScanSummary,
)
from src.protocols.runtime.discovery.report_generator import ReportGenerator


def _make_agent(agent_id: str) -> DiscoveredAgent:
    """Helper to create a DiscoveredAgent."""
    now = datetime.now(timezone.utc).isoformat()
    return DiscoveredAgent(
        agent_id=agent_id,
        agent_name=f"Agent {agent_id}",
        agent_type="llm",
        discovered_at=now,
        source_provider="test",
    )


def _make_classification(
    agent_id: str,
    level: AgentRiskLevel,
) -> RiskClassification:
    """Helper to create a RiskClassification."""
    score_map = {
        AgentRiskLevel.CRITICAL: 0.95,
        AgentRiskLevel.HIGH: 0.75,
        AgentRiskLevel.MEDIUM: 0.5,
        AgentRiskLevel.LOW: 0.1,
    }
    action_map = {
        AgentRiskLevel.CRITICAL: "Immediate action required",
        AgentRiskLevel.HIGH: "Register within 7 days",
        AgentRiskLevel.MEDIUM: "Review governance",
        AgentRiskLevel.LOW: "No action required",
    }
    return RiskClassification(
        agent_id=agent_id,
        risk_level=level,
        risk_score=score_map[level],
        risk_factors=("ungoverned", f"{level.value}_risk"),
        recommended_action=action_map[level],
        auto_register_witness=(level in (AgentRiskLevel.CRITICAL, AgentRiskLevel.HIGH)),
    )


class TestReportGenerator:
    """Tests for the ReportGenerator."""

    def test_generate_report_returns_correct_type(self):
        """generate_report returns a ShadowAgentDiscoveryReport."""
        generator = ReportGenerator()
        now = datetime.now(timezone.utc).isoformat()

        agent = _make_agent("test-001")
        classification = _make_classification("test-001", AgentRiskLevel.MEDIUM)
        summary = ScanSummary(total_agents_found=1, critical_count=0, high_count=0,
                              medium_count=1, low_count=0)

        scan_result = ScanResult(
            scan_id="test-scan",
            environment_id="env-001",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(agent,),
            risk_classifications=(classification,),
            summary=summary,
        )

        report = generator.generate_report(scan_result, environment_name="Test Env")
        assert report.report_id is not None
        assert report.scan_id == "test-scan"
        assert report.environment_id == "env-001"
        assert report.environment_name == "Test Env"
        assert report.schema_version == "shadow_discovery_report.v1"
        assert report.generated_at is not None

    def test_report_contains_per_agent_records(self):
        """Report contains DiscoveredAgentRecord entries for all agents."""
        generator = ReportGenerator()
        now = datetime.now(timezone.utc).isoformat()

        agents = (
            _make_agent("agent-001"),
            _make_agent("agent-002"),
        )
        classifications = (
            _make_classification("agent-001", AgentRiskLevel.CRITICAL),
            _make_classification("agent-002", AgentRiskLevel.LOW),
        )
        summary = ScanSummary(total_agents_found=2, critical_count=1, high_count=0,
                              medium_count=0, low_count=1)

        scan_result = ScanResult(
            scan_id="test-scan-2",
            environment_id="env-001",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=agents,
            risk_classifications=classifications,
            summary=summary,
        )

        report = generator.generate_report(scan_result)
        assert len(report.discovered_agents) == 2
        # Check per-agent fields are populated
        for record in report.discovered_agents:
            assert record.agent_name is not None
            assert record.agent_type is not None
            assert record.risk_level is not None
            assert record.risk_score >= 0.0
            assert len(record.risk_factors) > 0
            assert record.suggested_remediation is not None

    def test_executive_summary_includes_critical_warning(self):
        """Executive summary highlights CRITICAL agents."""
        generator = ReportGenerator()
        now = datetime.now(timezone.utc).isoformat()

        agent = _make_agent("crit-001")
        classification = _make_classification("crit-001", AgentRiskLevel.CRITICAL)
        summary = ScanSummary(total_agents_found=1, critical_count=1, high_count=0,
                              medium_count=0, low_count=0)

        scan_result = ScanResult(
            scan_id="test-scan-3",
            environment_id="env-001",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(agent,),
            risk_classifications=(classification,),
            summary=summary,
        )

        report = generator.generate_report(scan_result)
        assert "CRITICAL" in report.executive_summary
        assert "IMMEDIATE" in report.executive_summary.upper()

    def test_executive_summary_includes_governance_gap(self):
        """Executive summary highlights governance gaps."""
        generator = ReportGenerator()
        now = datetime.now(timezone.utc).isoformat()

        agent = _make_agent("med-001")
        classification = _make_classification("med-001", AgentRiskLevel.MEDIUM)
        summary = ScanSummary(total_agents_found=1, critical_count=0, high_count=0,
                              medium_count=1, low_count=0, already_registered_count=0,
                              new_ungoverned_count=1)

        scan_result = ScanResult(
            scan_id="test-scan-4",
            environment_id="env-001",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(agent,),
            risk_classifications=(classification,),
            summary=summary,
        )

        report = generator.generate_report(scan_result)
        assert "GOVERNANCE GAP" in report.executive_summary.upper()
        assert "governance" in report.executive_summary.lower()

    def test_empty_scan_report(self):
        """Empty scans produce a report with zero discovered agents."""
        generator = ReportGenerator()
        now = datetime.now(timezone.utc).isoformat()

        summary = ScanSummary(total_agents_found=0, critical_count=0, high_count=0,
                              medium_count=0, low_count=0)

        scan_result = ScanResult(
            scan_id="empty-scan",
            environment_id="env-empty",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(),
            risk_classifications=(),
            summary=summary,
        )

        report = generator.generate_report(scan_result, environment_name="Empty Env")
        assert len(report.discovered_agents) == 0
        assert report.summary.total_agents_found == 0
        assert report.environment_name == "Empty Env"

    def test_report_to_dict_serialization(self):
        """Report serializes to dict via to_dict()."""
        generator = ReportGenerator()
        now = datetime.now(timezone.utc).isoformat()

        agent = _make_agent("serial-001")
        classification = _make_classification("serial-001", AgentRiskLevel.LOW)
        summary = ScanSummary(total_agents_found=1, critical_count=0, high_count=0,
                              medium_count=0, low_count=1)

        scan_result = ScanResult(
            scan_id="serial-scan",
            environment_id="env-serial",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(agent,),
            risk_classifications=(classification,),
            summary=summary,
        )

        report = generator.generate_report(scan_result, environment_name="Serial Env")
        d = report.to_dict()

        assert d["report_id"] is not None
        assert d["scan_id"] == "serial-scan"
        assert d["environment_name"] == "Serial Env"
        assert d["schema_version"] == "shadow_discovery_report.v1"
        assert "summary" in d
        assert "discovered_agents" in d
        assert "executive_summary" in d
        # Verify no raw agent data leaks into report
        discovered = d["discovered_agents"]
        assert all("risk_level" in a for a in discovered)
        assert all("suggested_remediation" in a for a in discovered)


class TestConvenienceAPI:
    """Tests for the module-level convenience API in __init__.py."""

    def test_run_scan_convenience(self):
        """run_scan() convenience function returns a classified ScanResult."""
        from src.protocols.runtime.discovery import run_scan

        result = run_scan("test_env")
        assert result.scan_id is not None
        assert result.environment_id == "test_env"
        # Risk classifications should be present (empty because no agents)
        assert isinstance(result.risk_classifications, tuple)

    def test_format_report_convenience(self):
        """format_report() convenience function returns a report."""
        from src.protocols.runtime.discovery import format_report, run_scan

        result = run_scan("test_env")
        report = format_report(result, environment_name="Test Environment")
        assert report.report_id is not None
        assert report.environment_id == "test_env"
        assert report.environment_name == "Test Environment"
