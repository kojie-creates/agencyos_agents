"""Data models for the Reflect package.

All dataclasses are plain Python — no ORM, no serialisation framework.
Persistence is handled by the callers (JSONL log, DB writer, etc.).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


# -- reader models -----------------------------------------------------------


@dataclass
class WitnessStreamReader:
    """Filter and time-range specification for reading the Witness event log."""

    filter: dict
    time_range: tuple[datetime, datetime]


# -- trust models ------------------------------------------------------------


@dataclass
class TrustScore:
    """Aggregated trust score for a single agent over a time window.

    score is clamped to [0.0, 1.0].  asymmetry_evidence carries the per-
    signal evidence that contributed to the score so callers can inspect
    the composition.
    """

    agent_id: str
    score: float  # 0.0 to 1.0
    asymmetry_evidence: dict
    computed_at: datetime
    window: tuple[datetime, datetime]


# -- drift models ------------------------------------------------------------


@dataclass
class DriftSignal:
    """A detected drift signal for an agent along one dimension."""

    agent_id: str
    dimension: Literal[
        "action", "target", "temporal", "outcome", "semantic"
    ]
    severity: float  # 0.0 to 1.0
    baseline: dict
    observed: dict
    divergence: float
    evidence_refs: list[str]
    detected_at: datetime


@dataclass
class ReviewerDriftSignal:
    """A detected drift signal for a reviewer along one dimension."""

    reviewer_id: str
    severity: float  # 0.0 to 1.0
    evidence_refs: list[str]
    dimension: Literal[
        "overrides_increasing",
        "time_to_review",
        "consistency_score",
        "fatigue_indicator",
    ]
    detected_at: datetime


# -- lifecycle step 31 models ------------------------------------------------


@dataclass
class IncidentRetrospective:
    """A structured retrospective for a single incident."""

    incident_id: str
    root_cause: str
    contributing_factors: list[str]
    corrective_actions: list[dict]
    lessons_learned: list[str]
    created_by: str
    created_at: datetime


@dataclass
class PolicyFeedback:
    """Feedback loop data tying observed outcomes back to a policy."""

    policy_id: str
    observed_outcomes: list[dict]
    suggested_amendments: list[str]
    drift_signals_triggered: list[str]
    created_at: datetime


@dataclass
class ModelRefreshGovernanceEvent:
    """Record of a governance-attested model refresh."""

    model_id: str
    prior_hash: str
    new_hash: str
    governance_attestation: dict
    refresh_reason: str
    performed_by: str
    performed_at: datetime


@dataclass
class IntelligencePattern:
    """An emergent pattern detected from accumulated drift / trust data.

    pattern_kind classifies the type of pattern so downstream consumers
    can route to the appropriate response handler.
    """

    pattern_id: str
    scope: str
    pattern_kind: Literal[
        "escalation_pattern",
        "drift_cluster",
        "policy_ineffectiveness",
        "trust_correlation",
    ]
    evidence_refs: list[str]
    confidence: float
    description: str
    recommendation: str | None
    detected_at: datetime
