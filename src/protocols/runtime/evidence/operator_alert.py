"""
Permanent failure operator alerting — WQ-UNI-3331.

Detects permanent failure after retry exhaustion, emits structured
operator alerts with coverage impact, and preserves failure as
evidence/audit signal.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class AlertSeverity(str, Enum):
    """Severity of a permanent failure alert."""

    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"

    def __ge__(self, other: AlertSeverity) -> bool:
        order = [
            AlertSeverity.low,
            AlertSeverity.medium,
            AlertSeverity.high,
            AlertSeverity.critical,
        ]
        return order.index(self) >= order.index(other)


class AlertStatus(str, Enum):
    """Lifecycle status of an operator alert."""

    open = "open"
    acknowledged = "acknowledged"
    investigating = "investigating"
    resolved = "resolved"
    closed = "closed"


class CoverageImpact(str, Enum):
    """Effect of permanent failure on coverage."""

    none_ = "none"
    degraded = "degraded"
    blocked = "blocked"


# ---------------------------------------------------------------------------
# Alert record
# ---------------------------------------------------------------------------


@dataclass
class PermanentFailureAlert:
    """Structured alert record for a permanent sync failure.

    Carries failure reason, affected layer/batch/evidence, retry count,
    last failure timestamp, coverage impact, and recommended next action.
    Preserves failure as evidence/audit signal.
    """

    alert_id: str
    evidence_id: str
    layer_id: str
    failure_reason: str
    retry_count: int
    last_failure_timestamp: str
    coverage_impact: CoverageImpact
    severity: AlertSeverity
    status: AlertStatus = AlertStatus.open

    # Optional references
    batch_id: str | None = None
    receipt_id: str | None = None
    sequence_number: int | None = None
    tenant_id: str | None = None
    org_id: str | None = None
    regulatory_attention: bool = False

    # Recommended action
    recommended_action: str = (
        "Investigate sync failure. Verify target layer availability. "
        "Check schema and signature. Manually resolve and re-sync "
        "with new evidence_id."
    )

    # Alert lifecycle
    acknowledged_at: str | None = None
    resolved_at: str | None = None
    resolution_notes: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-safe dict representation."""
        return {
            "alert_id": self.alert_id,
            "evidence_id": self.evidence_id,
            "layer_id": self.layer_id,
            "failure_reason": self.failure_reason,
            "retry_count": self.retry_count,
            "last_failure_timestamp": self.last_failure_timestamp,
            "coverage_impact": self.coverage_impact.value,
            "severity": self.severity.value,
            "status": self.status.value,
            "batch_id": self.batch_id,
            "receipt_id": self.receipt_id,
            "sequence_number": self.sequence_number,
            "tenant_id": self.tenant_id,
            "org_id": self.org_id,
            "regulatory_attention": self.regulatory_attention,
            "recommended_action": self.recommended_action,
            "acknowledged_at": self.acknowledged_at,
            "resolved_at": self.resolved_at,
            "resolution_notes": self.resolution_notes,
        }

    def to_json(self) -> str:
        """Return JSON string. Guarantees JSON serializable."""
        return json.dumps(self.to_dict(), sort_keys=True)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 nanosecond format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _new_alert_id() -> str:
    """Generate a unique alert identifier."""
    return f"alert-{uuid.uuid4().hex[:12]}"


def _determine_severity(
    retry_count: int,
    regulatory_attention: bool,
) -> AlertSeverity:
    """Map failure context to alert severity.

    Regulatory-attention failures always at least high.
    5+ retries with regulatory attention -> critical.
    """
    if regulatory_attention and retry_count >= 5:
        return AlertSeverity.critical
    if regulatory_attention:
        return AlertSeverity.high
    if retry_count >= 5:
        return AlertSeverity.high
    return AlertSeverity.medium


def _determine_coverage_impact(
    regulatory_attention: bool,
    severity: AlertSeverity,
) -> CoverageImpact:
    """Map failure context to coverage impact."""
    if severity == AlertSeverity.critical:
        return CoverageImpact.blocked
    if regulatory_attention:
        return CoverageImpact.blocked
    return CoverageImpact.degraded


# ---------------------------------------------------------------------------
# Permanent failure monitor
# ---------------------------------------------------------------------------


class PermanentFailureMonitor:
    """Monitor for permanent sync failures. Emits operator alerts.

    Detects retry exhaustion (from LocalSyncRelay or other relays),
    creates structured PermanentFailureAlert records, tracks coverage
    impact, and preserves failures as audit signal.

    Alerts are distinct from GapDetector investigations. Permanent
    failure alerts track operational visibility for operators; gap
    investigations track evidence completeness for compliance.
    """

    def __init__(self) -> None:
        self._alerts: dict[str, PermanentFailureAlert] = {}

    # ------------------------------------------------------------------
    # Alert creation
    # ------------------------------------------------------------------

    def report_failure(
        self,
        evidence_id: str,
        layer_id: str,
        reason: str,
        retry_count: int,
        *,
        batch_id: str | None = None,
        receipt_id: str | None = None,
        sequence_number: int | None = None,
        tenant_id: str | None = None,
        org_id: str | None = None,
        regulatory_attention: bool = False,
    ) -> PermanentFailureAlert:
        """Report a permanent failure. Create and store operator alert.

        Returns the created PermanentFailureAlert.
        Duplicate evidence_id returns existing alert (idempotent).
        """
        existing = self.get_alert_by_evidence_id(evidence_id)
        if existing is not None:
            return existing

        severity = _determine_severity(retry_count, regulatory_attention)
        cov_impact = _determine_coverage_impact(
            regulatory_attention, severity,
        )

        alert = PermanentFailureAlert(
            alert_id=_new_alert_id(),
            evidence_id=evidence_id,
            layer_id=layer_id,
            failure_reason=reason,
            retry_count=retry_count,
            last_failure_timestamp=_now_iso(),
            coverage_impact=cov_impact,
            severity=severity,
            batch_id=batch_id,
            receipt_id=receipt_id,
            sequence_number=sequence_number,
            tenant_id=tenant_id,
            org_id=org_id,
            regulatory_attention=regulatory_attention,
        )
        self._alerts[alert.alert_id] = alert
        return alert

    def report_retry_exhaustion(
        self,
        evidence_id: str,
        layer_id: str,
        retry_count: int,
        reason: str = "Retry exhaustion after max retries",
        **kwargs: Any,
    ) -> PermanentFailureAlert:
        """Report permanent failure from retry exhaustion.

        Convenience wrapper around report_failure for the common case
        where LocalSyncRelay signals permanent failure.
        """
        return self.report_failure(
            evidence_id=evidence_id,
            layer_id=layer_id,
            reason=reason,
            retry_count=retry_count,
            **kwargs,
        )

    # ------------------------------------------------------------------
    # Alert lifecycle
    # ------------------------------------------------------------------

    def acknowledge_alert(
        self, alert_id: str,
    ) -> PermanentFailureAlert | None:
        """Mark alert acknowledged. Returns None if alert_id unknown."""
        alert = self._alerts.get(alert_id)
        if alert is None:
            return None
        object.__setattr__(alert, "status", AlertStatus.acknowledged)
        object.__setattr__(alert, "acknowledged_at", _now_iso())
        return alert

    def resolve_alert(
        self, alert_id: str, notes: str = "",
    ) -> PermanentFailureAlert | None:
        """Mark alert resolved. Returns None if alert_id unknown."""
        alert = self._alerts.get(alert_id)
        if alert is None:
            return None
        object.__setattr__(alert, "status", AlertStatus.resolved)
        object.__setattr__(alert, "resolved_at", _now_iso())
        object.__setattr__(alert, "resolution_notes", notes)
        return alert

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def get_alert(self, alert_id: str) -> PermanentFailureAlert | None:
        """Return alert by alert_id."""
        return self._alerts.get(alert_id)

    def get_alert_by_evidence_id(
        self, evidence_id: str,
    ) -> PermanentFailureAlert | None:
        """Return first alert matching evidence_id."""
        for alert in self._alerts.values():
            if alert.evidence_id == evidence_id:
                return alert
        return None

    def get_alerts_by_layer(
        self, layer_id: str,
    ) -> list[PermanentFailureAlert]:
        """Return alerts for a specific layer."""
        return [
            a for a in self._alerts.values()
            if a.layer_id == layer_id
        ]

    def get_open_alerts(self) -> list[PermanentFailureAlert]:
        """Return non-resolved, non-closed alerts."""
        return [
            a for a in self._alerts.values()
            if a.status
            not in (AlertStatus.resolved, AlertStatus.closed)
        ]

    def get_all_alerts(self) -> list[PermanentFailureAlert]:
        """Return all tracked alerts."""
        return list(self._alerts.values())

    @property
    def alert_count(self) -> int:
        """Total alerts tracked."""
        return len(self._alerts)

    @property
    def open_alert_count(self) -> int:
        """Unresolved alert count."""
        return sum(
            1 for a in self._alerts.values()
            if a.status
            not in (AlertStatus.resolved, AlertStatus.closed)
        )

    # ------------------------------------------------------------------
    # Coverage impact signals
    # ------------------------------------------------------------------

    def coverage_impact_summary(self) -> dict[str, Any]:
        """Summarize coverage impact from open alerts.

        Matches format used by GapDetector.coverage_impact_summary
        for consistent consumption by coverage engine.
        """
        open_alerts = self.get_open_alerts()
        by_impact: dict[str, list[dict[str, Any]]] = {
            "none": [],
            "degraded": [],
            "blocked": [],
        }
        for a in open_alerts:
            key = a.coverage_impact.value
            by_impact.setdefault(key, []).append({
                "alert_id": a.alert_id,
                "evidence_id": a.evidence_id,
                "layer_id": a.layer_id,
                "severity": a.severity.value,
                "failure_reason": a.failure_reason,
                "regulatory_attention": a.regulatory_attention,
            })
        return {
            "total_open_alerts": len(open_alerts),
            "by_impact": {
                k: {"count": len(v), "alerts": v}
                for k, v in by_impact.items()
            },
            "has_blocked_alerts": len(by_impact.get("blocked", [])) > 0,
            "has_degraded_alerts": len(by_impact.get("degraded", [])) > 0,
        }

    # ------------------------------------------------------------------
    # Integration helpers
    # ------------------------------------------------------------------

    def check_retry_state(
        self,
        evidence_id: str,
        layer_id: str,
        retry_count: int,
        batch_id: str | None = None,
        regulatory_attention: bool = False,
    ) -> PermanentFailureAlert | None:
        """Check retry count vs max. Create alert if exceeded.

        Returns alert on permanent failure, None otherwise.
        Integrates with LocalSyncRelay which returns None from
        record_retry() to signal permanent failure.
        """
        from src.protocols.runtime.evidence.local_sync_relay import MAX_RETRIES

        if retry_count > MAX_RETRIES:
            return self.report_retry_exhaustion(
                evidence_id=evidence_id,
                layer_id=layer_id,
                retry_count=retry_count,
                batch_id=batch_id,
                regulatory_attention=regulatory_attention,
            )
        return None

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Return full monitor state as JSON-safe dict."""
        return {
            "alerts": {
                aid: a.to_dict() for aid, a in self._alerts.items()
            },
            "summary": {
                "total": len(self._alerts),
                "open": self.open_alert_count,
            },
        }

    # ------------------------------------------------------------------
    # Test helpers
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Clear all state. For testing only."""
        self._alerts.clear()
