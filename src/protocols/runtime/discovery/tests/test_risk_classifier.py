"""
Tests for runtime/discovery/risk_classifier.py (WQ-UNI-3091).

Tests the risk classification taxonomy: critical/high/medium/low.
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
from src.protocols.runtime.discovery.risk_classifier import RiskClassifier


def _make_agent(
    agent_id: str,
    *,
    is_active: bool = True,
    has_production_access: bool = False,
    has_secrets: bool = False,
    is_autonomous: bool = False,
    has_non_prod_access: bool = False,
    is_sandboxed: bool = False,
) -> DiscoveredAgent:
    """Helper to create a DiscoveredAgent with metadata."""
    now = datetime.now(timezone.utc).isoformat()
    metadata = {
        "is_active": is_active,
        "has_production_data_access": has_production_access,
        "has_secrets_access": has_secrets,
        "is_autonomous": is_autonomous,
        "has_non_production_data_access": has_non_prod_access,
        "is_sandboxed": is_sandboxed,
    }
    return DiscoveredAgent(
        agent_id=agent_id,
        agent_name=f"Agent {agent_id}",
        agent_type="llm",
        discovered_at=now,
        source_provider="test",
        metadata=metadata,
    )


class TestRiskClassifier:
    """Tests for the RiskClassifier."""

    def test_classify_critical(self):
        """Active, ungoverned agent with production data access is CRITICAL."""
        classifier = RiskClassifier()
        agent = _make_agent(
            "agent-001",
            is_active=True,
            has_production_access=True,
            is_autonomous=True,
        )
        result = classifier.classify_agent(agent)
        assert result.risk_level == AgentRiskLevel.CRITICAL
        assert result.risk_score >= 0.9
        assert result.auto_register_witness is True
        assert "production_data_access" in result.risk_factors

    def test_classify_critical_with_secrets(self):
        """Agent with secrets access is also CRITICAL."""
        classifier = RiskClassifier()
        agent = _make_agent(
            "agent-002",
            is_active=True,
            has_secrets=True,
            is_autonomous=True,
        )
        result = classifier.classify_agent(agent)
        assert result.risk_level == AgentRiskLevel.CRITICAL
        assert "secrets_access" in result.risk_factors

    def test_classify_high(self):
        """Active, ungoverned agent with non-prod access is HIGH."""
        classifier = RiskClassifier()
        agent = _make_agent(
            "agent-003",
            is_active=True,
            has_non_prod_access=True,
        )
        result = classifier.classify_agent(agent)
        assert result.risk_level == AgentRiskLevel.HIGH
        assert result.risk_score >= 0.7
        assert result.auto_register_witness is True

    def test_classify_medium_sandboxed(self):
        """Active, sandboxed agent is MEDIUM."""
        classifier = RiskClassifier()
        agent = _make_agent(
            "agent-004",
            is_active=True,
            is_sandboxed=True,
        )
        result = classifier.classify_agent(agent)
        assert result.risk_level == AgentRiskLevel.MEDIUM
        assert result.risk_score >= 0.3
        assert result.auto_register_witness is False

    def test_classify_low_inactive(self):
        """Inactive agent is LOW risk."""
        classifier = RiskClassifier()
        agent = _make_agent(
            "agent-005",
            is_active=False,
        )
        result = classifier.classify_agent(agent)
        assert result.risk_level == AgentRiskLevel.LOW
        assert result.risk_score <= 0.2
        assert result.auto_register_witness is False

    def test_classify_registered_in_witness(self):
        """Agent already in Witness is LOW regardless of other factors."""
        classifier = RiskClassifier()
        agent = _make_agent(
            "agent-006",
            is_active=True,
            has_production_access=True,
            is_autonomous=True,
        )
        result = classifier.classify_agent(agent, is_registered_in_witness=True)
        assert result.risk_level == AgentRiskLevel.LOW
        assert result.auto_register_witness is False
        assert "already_registered" in result.risk_factors

    def test_classify_default_medium(self):
        """Active ungoverned agent without specific signals defaults to MEDIUM."""
        classifier = RiskClassifier()
        agent = _make_agent("agent-007", is_active=True)
        result = classifier.classify_agent(agent)
        assert result.risk_level == AgentRiskLevel.MEDIUM
        assert result.risk_score == 0.5

    def test_classify_scan_result_updates_summary(self):
        """classify_scan updates the ScanResult summary counts correctly."""
        classifier = RiskClassifier()
        now = datetime.now(timezone.utc).isoformat()

        agents = (
            _make_agent("crit-1", is_active=True, has_production_access=True, is_autonomous=True),
            _make_agent("high-1", is_active=True, has_non_prod_access=True),
            _make_agent("med-1", is_active=True, is_sandboxed=True),
            _make_agent("low-1", is_active=False),
        )

        empty_summary = ScanSummary(total_agents_found=0, critical_count=0, high_count=0,
                                    medium_count=0, low_count=0)

        scan_result = ScanResult(
            scan_id="test-scan-001",
            environment_id="test_env",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=agents,
            risk_classifications=(),
            summary=empty_summary,
        )

        classified = classifier.classify_scan(scan_result)

        assert len(classified.risk_classifications) == 4
        assert classified.summary.total_agents_found == 4
        assert classified.summary.critical_count == 1
        assert classified.summary.high_count == 1
        assert classified.summary.medium_count == 1
        assert classified.summary.low_count == 1

    def test_classify_scan_with_registered_ids(self):
        """classify_scan correctly handles pre-registered agents."""
        classifier = RiskClassifier()
        now = datetime.now(timezone.utc).isoformat()

        agent = _make_agent("reg-1", is_active=True, has_production_access=True, is_autonomous=True)

        empty_summary = ScanSummary(total_agents_found=0, critical_count=0, high_count=0,
                                    medium_count=0, low_count=0)

        scan_result = ScanResult(
            scan_id="test-scan-002",
            environment_id="test_env",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(agent,),
            risk_classifications=(),
            summary=empty_summary,
        )

        classified = classifier.classify_scan(scan_result, registered_agent_ids={"reg-1"})

        assert len(classified.risk_classifications) == 1
        assert classified.risk_classifications[0].risk_level == AgentRiskLevel.LOW
        assert classified.summary.already_registered_count == 1
        assert classified.summary.new_ungoverned_count == 0


class TestRiskScoreValidation:
    """Tests for RiskClassification score validation."""

    def test_valid_scores(self):
        """Scores in valid range [0.0, 1.0] are accepted."""
        for score in [0.0, 0.5, 1.0]:
            rc = RiskClassification(
                agent_id="test",
                risk_level=AgentRiskLevel.LOW,
                risk_score=score,
                risk_factors=("test",),
                recommended_action="None",
            )
            assert rc.risk_score == score

    def test_invalid_scores(self):
        """Scores outside [0.0, 1.0] raise ValueError."""
        for score in [-0.1, 1.1, 100]:
            with pytest.raises(ValueError, match="risk_score must be 0.0-1.0"):
                RiskClassification(
                    agent_id="test",
                    risk_level=AgentRiskLevel.LOW,
                    risk_score=score,
                    risk_factors=("test",),
                    recommended_action="None",
                )
