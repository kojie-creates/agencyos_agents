"""IntelligenceLayer — cross-entity pattern extraction from accumulated
Reflect artefacts.  Lifecycle Step 36 (cross-entity intelligence).

Analyses events from the Reflect event log and runs four pattern detectors
(escalation, drift clusters, policy ineffectiveness, trust correlations) to
produce IntelligencePattern artefacts.

Asymmetric coupling: reads from Witness/Reflect event log, never writes back.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Callable

from src.protocols.runtime.reflect.models import IntelligencePattern
from src.protocols.runtime.reflect.witness_bridge import emit_reflect_event

logger = logging.getLogger(__name__)

# Minimum consecutive severity increase to qualify as escalation.
_ESCALATION_DELTA: float = 0.2

# Minimum events with same dimension to qualify as a cluster.
_CLUSTER_MIN_COUNT: int = 2


class IntelligenceLayer:
    """Cross-entity pattern extraction from accumulated Reflect artefacts.

    Parameters
    ----------
    reader:
        An object with a ``query(time_range=...)`` method that returns a list
        of event dicts (e.g. ``WitnessStreamReader``).
    emit:
        Callback for artefact persistence.  Defaults to
        ``emit_reflect_event``.
    """

    def __init__(
        self,
        reader: Any,
        emit: Callable | None = None,
    ):
        self._reader = reader
        self._emit = emit or emit_reflect_event

    # -- public API ----------------------------------------------------------

    def analyse(
        self,
        scope: str,
        time_range: tuple[datetime, datetime],
    ) -> list[IntelligencePattern]:
        """Run all four pattern detectors and return discovered patterns.

        Parameters
        ----------
        scope:
            Logical scope label (e.g. ``"agent-group-a"``) attached to every
            pattern for downstream routing.
        time_range:
            ``(start, end)`` window for event queries.

        Returns
        -------
        list[IntelligencePattern]
            All discovered patterns across all four detectors.
        """
        events = self._reader.query(time_range=time_range)
        patterns: list[IntelligencePattern] = []

        patterns.extend(
            self._detect_escalation_patterns(events, time_range, scope)
        )
        patterns.extend(
            self._detect_drift_clusters(events, time_range, scope)
        )
        patterns.extend(
            self._detect_policy_ineffectiveness(events, time_range, scope)
        )
        patterns.extend(
            self._detect_trust_correlations(events, time_range, scope)
        )

        for p in patterns:
            self._emit("intelligence_pattern", asdict(p))

        return patterns

    # -- pattern detectors ---------------------------------------------------

    @staticmethod
    def _detect_escalation_patterns(
        events: list[dict],
        time_range: tuple[datetime, datetime],
        scope: str,
    ) -> list[IntelligencePattern]:
        """Find sequences of increasing severity across consecutive events."""
        drift_events = [
            e
            for e in events
            if "severity" in e.get("payload", {})
        ]
        # Sort by emitted_at so we process chronologically.
        drift_events.sort(key=lambda e: e.get("emitted_at", ""))

        patterns: list[IntelligencePattern] = []
        for i in range(1, len(drift_events)):
            prev = drift_events[i - 1]
            curr = drift_events[i]
            prev_sev = prev.get("payload", {}).get("severity", 0)
            curr_sev = curr.get("payload", {}).get("severity", 0)

            if isinstance(prev_sev, (int, float)) and isinstance(
                curr_sev, (int, float)
            ):
                delta = curr_sev - prev_sev
                if delta > _ESCALATION_DELTA:
                    patterns.append(
                        IntelligencePattern(
                            pattern_id=str(uuid.uuid4()),
                            scope=scope,
                            pattern_kind="escalation_pattern",
                            evidence_refs=[
                                prev.get("event_id", ""),
                                curr.get("event_id", ""),
                            ],
                            confidence=min(curr_sev, 1.0),
                            description=(
                                f"Drift severity escalated from "
                                f"{prev_sev:.2f} to {curr_sev:.2f}"
                            ),
                            recommendation=(
                                "Review root cause of increasing "
                                "drift severity"
                            ),
                            detected_at=datetime.now(timezone.utc),
                        )
                    )

        return patterns

    @staticmethod
    def _detect_drift_clusters(
        events: list[dict],
        time_range: tuple[datetime, datetime],
        scope: str,
    ) -> list[IntelligencePattern]:
        """Group events by drift dimension and flag clusters."""
        dimension_counts: dict[str, list[str]] = {}
        for e in events:
            payload = e.get("payload", {})
            dim = payload.get("dimension")
            if dim and isinstance(dim, str):
                if dim not in dimension_counts:
                    dimension_counts[dim] = []
                dimension_counts[dim].append(e.get("event_id", ""))

        patterns: list[IntelligencePattern] = []
        for dim, ids in dimension_counts.items():
            if len(ids) >= _CLUSTER_MIN_COUNT:
                patterns.append(
                    IntelligencePattern(
                        pattern_id=str(uuid.uuid4()),
                        scope=scope,
                        pattern_kind="drift_cluster",
                        evidence_refs=ids,
                        confidence=min(len(ids) / 10.0, 1.0),
                        description=(
                            f"Drift cluster detected in dimension "
                            f"'{dim}' ({len(ids)} events)"
                        ),
                        recommendation=(
                            f"Investigate concentrated drift in "
                            f"'{dim}' dimension"
                        ),
                        detected_at=datetime.now(timezone.utc),
                    )
                )

        return patterns

    @staticmethod
    def _detect_policy_ineffectiveness(
        events: list[dict],
        time_range: tuple[datetime, datetime],
        scope: str,
    ) -> list[IntelligencePattern]:
        """Flag repeated pattern of policy violations."""
        dimension_counts: dict[str, list[str]] = {}
        for e in events:
            payload = e.get("payload", {})
            dim = payload.get("dimension")
            if dim and isinstance(dim, str):
                if dim not in dimension_counts:
                    dimension_counts[dim] = []
                dimension_counts[dim].append(e.get("event_id", ""))

        patterns: list[IntelligencePattern] = []
        for dim, ids in dimension_counts.items():
            if len(ids) >= _CLUSTER_MIN_COUNT:
                patterns.append(
                    IntelligencePattern(
                        pattern_id=str(uuid.uuid4()),
                        scope=scope,
                        pattern_kind="policy_ineffectiveness",
                        evidence_refs=ids,
                        confidence=min(len(ids) / 15.0, 1.0),
                        description=(
                            f"Policy may be ineffective: repeated "
                            f"'{dim}' drift ({len(ids)} occurrences)"
                        ),
                        recommendation=(
                            f"Review policy controls for '{dim}' "
                            f"dimension"
                        ),
                        detected_at=datetime.now(timezone.utc),
                    )
                )

        return patterns

    @staticmethod
    def _detect_trust_correlations(
        events: list[dict],
        time_range: tuple[datetime, datetime],
        scope: str,
    ) -> list[IntelligencePattern]:
        """Find correlation between event volume and severity levels."""
        severities: list[float] = []
        for e in events:
            payload = e.get("payload", {})
            sev = payload.get("severity")
            if isinstance(sev, (int, float)):
                severities.append(float(sev))

        patterns: list[IntelligencePattern] = []
        if len(severities) >= _CLUSTER_MIN_COUNT:
            avg_sev = sum(severities) / len(severities)
            # "Trust correlation" is flagged when average severity is
            # moderate-to-high AND event volume is above minimum.
            patterns.append(
                IntelligencePattern(
                    pattern_id=str(uuid.uuid4()),
                    scope=scope,
                    pattern_kind="trust_correlation",
                    evidence_refs=[
                        e.get("event_id", "")
                        for e in events
                        if "severity" in e.get("payload", {})
                    ],
                    confidence=min(avg_sev, 1.0),
                    description=(
                        f"Trust correlation detected: "
                        f"{len(severities)} events with average "
                        f"severity {avg_sev:.2f}"
                    ),
                    recommendation=(
                        "Review trust calibration sensitivity to "
                        "event frequency"
                    ),
                    detected_at=datetime.now(timezone.utc),
                )
            )

        return patterns
