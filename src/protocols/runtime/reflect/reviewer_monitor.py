"""ReviewerMonitor — monitors reviewer behaviour for drift across four dimensions.

Reads Witness events to infer reviewer patterns (override frequency, review
latency, consistency, and fatigue indicators).  Each dimension returns a
``ReviewerDriftSignal`` when a meaningful signal is detected.
"""

from __future__ import annotations

import logging
import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.reflect.config import REVIEWER_DIMENSIONS, DRIFT_SEVERITY_THRESHOLD
from src.protocols.runtime.reflect.models import ReviewerDriftSignal
from src.protocols.runtime.reflect.reader import WitnessStreamReader

logger = logging.getLogger(__name__)


class ReviewerMonitor:
    """Evaluates reviewer drift over a time window.

    A "reviewer" is identified by the ``emitted_by`` field in Witness events.
    The monitor analyses the reviewer's recent behaviour across four axes:

    * **overrides_increasing** — proportion of events where the reviewer's
      outcome contradicts the runtime outcome (e.g. dashboard success while
      runtime failed).
    * **time_to_review** — interval between consecutive events emitted by
      the same reviewer; long gaps may indicate reduced attention.
    * **consistency_score** — variance of the reviewer's status-value
      distribution; high variance suggests unpredictable behaviour.
    * **fatigue_indicator** — increasing event volume over the window may
      indicate reviewer fatigue / reduced scrutiny.
    """

    def __init__(
        self,
        reader: WitnessStreamReader,
        config: dict | None = None,
    ):
        self._reader = reader
        self._config = config or {}
        self._severity_threshold = self._config.get(
            "drift_severity_threshold", DRIFT_SEVERITY_THRESHOLD
        )

    # -- public API ----------------------------------------------------------

    def monitor(
        self,
        reviewer_id: str,
        window: tuple[datetime, datetime],
    ) -> list[ReviewerDriftSignal]:
        """Run all four reviewer dimensions for *reviewer_id* over *window*.

        Returns a list of non-None ``ReviewerDriftSignal`` instances.
        """
        events = self._reader.query(
            filter={"emitted_by": reviewer_id},
            time_range=window,
        )

        if not events:
            return []

        signals: list[ReviewerDriftSignal] = []
        now = datetime.now(timezone.utc)
        event_ids = [ev.get("event_id", "") for ev in events if ev.get("event_id")]

        # 1. overrides_increasing
        signal = self._check_overrides(reviewer_id, events, event_ids, now)
        if signal is not None:
            signals.append(signal)

        # 2. time_to_review
        signal = self._check_time_to_review(reviewer_id, events, event_ids, now)
        if signal is not None:
            signals.append(signal)

        # 3. consistency_score
        signal = self._check_consistency(reviewer_id, events, event_ids, now)
        if signal is not None:
            signals.append(signal)

        # 4. fatigue_indicator
        signal = self._check_fatigue(reviewer_id, events, event_ids, now)
        if signal is not None:
            signals.append(signal)

        return signals

    # -- private dimension checks --------------------------------------------

    def _check_overrides(
        self,
        reviewer_id: str,
        events: list[dict],
        event_ids: list[str],
        now: datetime,
    ) -> ReviewerDriftSignal | None:
        """Override rate: proportion of events where dashboard != runtime."""
        if len(events) < 2:
            return None

        override_count = 0
        total = 0
        for ev in events:
            dashboard = ev.get("dashboard_status")
            runtime = ev.get("runtime_status_code")
            if dashboard is not None and runtime is not None:
                total += 1
                if dashboard != runtime:
                    override_count += 1

        if total == 0:
            return None

        override_rate = override_count / total
        severity = min(override_rate, 1.0)

        if severity < self._severity_threshold:
            return None

        return ReviewerDriftSignal(
            reviewer_id=reviewer_id,
            severity=severity,
            evidence_refs=event_ids,
            dimension="overrides_increasing",
            detected_at=now,
        )

    def _check_time_to_review(
        self,
        reviewer_id: str,
        events: list[dict],
        event_ids: list[str],
        now: datetime,
    ) -> ReviewerDriftSignal | None:
        """Time-to-review: coefficient of variation of inter-event gaps.

        High CV means the reviewer's attention is erratic.
        """
        timestamps: list[datetime] = []
        for ev in events:
            raw = ev.get("emitted_at")
            if raw:
                try:
                    timestamps.append(datetime.fromisoformat(str(raw)))
                except (ValueError, TypeError):
                    continue

        if len(timestamps) < 3:
            return None

        timestamps.sort()
        gaps: list[float] = []
        for i in range(1, len(timestamps)):
            gaps.append(
                max((timestamps[i] - timestamps[i - 1]).total_seconds(), 0.0)
            )

        mean_gap = sum(gaps) / len(gaps)
        if mean_gap < 1e-6:
            return None

        variance = sum((g - mean_gap) ** 2 for g in gaps) / (len(gaps) - 1)
        std = math.sqrt(variance)
        cv = std / mean_gap  # Coefficient of variation.

        # Severity: CV > 1.0 is high variance; scale to [0, 1].
        severity = min(cv / 3.0, 1.0)

        if severity < self._severity_threshold:
            return None

        return ReviewerDriftSignal(
            reviewer_id=reviewer_id,
            severity=severity,
            evidence_refs=event_ids,
            dimension="time_to_review",
            detected_at=now,
        )

    def _check_consistency(
        self,
        reviewer_id: str,
        events: list[dict],
        event_ids: list[str],
        now: datetime,
    ) -> ReviewerDriftSignal | None:
        """Consistency: normalised entropy of reviewer's status distribution.

        High entropy (many different status values) suggests inconsistent
        behaviour.
        """
        status_counts: dict[str, int] = defaultdict(int)
        for ev in events:
            # Use dashboard_status as the reviewer's assessment.
            status = ev.get("dashboard_status")
            if status is not None:
                status_counts[str(status)] += 1

        total = sum(status_counts.values())
        if total < 2:
            return None

        # Shannon entropy normalised to [0, 1].
        entropy = 0.0
        for count in status_counts.values():
            p = count / total
            if p > 0:
                entropy -= p * math.log2(p)

        max_entropy = math.log2(len(status_counts)) if len(status_counts) > 1 else 1.0
        norm_entropy = entropy / max_entropy

        severity = min(norm_entropy, 1.0)
        if severity < self._severity_threshold:
            return None

        return ReviewerDriftSignal(
            reviewer_id=reviewer_id,
            severity=severity,
            evidence_refs=event_ids,
            dimension="consistency_score",
            detected_at=now,
        )

    def _check_fatigue(
        self,
        reviewer_id: str,
        events: list[dict],
        event_ids: list[str],
        now: datetime,
    ) -> ReviewerDriftSignal | None:
        """Fatigue indicator: event volume acceleration over the window.

        Compares the number of events in the first half vs. the second half.
        A significant increase suggests the reviewer is handling increasing
        volume (potential fatigue).
        """
        if len(events) < 4:
            return None

        mid = len(events) // 2
        first_half = events[:mid]
        second_half = events[mid:]

        # Compare rates per second (not raw counts) to account for uneven
        # time splits.
        def _span(evs: list[dict]) -> float:
            times = []
            for ev in evs:
                raw = ev.get("emitted_at")
                if raw:
                    try:
                        times.append(datetime.fromisoformat(str(raw)))
                    except (ValueError, TypeError):
                        continue
            if len(times) < 2:
                return 1.0  # fallback
            return max((times[-1] - times[0]).total_seconds(), 1.0)

        first_span = _span(first_half)
        second_span = _span(second_half)

        rate_first = len(first_half) / first_span
        rate_second = len(second_half) / second_span

        if rate_first <= 0:
            return None

        rate_ratio = rate_second / rate_first
        # ratio > 1.0 means acceleration.
        if rate_ratio <= 1.0:
            return None

        severity = min((rate_ratio - 1.0) / 3.0, 1.0)  # Scale.

        if severity < self._severity_threshold:
            return None

        return ReviewerDriftSignal(
            reviewer_id=reviewer_id,
            severity=severity,
            evidence_refs=event_ids,
            dimension="fatigue_indicator",
            detected_at=now,
        )
