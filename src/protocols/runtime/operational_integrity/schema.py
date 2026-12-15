"""
Operational Integrity schema - WQ-329.

Frozen dataclasses describing integrity score, sub-scores, attestations
emitted by the IntegrityMonitor, and monitor configuration.

Constraints:
    - No infrastructure or network dependencies.
    - All dataclasses are frozen and expose deterministic to_dict().
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Optional


class IntegrityBand(str, enum.Enum):
    """
    Operational integrity classification band.

    HEALTHY   - score >= 0.90
    DEGRADED  - 0.70 <= score < 0.90
    CRITICAL  - score < 0.70
    """

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    CRITICAL = "critical"


@dataclass(frozen=True)
class IntegritySubScores:
    """
    Component sub-scores feeding the aggregated integrity score.

    Each value is in [0.0, 1.0]; higher is better.

    Fields:
        failure_rate_score:    1 - (failures / total_runs) observed in window.
        missing_log_rate_score: 1 - (missing_log_events / expected_events).
        config_validity_score: 1.0 when DeploymentContract validation passes,
                               otherwise fraction of passed checks.
    """

    failure_rate_score: float
    missing_log_rate_score: float
    config_validity_score: float

    def to_dict(self) -> dict:
        return {
            "failure_rate_score": self.failure_rate_score,
            "missing_log_rate_score": self.missing_log_rate_score,
            "config_validity_score": self.config_validity_score,
        }


@dataclass(frozen=True)
class IntegrityAttestation:
    """
    Immutable operational integrity attestation record.

    Fields:
        attestation_id:    Unique identifier for this attestation.
        environment_id:    Deployment environment identifier.
        org_id:            Primary org identifier (may be None in single-org).
        deployment_mode:   "single-org" or "multi-org".
        score:             Aggregated integrity score in [0.0, 1.0] (4dp).
        band:              IntegrityBand derived from score.
        sub_scores:        Component IntegritySubScores.
        sampled_at:        ISO-8601 timestamp (UTC).
        detail:            Optional human-readable note.
    """

    attestation_id: str
    environment_id: str
    org_id: Optional[str]
    deployment_mode: str
    score: float
    band: IntegrityBand
    sub_scores: IntegritySubScores
    sampled_at: str
    detail: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "attestation_id": self.attestation_id,
            "environment_id": self.environment_id,
            "org_id": self.org_id,
            "deployment_mode": self.deployment_mode,
            "score": self.score,
            "band": self.band.value,
            "sub_scores": self.sub_scores.to_dict(),
            "sampled_at": self.sampled_at,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class IntegrityMonitorConfig:
    """
    Configuration for IntegrityMonitor sampling behaviour.

    Fields:
        workflow_name:     Logical workflow name attached to emitted alerts.
        failure_weight:    Weight applied to failure_rate_score.
        missing_log_weight: Weight applied to missing_log_rate_score.
        config_weight:     Weight applied to config_validity_score.
        sample_window:     Number of recent events to inspect when sampling
                           failure rate / missing log rate. Must be > 0.

    The three weights should sum to 1.0; compute_integrity_score renormalises
    if they do not.
    """

    workflow_name: str = "operational_integrity"
    failure_weight: float = 0.4
    missing_log_weight: float = 0.3
    config_weight: float = 0.3
    sample_window: int = 100

    def to_dict(self) -> dict:
        return {
            "workflow_name": self.workflow_name,
            "failure_weight": self.failure_weight,
            "missing_log_weight": self.missing_log_weight,
            "config_weight": self.config_weight,
            "sample_window": self.sample_window,
        }
