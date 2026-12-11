"""DriftDetector — continuous control effectiveness drift detection.

WQ-UNI-3237 (MOCK-BR-004). REQ IDs: 005, 006, 007, 008, 009, 010

Compares consecutive risk snapshots and emits ``DriftAlert`` records when a
dimension changes beyond its significance threshold.

Thresholds:
  - Effectiveness decay:   >0.10  (control became less effective)
  - Coverage loss:         >0.15  (more requirements uncovered)
  - Violation severity up: >0.20  (more or worse violations)
  - Attestation freshness: >0.30  (attestations became stale)

When fewer than two snapshots exist, ``detect()`` returns an empty list
(no baseline to compare against).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from src.protocols.runtime.risk import RiskLevel, RiskScore

# Significant-change thresholds
THRESHOLD_EFFECTIVENESS_DECAY = 0.10
THRESHOLD_COVERAGE_LOSS = 0.15
THRESHOLD_VIOLATION_INCREASE = 0.20
THRESHOLD_ATTESTATION_DROP = 0.30

# Severity magnitude thresholds (shared with _magnitude_severity)
SEVERITY_MEDIUM = 0.15
SEVERITY_HIGH = 0.30
SEVERITY_CRITICAL = 0.50


class DriftType(str, Enum):
    """Category of drift detected between snapshots."""

    EFFECTIVENESS_DECAY = "effectiveness_decay"
    COVERAGE_LOSS = "coverage_loss"
    VIOLATION_TREND_UP = "violation_trend_up"
    ATTESTATION_STALE = "attestation_stale"
    DISAPPEARED = "disappeared"


@dataclass(frozen=True)
class DriftAlert:
    """Alert raised when a control's risk dimension crosses a threshold.

    Fields
    ------
    alert_id:
        Unique UUID string for this alert.
    control_id:
        Identifier of the drifted control.
    framework_id:
        Framework the control belongs to.
    drift_type:
        Category of drift.
    previous_value:
        Value in the previous snapshot.
    current_value:
        Value in the current snapshot.
    magnitude:
        Absolute change (current - previous).
    detected_at:
        ISO8601 UTC timestamp.
    severity:
        RiskLevel derived from magnitude + direction.
    """

    alert_id: str
    control_id: str
    framework_id: str
    drift_type: DriftType
    previous_value: float
    current_value: float
    magnitude: float
    detected_at: str
    severity: RiskLevel

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict."""
        return {
            "alert_id": self.alert_id,
            "control_id": self.control_id,
            "framework_id": self.framework_id,
            "drift_type": self.drift_type.value,
            "previous_value": self.previous_value,
            "current_value": self.current_value,
            "magnitude": self.magnitude,
            "detected_at": self.detected_at,
            "severity": self.severity.value,
        }


class DriftDetector:
    """Compares consecutive risk snapshots to detect significant changes.

    Parameters
    ----------
    snapshot_store:
        RiskSnapshotStore containing the snapshot history.
    """

    def __init__(self, snapshot_store: Any) -> None:
        self._snapshot_store = snapshot_store

    def detect(self) -> list[DriftAlert]:
        """Compare the two most recent snapshots and emit alerts.

        Returns
        -------
        list[DriftAlert]
            Alerts for every dimension that crossed its threshold.  Empty
            list if fewer than 2 snapshots exist.
        """
        latest_scores = self._snapshot_store.get_latest()
        previous_scores = self._snapshot_store.get_previous()

        if previous_scores is None:
            return []

        # Build lookup dicts keyed by (control_id, framework_id)
        latest_map = _scores_to_map(latest_scores or [])
        previous_map = _scores_to_map(previous_scores)

        alerts: list[DriftAlert] = []
        now = datetime.now(timezone.utc).isoformat()

        for key, current_score_dict in latest_map.items():
            previous_score_dict = previous_map.get(key)
            if previous_score_dict is None:
                continue

            control_id, framework_id = key

            # Effectiveness decay (current < previous by > threshold)
            prev_eff = previous_score_dict.get("effectiveness_score", 0.0)
            curr_eff = current_score_dict.get("effectiveness_score", 0.0)
            eff_decay = prev_eff - curr_eff
            if eff_decay > THRESHOLD_EFFECTIVENESS_DECAY:
                severity = _magnitude_severity(eff_decay)
                alerts.append(DriftAlert(
                    alert_id=str(uuid.uuid4()),
                    control_id=control_id,
                    framework_id=framework_id,
                    drift_type=DriftType.EFFECTIVENESS_DECAY,
                    previous_value=prev_eff,
                    current_value=curr_eff,
                    magnitude=eff_decay,
                    detected_at=now,
                    severity=severity,
                ))

            # Coverage loss (increase in coverage_gap_risk > threshold)
            prev_cov = previous_score_dict.get("coverage_gap_risk", 0.0)
            curr_cov = current_score_dict.get("coverage_gap_risk", 0.0)
            cov_increase = curr_cov - prev_cov
            if cov_increase > THRESHOLD_COVERAGE_LOSS:
                severity = _magnitude_severity(cov_increase)
                alerts.append(DriftAlert(
                    alert_id=str(uuid.uuid4()),
                    control_id=control_id,
                    framework_id=framework_id,
                    drift_type=DriftType.COVERAGE_LOSS,
                    previous_value=prev_cov,
                    current_value=curr_cov,
                    magnitude=cov_increase,
                    detected_at=now,
                    severity=severity,
                ))

            # Violation severity increase
            prev_viol = previous_score_dict.get("violation_severity", 0.0)
            curr_viol = current_score_dict.get("violation_severity", 0.0)
            viol_increase = curr_viol - prev_viol
            if viol_increase > THRESHOLD_VIOLATION_INCREASE:
                severity = _magnitude_severity(viol_increase)
                alerts.append(DriftAlert(
                    alert_id=str(uuid.uuid4()),
                    control_id=control_id,
                    framework_id=framework_id,
                    drift_type=DriftType.VIOLATION_TREND_UP,
                    previous_value=prev_viol,
                    current_value=curr_viol,
                    magnitude=viol_increase,
                    detected_at=now,
                    severity=severity,
                ))

            # Attestation freshness drop
            prev_att = previous_score_dict.get("attestation_freshness", 0.0)
            curr_att = current_score_dict.get("attestation_freshness", 0.0)
            att_drop = prev_att - curr_att
            if att_drop > THRESHOLD_ATTESTATION_DROP:
                severity = _magnitude_severity(att_drop)
                alerts.append(DriftAlert(
                    alert_id=str(uuid.uuid4()),
                    control_id=control_id,
                    framework_id=framework_id,
                    drift_type=DriftType.ATTESTATION_STALE,
                    previous_value=prev_att,
                    current_value=curr_att,
                    magnitude=att_drop,
                    detected_at=now,
                    severity=severity,
                ))

        # Disappeared controls: previously present but missing from latest
        for key, previous_score_dict in previous_map.items():
            if key not in latest_map:
                control_id, framework_id = key
                alerts.append(DriftAlert(
                    alert_id=str(uuid.uuid4()),
                    control_id=control_id,
                    framework_id=framework_id,
                    drift_type=DriftType.DISAPPEARED,
                    previous_value=previous_score_dict.get("composite_risk", 0.0),
                    current_value=0.0,
                    magnitude=1.0,
                    detected_at=now,
                    severity=RiskLevel.CRITICAL,
                ))

        return alerts


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _scores_to_map(
    scores: list[dict[str, Any]] | list[RiskScore],
) -> dict[tuple[str, str], dict[str, Any]]:
    """Convert a list of scores to a lookup map keyed by (control_id, framework_id).

    Accepts both ``RiskScore`` objects and plain dicts (from JSON deserialisation).
    """
    result: dict[tuple[str, str], dict[str, Any]] = {}
    for s in scores:
        if isinstance(s, dict):
            key = (s.get("control_id", ""), s.get("framework_id", ""))
            result[key] = s
        else:
            key = (s.control_id, s.framework_id)
            result[key] = {
                "effectiveness_score": s.effectiveness_score,
                "coverage_gap_risk": s.coverage_gap_risk,
                "violation_severity": s.violation_severity,
                "attestation_freshness": s.attestation_freshness,
                "composite_risk": s.composite_risk,
            }
    return result


def _magnitude_severity(magnitude: float) -> RiskLevel:
    """Derive a RiskLevel from the magnitude of change."""
    if magnitude < SEVERITY_MEDIUM:
        return RiskLevel.LOW
    if magnitude < SEVERITY_HIGH:
        return RiskLevel.MEDIUM
    if magnitude < SEVERITY_CRITICAL:
        return RiskLevel.HIGH
    return RiskLevel.CRITICAL
