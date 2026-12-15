"""
Shadow AI Agent Risk Classifier (WQ-UNI-3091).

Classifies discovered agents into risk levels based on defined taxonomy.
Supports the PRISM-format actionable report by providing per-agent risk
assessments with remediation suggestions and Witness registration flags.
"""

from __future__ import annotations

from src.protocols.runtime.discovery.schema import (
    AgentRiskLevel,
    DiscoveredAgent,
    RiskClassification,
    ScanResult,
    ScanSummary,
)


# ---------------------------------------------------------------------------
# Risk classification taxonomy
# ---------------------------------------------------------------------------

# Risk factors that map to specific risk levels
_RISK_FACTOR_CRITICAL = frozenset({
    "active",
    "ungoverned",
    "production_data_access",
    "secrets_access",
    "autonomous_execution",
})

_RISK_FACTOR_HIGH = frozenset({
    "active",
    "ungoverned",
    "non_production_data_access",
    "human_approval_execution",
})

_RISK_FACTOR_MEDIUM = frozenset({
    "active",
    "partially_governed",
    "low_privilege",
    "sandboxed_execution",
})

_RISK_FACTOR_LOW = frozenset({
    "inactive",
    "sandboxed",
    "no_data_access",
    "test_only",
})


# ---------------------------------------------------------------------------
# Risk classifier
# ---------------------------------------------------------------------------

class RiskClassifier:
    """Classifies discovered agents into risk levels.

    Uses a deterministic scoring model based on agent metadata and
    environmental factors. Supports the critical/high/medium/low taxonomy
    defined in the architect design.
    """

    def __init__(self, *, known_governed_ids: frozenset[str] = frozenset()) -> None:
        """Initialize the classifier.

        Parameters
        ----------
        known_governed_ids:
            Frozenset of agent IDs already registered in the governance system.
            Agents whose IDs appear here are excluded from shadow classification
            (treated as already governed).
        """
        self.known_governed_ids = known_governed_ids

    def classify_agent(
        self,
        agent: DiscoveredAgent,
        *,
        is_registered_in_witness: bool = False,
    ) -> RiskClassification:
        """Classify a single discovered agent.

        Parameters
        ----------
        agent : DiscoveredAgent
            The agent to classify.
        is_registered_in_witness : bool
            Whether this agent is already registered in Witness.
            Registered agents receive a lower risk classification
            since they are already governed.

        Returns
        -------
        RiskClassification
            Per-agent risk assessment with remediation suggestion.
        """
        # Agents already in Witness are low risk by definition
        if is_registered_in_witness:
            return RiskClassification(
                agent_id=agent.agent_id,
                risk_level=AgentRiskLevel.LOW,
                risk_score=0.1,
                risk_factors=("already_registered",),
                recommended_action=(
                    "Agent is already registered in Witness governance. "
                    "No action required."
                ),
                auto_register_witness=False,
            )

        # Classify based on metadata signals
        metadata = agent.metadata or {}
        risk_factors: list[str] = ["ungoverned"]

        # Check for high-risk signals in metadata
        has_production_access = metadata.get("has_production_data_access", False)
        has_secrets = metadata.get("has_secrets_access", False)
        is_autonomous = metadata.get("is_autonomous", False)
        is_active = metadata.get("is_active", True)
        has_non_prod_access = metadata.get("has_non_production_data_access", False)
        is_sandboxed = metadata.get("is_sandboxed", False)

        if is_active and (has_production_access or has_secrets) and is_autonomous:
            risk_factors.append("production_data_access")
            risk_factors.append("autonomous_execution")
            if has_secrets:
                risk_factors.append("secrets_access")
            return RiskClassification(
                agent_id=agent.agent_id,
                risk_level=AgentRiskLevel.CRITICAL,
                risk_score=0.95,
                risk_factors=tuple(risk_factors),
                recommended_action=(
                    "IMMEDIATE ACTION REQUIRED: Agent is active, ungoverned, "
                    "and has access to production data or secrets. "
                    "Immediately restrict access, register in Witness, "
                    "and apply governance controls."
                ),
                auto_register_witness=True,
            )

        if is_active and has_non_prod_access:
            risk_factors.append("non_production_data_access")
            return RiskClassification(
                agent_id=agent.agent_id,
                risk_level=AgentRiskLevel.HIGH,
                risk_score=0.75,
                risk_factors=tuple(risk_factors),
                recommended_action=(
                    "REGISTER IN WITNESS: Active ungoverned agent with "
                    "non-production data access. Register in Witness and "
                    "apply governance controls within 7 days."
                ),
                auto_register_witness=True,
            )

        if is_active and is_sandboxed:
            risk_factors.append("sandboxed_execution")
            return RiskClassification(
                agent_id=agent.agent_id,
                risk_level=AgentRiskLevel.MEDIUM,
                risk_score=0.4,
                risk_factors=tuple(risk_factors),
                recommended_action=(
                    "REVIEW AND REGISTER: Active agent in sandboxed environment. "
                    "Review governance posture and register in Witness "
                    "as a governed agent."
                ),
                auto_register_witness=False,
            )

        if not is_active:
            risk_factors.append("inactive")
            return RiskClassification(
                agent_id=agent.agent_id,
                risk_level=AgentRiskLevel.LOW,
                risk_score=0.1,
                risk_factors=tuple(risk_factors),
                recommended_action=(
                    "No action required. Agent is inactive or decommissioned."
                ),
                auto_register_witness=False,
            )

        # Default: medium risk for active ungoverned agents
        risk_factors.append("active_ungoverned")
        return RiskClassification(
            agent_id=agent.agent_id,
            risk_level=AgentRiskLevel.MEDIUM,
            risk_score=0.5,
            risk_factors=tuple(risk_factors),
            recommended_action=(
                "REVIEW GOVERNANCE: Active agent without full governance "
                "controls. Assess and register in Witness."
            ),
            auto_register_witness=False,
        )

    def classify_scan(
        self,
        scan_result: ScanResult,
        *,
        registered_agent_ids: set[str] | None = None,
    ) -> ScanResult:
        """Classify all agents in a scan result.

        Parameters
        ----------
        scan_result : ScanResult
            Raw scan result with discovered agents (no classifications yet).
        registered_agent_ids : set[str] | None
            Set of agent IDs that are already registered in Witness.
            If None, assumes no agents are registered.

        Returns
        -------
        ScanResult
            New ScanResult with risk classifications and updated summary.
        """
        registered = registered_agent_ids or set()
        # Merge instance-level known_governed_ids with caller-supplied set
        all_registered = registered | self.known_governed_ids
        classifications: list[RiskClassification] = []

        for agent in scan_result.discovered_agents:
            rc = self.classify_agent(
                agent,
                is_registered_in_witness=agent.agent_id in all_registered,
            )
            classifications.append(rc)

        # Build summary
        total = len(scan_result.discovered_agents)
        critical = sum(1 for c in classifications if c.risk_level == AgentRiskLevel.CRITICAL)
        high = sum(1 for c in classifications if c.risk_level == AgentRiskLevel.HIGH)
        medium = sum(1 for c in classifications if c.risk_level == AgentRiskLevel.MEDIUM)
        low = sum(1 for c in classifications if c.risk_level == AgentRiskLevel.LOW)
        already_registered = sum(
            1 for a in scan_result.discovered_agents if a.agent_id in all_registered
        )
        new_ungoverned = total - already_registered

        summary = ScanSummary(
            total_agents_found=total,
            critical_count=critical,
            high_count=high,
            medium_count=medium,
            low_count=low,
            already_registered_count=already_registered,
            new_ungoverned_count=new_ungoverned,
        )

        return ScanResult(
            scan_id=scan_result.scan_id,
            environment_id=scan_result.environment_id,
            scanned_at=scan_result.scanned_at,
            providers_used=scan_result.providers_used,
            discovered_agents=scan_result.discovered_agents,
            risk_classifications=tuple(classifications),
            summary=summary,
            source_label=scan_result.source_label,
            provider_statuses=scan_result.provider_statuses,
        )
