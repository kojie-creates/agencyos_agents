"""
WQ-UNI-056 — Capability Risk vs Governance Readiness: Schema

Defines the schema for capability risk and governance readiness assessment.

Design constraints:
    - Closed taxonomy: Risk and maturity levels cannot be extended without WQ item
    - Explicit assessment: No implicit or inferred readiness determinations
    - Deterministic: Same inputs produce same readiness verdict
    - Failure on missing: Missing data results in NOT_READY with explicit gap analysis
    - Temporal validity: All assessments include temporal context
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class CapabilityRiskLevel(str, Enum):
    """
    Closed taxonomy of capability risk levels.

    Based on AI capability autonomy and potential impact.
    Cannot be extended without a new WQ item.

    Risk level determines minimum governance maturity required for deployment.
    """
    # Autonomous decisions with irreversible impact
    CRITICAL = "critical"

    # Recommendations affecting safety, legal, or financial outcomes
    HIGH = "high"

    # Operational efficiency with human oversight present
    MEDIUM = "medium"

    # Administrative tasks with no safety/clinical impact
    LOW = "low"


CAPABILITY_RISK_LEVELS = frozenset({
    CapabilityRiskLevel.CRITICAL,
    CapabilityRiskLevel.HIGH,
    CapabilityRiskLevel.MEDIUM,
    CapabilityRiskLevel.LOW,
})


class GovernanceMaturityLevel(str, Enum):
    """
    Closed taxonomy of governance maturity levels.

    Represents the sophistication of governance controls in place.
    Cannot be extended without a new WQ item.

    Each level provides coverage for specific capability risk levels.
    """
    # No governance controls in place
    LEVEL_0 = "level_0"

    # Basic documentation, manual processes
    LEVEL_1 = "level_1"

    # Automated controls, audit logging
    LEVEL_2 = "level_2"

    # Continuous monitoring, real-time enforcement
    LEVEL_3 = "level_3"

    # Predictive governance, adaptive controls
    LEVEL_4 = "level_4"


GOVERNANCE_MATURITY_LEVELS = frozenset({
    GovernanceMaturityLevel.LEVEL_0,
    GovernanceMaturityLevel.LEVEL_1,
    GovernanceMaturityLevel.LEVEL_2,
    GovernanceMaturityLevel.LEVEL_3,
    GovernanceMaturityLevel.LEVEL_4,
})


class ReadinessVerdict(str, Enum):
    """
    Deployment readiness verdict.

    Determined by comparing capability risk against governance maturity.
    """
    # Capability risk ≤ governance maturity — safe to deploy
    READY = "ready"

    # Ready with specific mitigations required before deployment
    CONDITIONAL = "conditional"

    # Governance gap blocks deployment — not safe to deploy
    NOT_READY = "not_ready"


READINESS_VERDICTS = frozenset({
    ReadinessVerdict.READY,
    ReadinessVerdict.CONDITIONAL,
    ReadinessVerdict.NOT_READY,
})


@dataclass(frozen=True)
class CapabilityReadinessAssessment:
    """
    Immutable record of a capability readiness assessment.

    Created by CapabilityReadinessEvaluator.evaluate() when a capability is assessed.
    Stored in CapabilityReadinessStore for audit and deployment gating.

    Fields:
        assessment_id: Unique identifier for this assessment
        capability_id: Identifier of the capability being assessed
        capability_risk_level: The determined capability risk level
        governance_maturity_level: The determined governance maturity level
        verdict: The readiness verdict (READY/CONDITIONAL/NOT_READY)
        gap_analysis: List of specific governance gaps identified
        required_mitigations: List of mitigations required before deployment
        assessed_at: ISO8601 timestamp of assessment
        assessed_by: Actor or system that performed assessment
        temporal_validity: Optional temporal validity context (start/end)
        deterministic_hash: SHA256 hash for replay validation
    """
    assessment_id: str
    capability_id: str
    capability_risk_level: CapabilityRiskLevel
    governance_maturity_level: GovernanceMaturityLevel
    verdict: ReadinessVerdict
    gap_analysis: List[str]
    required_mitigations: List[str]
    assessed_at: str
    assessed_by: str
    temporal_validity: Optional[str] = None
    deterministic_hash: str = ""

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "assessment_id": self.assessment_id,
            "capability_id": self.capability_id,
            "capability_risk_level": self.capability_risk_level.value,
            "governance_maturity_level": self.governance_maturity_level.value,
            "verdict": self.verdict.value,
            "gap_analysis": self.gap_analysis,
            "required_mitigations": self.required_mitigations,
            "assessed_at": self.assessed_at,
            "assessed_by": self.assessed_by,
            "temporal_validity": self.temporal_validity,
            "deterministic_hash": self.deterministic_hash,
        }


@dataclass(frozen=True)
class ReadinessSummary:
    """
    Summary of capability readiness assessments.

    Provides aggregate view for governance dashboards and deployment decisions.

    Fields:
        summary_id: Unique identifier for this summary
        entity_id: Entity being summarized (e.g., organization, system)
        total_assessments: Total number of assessments
        by_verdict: Count by readiness verdict
        by_risk_level: Count by capability risk level
        blocking_capabilities: List of capability IDs with NOT_READY verdict
        generated_at: ISO8601 timestamp of summary generation
        deterministic_hash: Hash for replay validation
    """
    summary_id: str
    entity_id: str
    total_assessments: int
    by_verdict: Dict[str, int]
    by_risk_level: Dict[str, int]
    blocking_capabilities: List[str]
    generated_at: str
    deterministic_hash: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "summary_id": self.summary_id,
            "entity_id": self.entity_id,
            "total_assessments": self.total_assessments,
            "by_verdict": self.by_verdict,
            "by_risk_level": self.by_risk_level,
            "blocking_capabilities": self.blocking_capabilities,
            "generated_at": self.generated_at,
            "deterministic_hash": self.deterministic_hash,
        }
