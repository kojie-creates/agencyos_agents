"""
Tests for runtime/discovery/witness_bridge.py (WQ-UNI-3091).

Tests the Witness bridge integration for CRITICAL and HIGH risk agents.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.discovery.schema import (
    AgentRiskLevel,
    DiscoveredAgent,
    RegistrationStatus,
    RiskClassification,
    ScanResult,
    ScanSummary,
)
from src.protocols.runtime.discovery.witness_bridge import WitnessBridge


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
    return RiskClassification(
        agent_id=agent_id,
        risk_level=level,
        risk_score=0.9 if level == AgentRiskLevel.CRITICAL else 0.5,
        risk_factors=("test",),
        recommended_action="Test action",
        auto_register_witness=(level in (AgentRiskLevel.CRITICAL, AgentRiskLevel.HIGH)),
    )


class TestWitnessBridge:
    """Tests for the WitnessBridge."""

    def test_process_critical_agent_creates_recommendation(self):
        """CRITICAL agents get a Witness registration recommendation."""
        bridge = WitnessBridge()
        now = datetime.now(timezone.utc).isoformat()

        agent = _make_agent("crit-001")
        classification = _make_classification("crit-001", AgentRiskLevel.CRITICAL)
        summary = ScanSummary(total_agents_found=1, critical_count=1, high_count=0,
                              medium_count=0, low_count=0)

        scan_result = ScanResult(
            scan_id="test-scan-001",
            environment_id="test_env",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(agent,),
            risk_classifications=(classification,),
            summary=summary,
        )

        recommendations = bridge.process_scan_result(scan_result)
        assert len(recommendations) == 1
        rec = recommendations[0]
        assert rec.agent_id == "crit-001"
        assert rec.risk_level == AgentRiskLevel.CRITICAL
        assert len(rec.recommended_controls) > 0
        assert rec.generated_at is not None

    def test_process_high_agent_creates_recommendation(self):
        """HIGH agents get a Witness registration recommendation."""
        bridge = WitnessBridge()
        now = datetime.now(timezone.utc).isoformat()

        agent = _make_agent("high-001")
        classification = _make_classification("high-001", AgentRiskLevel.HIGH)
        summary = ScanSummary(total_agents_found=1, critical_count=0, high_count=1,
                              medium_count=0, low_count=0)

        scan_result = ScanResult(
            scan_id="test-scan-002",
            environment_id="test_env",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(agent,),
            risk_classifications=(classification,),
            summary=summary,
        )

        recommendations = bridge.process_scan_result(scan_result)
        assert len(recommendations) == 1
        assert recommendations[0].agent_id == "high-001"

    def test_process_medium_agent_no_recommendation(self):
        """MEDIUM agents do NOT get auto-recommendation."""
        bridge = WitnessBridge()
        now = datetime.now(timezone.utc).isoformat()

        agent = _make_agent("med-001")
        classification = _make_classification("med-001", AgentRiskLevel.MEDIUM)
        summary = ScanSummary(total_agents_found=1, critical_count=0, high_count=0,
                              medium_count=1, low_count=0)

        scan_result = ScanResult(
            scan_id="test-scan-003",
            environment_id="test_env",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(agent,),
            risk_classifications=(classification,),
            summary=summary,
        )

        recommendations = bridge.process_scan_result(scan_result)
        assert len(recommendations) == 0

    def test_process_low_agent_no_recommendation(self):
        """LOW agents do NOT get auto-recommendation."""
        bridge = WitnessBridge()
        now = datetime.now(timezone.utc).isoformat()

        agent = _make_agent("low-001")
        classification = _make_classification("low-001", AgentRiskLevel.LOW)
        summary = ScanSummary(total_agents_found=1, critical_count=0, high_count=0,
                              medium_count=0, low_count=1)

        scan_result = ScanResult(
            scan_id="test-scan-004",
            environment_id="test_env",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(agent,),
            risk_classifications=(classification,),
            summary=summary,
        )

        recommendations = bridge.process_scan_result(scan_result)
        assert len(recommendations) == 0

    def test_register_agent_returns_registered_status(self):
        """Manual register_agent returns REGISTERED status."""
        bridge = WitnessBridge()
        agent = _make_agent("manual-001")
        classification = _make_classification("manual-001", AgentRiskLevel.MEDIUM)

        recommendation = bridge.register_agent(agent, classification)
        assert recommendation.status == RegistrationStatus.REGISTERED
        assert recommendation.agent_id == "manual-001"

    def test_empty_scan_result(self):
        """Empty scan results produce no recommendations."""
        bridge = WitnessBridge()
        now = datetime.now(timezone.utc).isoformat()

        summary = ScanSummary(total_agents_found=0, critical_count=0, high_count=0,
                              medium_count=0, low_count=0)

        scan_result = ScanResult(
            scan_id="test-scan-empty",
            environment_id="test_env",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(),
            risk_classifications=(),
            summary=summary,
        )

        recommendations = bridge.process_scan_result(scan_result)
        assert len(recommendations) == 0

    def test_critical_controls_include_incident_review(self):
        """CRITICAL agents get more extensive controls including incident review."""
        bridge = WitnessBridge()
        now = datetime.now(timezone.utc).isoformat()

        agent = _make_agent("crit-controls")
        classification = _make_classification("crit-controls", AgentRiskLevel.CRITICAL)
        summary = ScanSummary(total_agents_found=1, critical_count=1, high_count=0,
                              medium_count=0, low_count=0)

        scan_result = ScanResult(
            scan_id="test-scan-005",
            environment_id="test_env",
            scanned_at=now,
            providers_used=("test",),
            discovered_agents=(agent,),
            risk_classifications=(classification,),
            summary=summary,
        )

        recommendations = bridge.process_scan_result(scan_result)
        assert len(recommendations) == 1
        controls = recommendations[0].recommended_controls
        assert "incident_review" in controls
        assert "immediate_access_revocation" in controls
