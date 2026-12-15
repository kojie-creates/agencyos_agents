"""
Shadow AI Agent Discovery Schema (WQ-UNI-3091).

Frozen dataclasses for agent discovery, risk classification, and
PRISM-format actionable reporting. Follows PRISM architectural patterns
(frozen, ISO8601, enum-safe) but lives in a distinct module per architect
design -- discovery is a separate technical category from enforcement.

Admissibility rules (mirroring PRISM):
  1. All dataclasses are frozen -- no mutation after construction.
  2. All enum values are explicit strings -- no inference or defaults.
  3. All timestamps are ISO8601 UTC.
  4. All outputs are deterministic and reproducible.
  5. Score fields are validated to 0.0-1.0 range.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Agent Risk Level
# ---------------------------------------------------------------------------

class AgentRiskLevel(str, enum.Enum):
    """Risk level classification for discovered shadow AI agents.

    Values:
        CRITICAL -- Active, ungoverned, high-privilege access.
        HIGH     -- Active, ungoverned, moderate privilege.
        MEDIUM   -- Active, partially governed, low privilege.
        LOW      -- Inactive or sandboxed, minimal risk.
    """
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


# ---------------------------------------------------------------------------
# Registration Status (Witness integration)
# ---------------------------------------------------------------------------

class RegistrationStatus(str, enum.Enum):
    """Status of a Witness registration recommendation.

    Values:
        PENDING    -- Awaiting stakeholder review.
        SUBMITTED  -- Submitted to Witness pipeline.
        REGISTERED -- Successfully registered in Witness.
        DECLINED   -- Registration declined by stakeholder.
    """
    PENDING = "pending"
    SUBMITTED = "submitted"
    REGISTERED = "registered"
    DECLINED = "declined"


# ---------------------------------------------------------------------------
# Discovery Source Label -- truth state for every agent and scan
# ---------------------------------------------------------------------------

class DiscoverySourceLabel(str, enum.Enum):
    """Truth label for a discovered agent or scan result.

    Every discovered agent carries exactly one label telling the operator
    whether this is demo data, a live observation (local/LAN/cloud), a
    configured integration finding, a historical log finding, or a provider
    state (not connected / not authorized / not scanned).
    """
    DEMO = "demo"
    LIVE_LOCAL = "live_local"
    LIVE_LAN = "live_lan"
    LIVE_CLOUD = "live_cloud"
    CONFIGURED = "configured"
    NOT_CONNECTED = "not_connected"
    NOT_AUTHORIZED = "not_authorized"
    NOT_SCANNED = "not_scanned"
    HISTORICAL = "historical"


# ---------------------------------------------------------------------------
# DiscoveredAgent -- raw discovery output
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DiscoveredAgent:
    """An AI agent discovered by a scanner provider during a scan run.

    Fields:
        agent_id        -- Unique identifier from the discovery provider.
        agent_name      -- Human-readable name of the agent.
        agent_type      -- Type/category of agent (e.g. "llm", "rag", "workflow").
        discovered_at   -- ISO8601 UTC timestamp of discovery.
        source_provider -- Which provider found it (e.g. "cloud_api", "network").
        endpoint        -- Network endpoint if discoverable (optional).
        metadata        -- Provider-specific metadata (optional).
    """
    agent_id: str
    agent_name: str
    agent_type: str
    discovered_at: str
    source_provider: str
    endpoint: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    source_label: str = "live_local"

    def to_dict(self) -> dict:
        result = {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "agent_type": self.agent_type,
            "discovered_at": self.discovered_at,
            "source_provider": self.source_provider,
            "source_label": self.source_label,
        }
        if self.endpoint is not None:
            result["endpoint"] = self.endpoint
        if self.metadata:
            result["metadata"] = self.metadata
        return result


# ---------------------------------------------------------------------------
# RiskClassification -- per-agent risk assessment
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RiskClassification:
    """Risk assessment result for a single discovered agent.

    Fields:
        agent_id              -- Reference to the DiscoveredAgent.
        risk_level            -- Classified risk level.
        risk_score            -- Numeric risk score (0.0 = safe, 1.0 = critical).
        risk_factors          -- Reasons for this risk level (e.g. "ungoverned",
                                 "has_secrets_access").
        recommended_action    -- Human-readable remediation suggestion.
        auto_register_witness -- True if agent warrants automatic Witness registration.
    """
    agent_id: str
    risk_level: AgentRiskLevel
    risk_score: float
    risk_factors: tuple[str, ...]
    recommended_action: str
    auto_register_witness: bool = False

    def __post_init__(self) -> None:
        if not (0.0 <= self.risk_score <= 1.0):
            raise ValueError(
                f"risk_score must be 0.0-1.0, got {self.risk_score}"
            )

    def to_dict(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "risk_level": self.risk_level.value,
            "risk_score": self.risk_score,
            "risk_factors": list(self.risk_factors),
            "recommended_action": self.recommended_action,
            "auto_register_witness": self.auto_register_witness,
        }


# ---------------------------------------------------------------------------
# ScanSummary -- aggregated counts
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ScanSummary:
    """Aggregated counts from a scan run.

    Fields:
        total_agents_found       -- Total agents discovered across all providers.
        critical_count           -- Agents classified as critical risk.
        high_count               -- Agents classified as high risk.
        medium_count             -- Agents classified as medium risk.
        low_count                -- Agents classified as low risk.
        already_registered_count -- Agents already registered in Witness.
        new_ungoverned_count     -- Agents not found in Witness (ungoverned).
    """
    total_agents_found: int
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    already_registered_count: int = 0
    new_ungoverned_count: int = 0

    def to_dict(self) -> dict:
        return {
            "total_agents_found": self.total_agents_found,
            "critical_count": self.critical_count,
            "high_count": self.high_count,
            "medium_count": self.medium_count,
            "low_count": self.low_count,
            "already_registered_count": self.already_registered_count,
            "new_ungoverned_count": self.new_ungoverned_count,
        }


# ---------------------------------------------------------------------------
# ScanResult -- complete scan output
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ScanResult:
    """Complete output of a single scan run.

    Fields:
        scan_id              -- Unique identifier for this scan run.
        environment_id       -- Target environment identifier.
        scanned_at           -- ISO8601 UTC timestamp of scan completion.
        providers_used       -- Which scanner providers ran.
        discovered_agents    -- Raw discovered agent records.
        risk_classifications -- Per-agent risk assessments.
        summary              -- Aggregated summary counts.
    """
    scan_id: str
    environment_id: str
    scanned_at: str
    providers_used: tuple[str, ...]
    discovered_agents: tuple[DiscoveredAgent, ...]
    risk_classifications: tuple[RiskClassification, ...]
    summary: ScanSummary
    source_label: Optional[str] = None
    provider_statuses: dict[str, str] = field(default_factory=dict)
    # WQ-HARNESS-02: per-agent action surface (ActionProfile tuple, additive,
    # default empty — pre-existing consumers unaffected).
    action_profiles: tuple = ()

    def to_dict(self) -> dict:
        result = {
            "scan_id": self.scan_id,
            "environment_id": self.environment_id,
            "scanned_at": self.scanned_at,
            "providers_used": list(self.providers_used),
            "discovered_agents": [a.to_dict() for a in self.discovered_agents],
            "risk_classifications": [r.to_dict() for r in self.risk_classifications],
            "summary": self.summary.to_dict(),
        }
        if self.source_label is not None:
            result["source_label"] = self.source_label
        if self.provider_statuses:
            result["provider_statuses"] = dict(self.provider_statuses)
        if self.action_profiles:
            result["action_profiles"] = [p.to_dict() for p in self.action_profiles]
        return result


# ---------------------------------------------------------------------------
# DiscoveredAgentRecord -- per-agent entry in the actionable report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DiscoveredAgentRecord:
    """A single discovered agent entry in the actionable report.

    Fields:
        agent_name                -- Human-readable name.
        agent_type                -- Type/category (e.g. "llm", "rag").
        risk_level                -- Classified risk level.
        risk_score                -- Numeric risk score (0.0-1.0).
        risk_factors              -- Reasons for this risk level.
        suggested_remediation     -- Human-readable remediation steps.
        auto_register_witness     -- True if Witness registration was triggered.
        witness_registration_id   -- Witness event ID after auto-registration.
    """
    agent_name: str
    agent_type: str
    risk_level: AgentRiskLevel
    risk_score: float
    risk_factors: tuple[str, ...]
    suggested_remediation: str
    auto_register_witness: bool = False
    witness_registration_id: Optional[str] = None
    # WQ-HARNESS-07: additive harness-row fields (default-empty — v1 rows
    # and consumers unaffected).
    agent_id: Optional[str] = None
    action_surface: tuple = ()

    def to_dict(self) -> dict:
        result = {
            "agent_name": self.agent_name,
            "agent_type": self.agent_type,
            "risk_level": self.risk_level.value,
            "risk_score": self.risk_score,
            "risk_factors": list(self.risk_factors),
            "suggested_remediation": self.suggested_remediation,
            "auto_register_witness": self.auto_register_witness,
        }
        if self.witness_registration_id is not None:
            result["witness_registration_id"] = self.witness_registration_id
        if self.agent_id is not None:
            result["agent_id"] = self.agent_id
        if self.action_surface:
            result["action_surface"] = list(self.action_surface)
        return result


# ---------------------------------------------------------------------------
# WitnessRegistrationRecommendation -- for Witness pipeline integration
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WitnessRegistrationRecommendation:
    """Recommendation to register a discovered agent in Witness.

    Fields:
        agent_id             -- Reference to the DiscoveredAgent.
        agent_name           -- Human-readable name.
        risk_level           -- Classified risk level.
        recommended_controls -- Suggested governance controls for the agent.
        generated_at         -- ISO8601 UTC timestamp.
        status               -- Current registration status.
    """
    agent_id: str
    agent_name: str
    risk_level: AgentRiskLevel
    recommended_controls: tuple[str, ...]
    generated_at: str
    status: RegistrationStatus = RegistrationStatus.PENDING

    def to_dict(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "risk_level": self.risk_level.value,
            "recommended_controls": list(self.recommended_controls),
            "generated_at": self.generated_at,
            "status": self.status.value,
        }


# ---------------------------------------------------------------------------
# ShadowAgentDiscoveryReport -- PRISM-format actionable report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ShadowAgentDiscoveryReport:
    """PRISM-format actionable report for Shadow AI Agent Discovery.

    Follows PRISM architectural patterns (frozen, ISO8601, enum-safe) but
    is a distinct report type for agent discovery output. Designed for customer
    action -- procurement/security teams can hand directly to compliance.

    Fields:
        report_id           -- Stable identifier for this report.
        scan_id             -- Reference to the ScanResult.
        generated_at        -- ISO8601 UTC timestamp of report generation.
        environment_id      -- Target environment identifier.
        environment_name    -- Human-readable customer environment name.
        summary             -- Aggregated scan summary counts.
        discovered_agents   -- Per-agent detail entries for the report.
        executive_summary   -- Plain-text summary for procurement/compliance.
        schema_version      -- Contract version string.
    """
    report_id: str
    scan_id: str
    generated_at: str
    environment_id: str
    environment_name: str
    summary: ScanSummary
    discovered_agents: tuple[DiscoveredAgentRecord, ...]
    executive_summary: str
    schema_version: str = "shadow_discovery_report.v1"
    # WQ-HARNESS-05: v2 additive fields (default-empty — v1 reports and
    # consumers unaffected; harness builder sets schema_version v2).
    action_profiles: tuple = ()
    verification_summary: Optional[dict] = None
    harness_run_log: Optional[dict] = None

    def to_dict(self) -> dict:
        result = {
            "report_id": self.report_id,
            "scan_id": self.scan_id,
            "generated_at": self.generated_at,
            "environment_id": self.environment_id,
            "environment_name": self.environment_name,
            "summary": self.summary.to_dict(),
            "discovered_agents": [a.to_dict() for a in self.discovered_agents],
            "executive_summary": self.executive_summary,
            "schema_version": self.schema_version,
        }
        if self.action_profiles:
            result["action_profiles"] = [p.to_dict() for p in self.action_profiles]
        if self.verification_summary is not None:
            result["verification_summary"] = self.verification_summary
        if self.harness_run_log is not None:
            result["harness_run_log"] = self.harness_run_log
        return result
