"""WQ-UNI-3147 — WitnessBridge writes event_type=shadow_agent.discovered."""
from __future__ import annotations

import json
from pathlib import Path

from src.protocols.runtime.discovery.schema import (
    AgentRiskLevel,
    DiscoveredAgent,
    RiskClassification,
    ScanResult,
    ScanSummary,
)
from src.protocols.runtime.discovery.witness_bridge import WitnessBridge


def _build_scan_result(*, risk_level: AgentRiskLevel = AgentRiskLevel.CRITICAL) -> ScanResult:
    agent = DiscoveredAgent(
        agent_id="agent-1",
        agent_name="Test Agent",
        agent_type="llm",
        discovered_at="2026-05-02T00:00:00Z",
        source_provider="cloud_api",
    )
    risk = RiskClassification(
        agent_id="agent-1",
        risk_level=risk_level,
        risk_score=0.95,
        risk_factors=("ungoverned",),
        recommended_action="register",
        auto_register_witness=True,
    )
    return ScanResult(
        scan_id="scan-A",
        environment_id="env-prod",
        scanned_at="2026-05-02T00:00:00Z",
        providers_used=("cloud_api",),
        discovered_agents=(agent,),
        risk_classifications=(risk,),
        summary=ScanSummary(
            total_agents_found=1,
            critical_count=1,
            high_count=0,
            medium_count=0,
            low_count=0,
        ),
    )


def test_witness_bridge_emits_shadow_agent_discovered(tmp_path: Path) -> None:
    bridge = WitnessBridge(project_root=str(tmp_path))
    result = _build_scan_result()
    recommendations = bridge.process_scan_result(result)
    assert len(recommendations) == 1

    log = tmp_path / "runtime_state" / "witness_events.jsonl"
    assert log.exists()
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    row = rows[0]
    assert row["event_type"] == "shadow_agent.discovered"
    assert row["scan_id"] == "scan-A"
    assert row["environment_id"] == "env-prod"
    assert row["agent_id"] == "agent-1"
    assert row["risk_level"] == "critical"
    # Critical risk gets the four-control bundle.
    assert "immediate_access_revocation" in row["recommended_controls"]


def test_witness_bridge_skips_low_risk_agents(tmp_path: Path) -> None:
    bridge = WitnessBridge(project_root=str(tmp_path))
    result = _build_scan_result(risk_level=AgentRiskLevel.LOW)
    recommendations = bridge.process_scan_result(result)
    assert recommendations == []
    log = tmp_path / "runtime_state" / "witness_events.jsonl"
    assert not log.exists()


def test_register_agent_marks_recommendation_registered(tmp_path: Path) -> None:
    from src.protocols.runtime.discovery.schema import RegistrationStatus

    bridge = WitnessBridge(project_root=str(tmp_path))
    result = _build_scan_result(risk_level=AgentRiskLevel.HIGH)
    rec = bridge.register_agent(
        result.discovered_agents[0],
        result.risk_classifications[0],
    )
    assert rec.status == RegistrationStatus.REGISTERED
