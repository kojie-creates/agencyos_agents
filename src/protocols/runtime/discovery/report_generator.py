"""
Shadow AI Agent Discovery - PRISM-Format Report Generator (WQ-UNI-3091).

Generates PRISM-format actionable reports from scan results. Reports are
designed for customer action -- procurement and security teams can hand them
directly to compliance.

Follows PRISM architectural patterns (frozen dataclass + to_dict()) but lives
in the discovery module as a distinct product capability.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.discovery.schema import (
    AgentRiskLevel,
    DiscoveredAgentRecord,
    RiskClassification,
    ScanResult,
    ScanSummary,
    ShadowAgentDiscoveryReport,
)


# ---------------------------------------------------------------------------
# Executive summary generation
# ---------------------------------------------------------------------------

def _build_executive_summary(
    summary: ScanSummary,
    classifications: list[RiskClassification],
) -> str:
    """Build a plain-text executive summary for procurement/compliance teams.

    Parameters
    ----------
    summary : ScanSummary
        Aggregated scan counts.
    classifications : list[RiskClassification]
        Per-agent risk classifications.

    Returns
    -------
    str
        Plain-text executive summary.
    """
    lines: list[str] = []

    lines.append("SHADOW AI AGENT DISCOVERY REPORT - EXECUTIVE SUMMARY")
    lines.append("")

    lines.append(
        f"This report summarizes the results of a Shadow AI Agent Discovery "
        f"scan. A total of {summary.total_agents_found} AI agent(s) were "
        f"identified in the scanned environment."
    )
    lines.append("")

    if summary.critical_count > 0:
        lines.append(
            f"CRITICAL FINDING: {summary.critical_count} agent(s) were classified "
            f"as CRITICAL risk. These agents are active, ungoverned, and have "
            f"access to production data or secrets. Immediate action is required "
            f"to restrict access and register these agents in the governance system."
        )
        lines.append("")

    if summary.high_count > 0:
        lines.append(
            f"HIGH RISK: {summary.high_count} agent(s) were classified as HIGH risk. "
            f"These agents are active and ungoverned with moderate access levels. "
            f"Registration in the governance system is recommended within 7 days."
        )
        lines.append("")

    if summary.medium_count > 0:
        lines.append(
            f"MEDIUM RISK: {summary.medium_count} agent(s) were classified as "
            f"MEDIUM risk. These agents are partially governed or operate in "
            f"low-privilege environments. Review and register as governed agents."
        )
        lines.append("")

    if summary.low_count > 0:
        lines.append(
            f"LOW RISK: {summary.low_count} agent(s) were classified as LOW risk. "
            f"These agents are inactive, sandboxed, or already registered in "
            f"the governance system. No immediate action required."
        )
        lines.append("")

    if summary.new_ungoverned_count > 0:
        lines.append(
            f"GOVERNANCE GAP: {summary.new_ungoverned_count} agent(s) are not "
            f"registered in the governance system ({summary.already_registered_count} "
            f"are already registered). Addressing this gap is the primary "
            f"recommendation of this report."
        )
        lines.append("")

    # Extract key risk themes
    critical_high = [c for c in classifications
                     if c.risk_level in (AgentRiskLevel.CRITICAL, AgentRiskLevel.HIGH)]
    if critical_high:
        themes: list[str] = []
        for c in critical_high:
            for factor in c.risk_factors:
                if factor not in ("ungoverned", "active", "active_ungoverned"):
                    if factor not in themes:
                        themes.append(factor)
        if themes:
            lines.append("KEY RISK THEMES:")
            for theme in themes:
                readable = theme.replace("_", " ").title()
                count = sum(1 for c in critical_high if theme in c.risk_factors)
                lines.append(f"  - {readable}: {count} agent(s)")
            lines.append("")

    lines.append("RECOMMENDED NEXT ACTIONS:")
    if summary.critical_count > 0:
        lines.append(
            "  1. IMMEDIATE: Restrict access for all CRITICAL-risk agents "
            "and initiate incident review."
        )
        lines.append(
            "  2. URGENT: Register all CRITICAL-risk agents in the Witness "
            "governance system."
        )
        offset = 3
    else:
        offset = 1
    if summary.high_count > 0:
        lines.append(
            f"  {offset}. Register all HIGH-risk agents in the Witness "
            f"governance system within 7 days."
        )
        offset += 1
    lines.append(
        f"  {offset}. Review MEDIUM-risk agents and determine appropriate "
        f"governance posture."
    )
    offset += 1
    lines.append(
        f"  {offset}. Schedule recurring Shadow AI Agent Discovery scans to "
        f"prevent new ungoverned agents from appearing."
    )
    offset += 1
    lines.append(
        f"  {offset}. Engage procurement and security teams to review this "
        f"report and define agent governance policy."
    )
    lines.append("")

    lines.append(
        "This report was automatically generated by the Shadow AI Agent "
        "Discovery system. For questions, contact your governance team."
    )

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Report generator
# ---------------------------------------------------------------------------

class ReportGenerator:
    """Generates PRISM-format ShadowAgentDiscoveryReport from scan results.

    Produces actionable reports designed for customer delivery to
    procurement and security teams.
    """

    def generate_report(
        self,
        scan_result: ScanResult,
        environment_name: str = "Unknown Environment",
    ) -> ShadowAgentDiscoveryReport:
        """Generate a PRISM-format actionable report from a scan result.

        Parameters
        ----------
        scan_result : ScanResult
            Classified scan result with risk assessments.
        environment_name : str
            Human-readable customer environment name.

        Returns
        -------
        ShadowAgentDiscoveryReport
            PRISM-format actionable report for customer delivery.
        """
        report_id = str(uuid.uuid4())
        generated_at = datetime.now(timezone.utc).isoformat()

        # Build per-agent report entries
        risk_map: dict[str, RiskClassification] = {}
        for rc in scan_result.risk_classifications:
            risk_map[rc.agent_id] = rc

        agent_records: list[DiscoveredAgentRecord] = []
        for agent in scan_result.discovered_agents:
            rc = risk_map.get(agent.agent_id)
            if rc is None:
                continue

            record = DiscoveredAgentRecord(
                agent_name=agent.agent_name,
                agent_type=agent.agent_type,
                risk_level=rc.risk_level,
                risk_score=rc.risk_score,
                risk_factors=rc.risk_factors,
                suggested_remediation=rc.recommended_action,
                auto_register_witness=rc.auto_register_witness,
            )
            agent_records.append(record)

        # Build executive summary
        executive_summary = _build_executive_summary(
            scan_result.summary,
            list(scan_result.risk_classifications),
        )

        return ShadowAgentDiscoveryReport(
            report_id=report_id,
            scan_id=scan_result.scan_id,
            generated_at=generated_at,
            environment_id=scan_result.environment_id,
            environment_name=environment_name,
            summary=scan_result.summary,
            discovered_agents=tuple(agent_records),
            executive_summary=executive_summary,
        )


# ---------------------------------------------------------------------------
# Harness report rows (WQ-HARNESS-07, roadmap D2.1)
# ---------------------------------------------------------------------------

def build_harness_report_rows(
    scan_result: ScanResult,
    action_profiles: tuple,
    triage,
    verification_results: tuple,
) -> tuple[DiscoveredAgentRecord, ...]:
    """Build per-agent report rows from a harness run.

    Joins, per discovered agent: risk classification (by agent_id; an
    unclassified agent is labelled with risk_factor "unclassified" at
    LOW/0.0 rather than given a fabricated level), action surface
    (ActionProfile assessments), and verified findings.

    Finding<->agent attachment is a deterministic string match: a finding
    attaches to an agent when any of its evidence refs name the agent_id
    in their source or locator.

    Drop/flag policy carried into prose: CONFIRMED findings are referenced
    as fact; COULD_NOT_CHECK findings only with an explicit "unconfirmed"
    label; REFUTED findings are never referenced.
    """
    risk_by_agent = {
        rc.agent_id: rc for rc in scan_result.risk_classifications
    }
    profile_by_agent = {p.agent_id: p for p in action_profiles}

    def _attached(finding, agent_id: str) -> bool:
        return any(
            agent_id in ref.source or agent_id in ref.locator
            for ref in finding.evidence_refs
        )

    rows: list[DiscoveredAgentRecord] = []
    for agent in scan_result.discovered_agents:
        rc = risk_by_agent.get(agent.agent_id)
        profile = profile_by_agent.get(agent.agent_id)

        remediation_parts: list[str] = []
        if rc is not None:
            remediation_parts.append(rc.recommended_action)
        else:
            remediation_parts.append(
                "no risk classification produced for this agent (unclassified)"
            )
        for finding in triage.confirmed:
            if _attached(finding, agent.agent_id):
                remediation_parts.append(
                    f"confirmed finding {finding.finding_id}: {finding.claim}"
                )
        for finding in triage.unconfirmed:
            if _attached(finding, agent.agent_id):
                remediation_parts.append(
                    f"UNCONFIRMED (could not be independently verified) "
                    f"finding {finding.finding_id}: {finding.claim}"
                )
        # REFUTED findings are intentionally never referenced.

        rows.append(DiscoveredAgentRecord(
            agent_name=agent.agent_name,
            agent_type=agent.agent_type,
            risk_level=rc.risk_level if rc else AgentRiskLevel.LOW,
            risk_score=rc.risk_score if rc else 0.0,
            risk_factors=rc.risk_factors if rc else ("unclassified",),
            suggested_remediation="; ".join(remediation_parts),
            auto_register_witness=rc.auto_register_witness if rc else False,
            agent_id=agent.agent_id,
            action_surface=tuple(
                a.to_dict() for a in profile.actions
            ) if profile else (),
        ))
    return tuple(rows)
