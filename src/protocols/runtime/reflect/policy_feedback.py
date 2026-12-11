"""PolicyFeedbackLoop — generates policy amendment recommendations from observed
drift.  Lifecycle Step 33.

Consumes drift signals and incident retrospectives to produce PolicyFeedback
artefacts.  Each drift signal is evaluated for policy implications and
human-readable amendment suggestions are generated.
"""

from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Callable

from src.protocols.runtime.reflect.models import (
    DriftSignal,
    IncidentRetrospective,
    PolicyFeedback,
)
from src.protocols.runtime.reflect.witness_bridge import emit_reflect_event

logger = logging.getLogger(__name__)


class PolicyFeedbackLoop:
    """Generates policy amendment recommendations from observed drift.

    Parameters
    ----------
    emit:
        Callback for artefact persistence.  Defaults to
        ``emit_reflect_event``.
    """

    def __init__(self, emit: Callable | None = None):
        self._emit = emit or emit_reflect_event

    # -- public API ----------------------------------------------------------

    def evaluate(
        self,
        policy_id: str,
        drift_signals: list[DriftSignal],
        incidents: list[IncidentRetrospective],
    ) -> list[PolicyFeedback]:
        """Evaluate drift signals against a policy.

        Returns a list of ``PolicyFeedback`` artefacts, one per drift signal
        plus one aggregate if incidents exist.
        """
        results: list[PolicyFeedback] = []
        now = datetime.now(timezone.utc)

        # One feedback per drift signal.
        for signal in drift_signals:
            amendments = self.suggest_amendments(signal)
            triggered = [signal.dimension]
            triggered.extend(
                inc.incident_id for inc in incidents
            )

            artefact = PolicyFeedback(
                policy_id=policy_id,
                observed_outcomes=[
                    {
                        "dimension": signal.dimension,
                        "severity": signal.severity,
                        "divergence": signal.divergence,
                    }
                ],
                suggested_amendments=amendments,
                drift_signals_triggered=triggered,
                created_at=now,
            )

            self._emit("policy_feedback", asdict(artefact))
            results.append(artefact)

        # Aggregate feedback if incidents exist (captures cross-signal
        # implications).
        if incidents:
            all_amends: list[str] = []
            all_triggered: list[str] = []
            for a in results:
                all_amends.extend(a.suggested_amendments)
                all_triggered.extend(a.drift_signals_triggered)

            aggregate = PolicyFeedback(
                policy_id=policy_id,
                observed_outcomes=[
                    {
                        "incident_count": len(incidents),
                        "signal_count": len(drift_signals),
                    }
                ],
                suggested_amendments=list(dict.fromkeys(all_amends)),
                drift_signals_triggered=list(dict.fromkeys(all_triggered)),
                created_at=now,
            )
            self._emit("policy_feedback", asdict(aggregate))
            results.append(aggregate)

        return results

    @staticmethod
    def suggest_amendments(signal: DriftSignal) -> list[str]:
        """Generate human-readable amendment suggestions for a drift signal.

        Recommendations are based on the drift dimension.
        """
        dimension_map: dict[str, list[str]] = {
            "action": [
                "Review action boundary thresholds",
                "Audit action permission grants",
            ],
            "target": [
                "Re-evaluate target selection criteria",
                "Update target allowlist/blocklist",
            ],
            "temporal": [
                "Adjust scheduling constraints",
                "Review timeout and latency SLAs",
            ],
            "outcome": [
                "Reassess outcome success criteria",
                "Tighten outcome validation rules",
            ],
            "semantic": [
                "Update semantic interpretation model",
                "Review context classification rules",
            ],
        }

        base = dimension_map.get(
            signal.dimension,
            ["Review drift signal for manual assessment"],
        )

        if signal.severity > 0.7:
            base.append(f"Escalate: severity ({signal.severity:.2f}) exceeds threshold")

        return base
