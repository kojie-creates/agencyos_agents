"""
Shadow AI Agent Discovery - Witness Bridge (WQ-UNI-3091).

Bridges discovered agents into the Witness registration pipeline.
For CRITICAL and HIGH risk agents, emits Witness events and generates
registration recommendations. Follows the existing Witness pattern
established in runtime/witness/emitter.py.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.discovery.schema import (
    AgentRiskLevel,
    DiscoveredAgent,
    RegistrationStatus,
    RiskClassification,
    ScanResult,
    WitnessRegistrationRecommendation,
)
from src.protocols.runtime.witness.emitter import emit_discovery_finding


# ---------------------------------------------------------------------------
# Witness bridge
# ---------------------------------------------------------------------------

class WitnessBridge:
    """Bridges discovered agents into the Witness registration pipeline.

    For CRITICAL and HIGH risk agents, emits Witness events and generates
    registration recommendations. LOWER risk agents are logged but do not
    trigger automatic registration.

    Uses the existing emit_witness_event() API from runtime/witness/emitter.py.
    """

    def __init__(self, project_root: Optional[str] = None) -> None:
        """Initialize the Witness bridge.

        Parameters
        ----------
        project_root : str | None
            Optional project root path override for Witness log location.
        """
        self._project_root = project_root

    def process_scan_result(
        self,
        scan_result: ScanResult,
    ) -> list[WitnessRegistrationRecommendation]:
        """Process a classified scan result through the Witness pipeline.

        For each discovered agent with CRITICAL or HIGH risk:
        1. Emit a "shadow_agent.discovered" Witness event
        2. Generate a WitnessRegistrationRecommendation

        Lower risk agents are noted but do not trigger Witness events.

        Parameters
        ----------
        scan_result : ScanResult
            Classified scan result with risk assessments.

        Returns
        -------
        list[WitnessRegistrationRecommendation]
            Registration recommendations generated for high-risk agents.
        """
        recommendations: list[WitnessRegistrationRecommendation] = []

        # Build lookup: agent_id -> risk classification
        risk_map: dict[str, RiskClassification] = {}
        for rc in scan_result.risk_classifications:
            risk_map[rc.agent_id] = rc

        for agent in scan_result.discovered_agents:
            rc = risk_map.get(agent.agent_id)
            if rc is None:
                continue

            if rc.risk_level in (AgentRiskLevel.CRITICAL, AgentRiskLevel.HIGH):
                recommendation = self._emit_and_recommend(
                    agent,
                    rc,
                    scan_id=scan_result.scan_id,
                    environment_id=scan_result.environment_id,
                )
                recommendations.append(recommendation)

        return recommendations

    def _emit_and_recommend(
        self,
        agent: DiscoveredAgent,
        risk: RiskClassification,
        *,
        scan_id: str = "",
        environment_id: str = "",
    ) -> WitnessRegistrationRecommendation:
        """Emit a Witness event and generate registration recommendation.

        Parameters
        ----------
        agent : DiscoveredAgent
            The discovered agent.
        risk : RiskClassification
            The agent's risk classification.

        Returns
        -------
        WitnessRegistrationRecommendation
            Recommendation for Witness registration.
        """
        # Generate recommended controls based on risk level
        if risk.risk_level == AgentRiskLevel.CRITICAL:
            recommended_controls = (
                "immediate_access_revocation",
                "witness_registration",
                "governance_control_application",
                "incident_review",
            )
        else:
            recommended_controls = (
                "witness_registration",
                "governance_control_application",
            )

        # Emit typed shadow-agent discovery event to Witness log (WQ-UNI-3147).
        from pathlib import Path as _Path
        emit_discovery_finding(
            scan_id=scan_id or f"scan_{agent.agent_id}",
            environment_id=environment_id or "unknown",
            agent_id=agent.agent_id,
            agent_name=agent.agent_name,
            risk_level=risk.risk_level.value if hasattr(risk.risk_level, "value") else str(risk.risk_level),
            recommended_controls=recommended_controls,
            project_root=_Path(self._project_root) if self._project_root else None,
        )

        recommendation = WitnessRegistrationRecommendation(
            agent_id=agent.agent_id,
            agent_name=agent.agent_name,
            risk_level=risk.risk_level,
            recommended_controls=recommended_controls,
            generated_at=datetime.now(timezone.utc).isoformat(),
            status=(
                RegistrationStatus.SUBMITTED
                if risk.auto_register_witness
                else RegistrationStatus.PENDING
            ),
        )

        return recommendation

    def register_agent(
        self,
        agent: DiscoveredAgent,
        risk: RiskClassification,
    ) -> WitnessRegistrationRecommendation:
        """Manually register an agent in Witness.

        Called for agents that were not auto-registered (MEDIUM/LOW risk)
        but a stakeholder decides to register them anyway.

        Parameters
        ----------
        agent : DiscoveredAgent
            The discovered agent to register.
        risk : RiskClassification
            The agent's risk classification.

        Returns
        -------
        WitnessRegistrationRecommendation
            The resulting registration recommendation.
        """
        recommendation = self._emit_and_recommend(agent, risk)

        # Override status to REGISTERED for manual registration
        recommendation = WitnessRegistrationRecommendation(
            agent_id=recommendation.agent_id,
            agent_name=recommendation.agent_name,
            risk_level=recommendation.risk_level,
            recommended_controls=recommendation.recommended_controls,
            generated_at=recommendation.generated_at,
            status=RegistrationStatus.REGISTERED,
        )

        return recommendation
