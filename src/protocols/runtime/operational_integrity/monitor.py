"""
IntegrityMonitor - WQ-329.

Samples operational integrity sub-scores, computes an aggregated score,
emits an IntegrityAttestation and - for non-HEALTHY bands - raises a
MonitoringAlert via the provided alert_sink.

Constraints:
    - No network or infrastructure dependencies.
    - Alerts are constructed directly; no dependency on alert_engine.
    - All side-effects go through injected collaborators (store, alert_sink,
      clock) so the monitor is fully testable.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional

from src.protocols.runtime.deployment.contract import DeploymentContract
from src.protocols.runtime.deployment.metadata import EnvironmentMetadata
from src.protocols.runtime.governance_monitor.schema import AlertSeverity, MonitoringAlert
from src.protocols.runtime.operational_integrity.attestation_store import AttestationStore
from src.protocols.runtime.operational_integrity.collectors import sample_config_validity
from src.protocols.runtime.operational_integrity.schema import (
    IntegrityAttestation,
    IntegrityBand,
    IntegrityMonitorConfig,
    IntegritySubScores,
)
from src.protocols.runtime.operational_integrity.score import (
    classify_band,
    compute_integrity_score,
)


@dataclass
class _Sample:
    failures: int = 0
    total: int = 0
    missing: int = 0
    expected: int = 0


AlertSink = Callable[[MonitoringAlert], None]
Clock = Callable[[], datetime]


def _default_clock() -> datetime:
    return datetime.now(timezone.utc)


class IntegrityMonitor:
    """
    Coordinates periodic sampling of operational integrity signals.

    Collaborators:
        config      - IntegrityMonitorConfig.
        contract    - DeploymentContract used for config validity sampling.
        metadata    - EnvironmentMetadata attached to emitted attestations.
        store       - Optional AttestationStore; when provided, each sample
                      is appended.
        alert_sink  - Optional callable invoked with MonitoringAlert when
                      the computed band is not HEALTHY.
        clock       - Callable returning a timezone-aware datetime; defaults
                      to datetime.now(timezone.utc).
    """

    def __init__(
        self,
        config: IntegrityMonitorConfig,
        contract: DeploymentContract,
        metadata: EnvironmentMetadata,
        store: Optional[AttestationStore] = None,
        alert_sink: Optional[AlertSink] = None,
        clock: Optional[Clock] = None,
    ) -> None:
        self._config = config
        self._contract = contract
        self._metadata = metadata
        self._store = store
        self._alert_sink = alert_sink
        self._clock = clock or _default_clock
        self._pending = _Sample()

    # -- Signal ingestion ------------------------------------------------

    def record_failure(self, failed: bool = True) -> None:
        """Record a run outcome against the sampling window."""
        self._pending.total += 1
        if failed:
            self._pending.failures += 1

    def record_log_expectation(self, missing: bool = False) -> None:
        """Record one expected log event; mark it as missing when applicable."""
        self._pending.expected += 1
        if missing:
            self._pending.missing += 1

    # -- Sampling --------------------------------------------------------

    def sample_once(self) -> IntegrityAttestation:
        """
        Compute sub-scores from the pending window, build an attestation,
        persist it (if a store was supplied) and emit an alert when the
        band is not HEALTHY. The pending window is cleared after sampling.
        """
        p = self._pending
        self._pending = _Sample()

        failure_score = _safe_ratio_complement(p.failures, p.total)
        missing_log_score = _safe_ratio_complement(p.missing, p.expected)
        config_score = sample_config_validity(self._contract, self._metadata)

        sub_scores = IntegritySubScores(
            failure_rate_score=failure_score,
            missing_log_rate_score=missing_log_score,
            config_validity_score=config_score,
        )
        score = compute_integrity_score(sub_scores, self._config)
        band = classify_band(score)

        sampled_at = self._clock().isoformat()
        attestation = IntegrityAttestation(
            attestation_id=str(uuid.uuid4()),
            environment_id=self._metadata.environment_id,
            org_id=self._metadata.org_id,
            deployment_mode=self._metadata.deployment_mode.value,
            score=score,
            band=band,
            sub_scores=sub_scores,
            sampled_at=sampled_at,
            detail=None,
        )

        if self._store is not None:
            self._store.append(attestation)

        self._maybe_emit_alert(attestation)
        return attestation

    # -- Alerting --------------------------------------------------------

    def _maybe_emit_alert(self, attestation: IntegrityAttestation) -> None:
        """
        Map integrity band -> alert severity and invoke the sink.

        DEGRADED -> HIGH, CRITICAL -> CRITICAL, HEALTHY -> no alert.
        """
        if self._alert_sink is None:
            return
        if attestation.band == IntegrityBand.HEALTHY:
            return

        severity = (
            AlertSeverity.CRITICAL
            if attestation.band == IntegrityBand.CRITICAL
            else AlertSeverity.HIGH
        )
        message = (
            f"Operational integrity {attestation.band.value} "
            f"(score={attestation.score:.4f}) for environment "
            f"'{attestation.environment_id}'."
        )
        alert = MonitoringAlert(
            alert_id=str(uuid.uuid4()),
            org_id=attestation.org_id or "",
            workflow_name=self._config.workflow_name,
            severity=severity,
            new_gaps=[],
            weight_delta=0.0,
            snapshot_id=attestation.attestation_id,
            triggered_at=attestation.sampled_at,
            message=message,
        )
        self._alert_sink(alert)


def _safe_ratio_complement(numerator: int, denominator: int) -> float:
    """Return 1 - numerator/denominator, clamped; 1.0 when denominator <= 0."""
    n = max(0, int(numerator))
    d = max(0, int(denominator))
    if d <= 0:
        return 1.0
    if n >= d:
        return 0.0
    return 1.0 - (n / d)
