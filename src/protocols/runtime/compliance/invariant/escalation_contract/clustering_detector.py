"""
WQ-UNI-186 — Clustering Detector: Exception Clustering Detection Logic.

Detects exception clusters for (control_id, subscriber_id) pairs within the
clustering window. Produces ClusteringDetectionResult for each pair.

Governed artifact — do not modify without architectural review.

WQ-UNI-186 design reference: team/handoffs/WQ-UNI-186_architect_design.md §3
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Callable, Optional

from src.protocols.runtime.compliance.invariant.enforcement_gate import ViolationTier
from src.protocols.runtime.compliance.invariant.escalation_contract.escalation_config import (
    CLUSTER_WINDOW_DAYS,
    T2_CLUSTER_THRESHOLD,
    T3_CLUSTER_THRESHOLD,
    EscalationConfig,
)


# ---------------------------------------------------------------------------
# Result types — frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ClusteringDetectionResult:
    """
    Result of clustering detection for a given control_id.

    Fields:
        control_id:        The control being evaluated.
        subscriber_id:     The subscriber for whom violations are counted.
        tier:              The current ViolationTier of the control.
        exception_count:   Number of exceptions in the window.
        threshold:         The threshold that was exceeded (or not).
        clustered:         True if exception_count >= threshold.
        window_start:      ISO8601 date marking the start of the window.
        window_end:        ISO8601 date marking the end of the window.
        detected_at:       ISO8601 UTC timestamp of this detection.
    """
    control_id: str
    subscriber_id: str
    tier: ViolationTier
    exception_count: int
    threshold: int
    clustered: bool
    window_start: str
    window_end: str
    detected_at: str


# ---------------------------------------------------------------------------
# Clustering detector
# ---------------------------------------------------------------------------

class ClusteringDetector:
    """
    Detects exception clusters for (control_id, subscriber_id) pairs.

    Scans the ImmutableEventLog for exception records within the clustering
    window and computes ClusteringDetectionResult for each pair where the
    threshold was exceeded.

    WQ-UNI-186 design reference: team/handoffs/WQ-UNI-186_architect_design.md §3
    """

    def __init__(
        self,
        config: Optional[EscalationConfig] = None,
    ) -> None:
        self._config = config or EscalationConfig()

    def detect_clusters(
        self,
        window_days: int = CLUSTER_WINDOW_DAYS,
        event_log_reader: Optional[Callable[[str, str], list]] = None,
        get_tier_fn: Optional[Callable[[str], ViolationTier]] = None,
    ) -> tuple[ClusteringDetectionResult, ...]:
        """
        Scan the event log for all exception records in the window.

        This method requires an event_log_reader callable that accepts
        (start_date, end_date) and returns a list of exception event records
        with control_id, subscriber_id, and detected_at fields.

        Returns ClusteringDetectionResult for each (control_id, subscriber_id)
        pair where the threshold was exceeded.

        Args:
            window_days:        Number of days to look back (default from config).
            event_log_reader:   Callable(start_date, end_date) -> list of events.
                                 Each event dict must have: control_id, subscriber_id,
                                 detected_at.
            get_tier_fn:        Callable(control_id) -> ViolationTier.
                                 Looks up the current tier for the control.

        Returns:
            Tuple of ClusteringDetectionResult — one per clustered pair.

        Note:
            In production, event_log_reader should query the ImmutableEventLog
            for ucl_control_violation events within the window.
        """
        if event_log_reader is None:
            # No reader provided — return empty result
            return ()

        now = datetime.now(timezone.utc)
        window_end = now
        window_start = now - timedelta(days=window_days)

        window_start_str = window_start.date().isoformat()
        window_end_str = window_end.date().isoformat()

        events = event_log_reader(
            start_date=window_start_str,
            end_date=window_end_str,
        )

        # Group events by (control_id, subscriber_id)
        from collections import defaultdict
        groups: dict[tuple[str, str], list] = defaultdict(list)
        for event in events:
            key = (event.get("control_id", ""), event.get("subscriber_id", ""))
            groups[key].append(event)

        results: list[ClusteringDetectionResult] = []
        detected_at = now.isoformat()

        for (control_id, subscriber_id), events_list in groups.items():
            if not control_id:
                continue

            exception_count = len(events_list)

            # Look up tier
            tier = ViolationTier.T3  # default to T3 if lookup fails
            if get_tier_fn is not None:
                try:
                    tier = get_tier_fn(control_id)
                except Exception:
                    tier = ViolationTier.T3

            # Get threshold for this tier
            try:
                threshold = self._config.get_threshold(tier.value)
            except ValueError:
                threshold = T3_CLUSTER_THRESHOLD

            clustered = exception_count >= threshold

            result = ClusteringDetectionResult(
                control_id=control_id,
                subscriber_id=subscriber_id,
                tier=tier,
                exception_count=exception_count,
                threshold=threshold,
                clustered=clustered,
                window_start=window_start_str,
                window_end=window_end_str,
                detected_at=detected_at,
            )
            results.append(result)

        # Return only clustered results (filtered)
        return tuple(r for r in results if r.clustered)

    def detect_clusters_from_events(
        self,
        events: list[dict],
        window_start: str,
        window_end: str,
        get_tier_fn: Optional[Callable[[str], ViolationTier]] = None,
    ) -> tuple[ClusteringDetectionResult, ...]:
        """
        Compute clustering detection results from a pre-fetched event list.

        This is a convenience method that accepts events already fetched from
        the event log, avoiding the need for a reader callback.

        Args:
            events:       List of exception event dicts with control_id, subscriber_id.
            window_start: ISO8601 date marking the start of the window.
            window_end:   ISO8601 date marking the end of the window.
            get_tier_fn:  Callable(control_id) -> ViolationTier.

        Returns:
            Tuple of ClusteringDetectionResult — one per clustered pair.
        """
        from collections import defaultdict

        groups: dict[tuple[str, str], list] = defaultdict(list)
        for event in events:
            key = (event.get("control_id", ""), event.get("subscriber_id", ""))
            if key[0]:  # Skip events with no control_id
                groups[key].append(event)

        results: list[ClusteringDetectionResult] = []
        detected_at = datetime.now(timezone.utc).isoformat()

        for (control_id, subscriber_id), events_list in groups.items():
            exception_count = len(events_list)

            tier = ViolationTier.T3
            if get_tier_fn is not None:
                try:
                    tier = get_tier_fn(control_id)
                except Exception:
                    tier = ViolationTier.T3

            try:
                threshold = self._config.get_threshold(tier.value)
            except ValueError:
                threshold = T3_CLUSTER_THRESHOLD

            clustered = exception_count >= threshold

            if clustered:
                result = ClusteringDetectionResult(
                    control_id=control_id,
                    subscriber_id=subscriber_id,
                    tier=tier,
                    exception_count=exception_count,
                    threshold=threshold,
                    clustered=clustered,
                    window_start=window_start,
                    window_end=window_end,
                    detected_at=detected_at,
                )
                results.append(result)

        return tuple(results)