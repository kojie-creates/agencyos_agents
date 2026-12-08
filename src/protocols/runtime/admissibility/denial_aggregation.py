"""
WQ-162 -- Denial Aggregation & Triage

Aggregates DenialRecords by failure type, bind point, and source.
Detects spikes and recurrence in denial patterns.
Provides triage priority ordering (high-frequency first).

Design constraints:
  - No sampling: every DenialRecord is counted. Sampling would introduce
    silent systemic failure by hiding low-volume but critical patterns.
  - Deterministic ordering: triage output is stable for identical input.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Sequence

from ..router.app_state import DenialRecord


# ---------------------------------------------------------------------------
# Aggregation result types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AggregationBucket:
    """One row in an aggregation result."""
    key: str
    count: int
    records: tuple[DenialRecord, ...]


@dataclass(frozen=True)
class SpikeResult:
    """Result of spike detection for a single key."""
    key: str
    baseline_rate: float    # avg denials per window in baseline period
    current_rate: float     # denials in the latest window
    spike_ratio: float      # current_rate / baseline_rate
    is_spike: bool


@dataclass(frozen=True)
class RecurrenceResult:
    """Detects a denial pattern that recurs across multiple windows."""
    key: str
    window_count: int       # how many windows this key appeared in
    total_windows: int      # total windows examined
    recurrence_ratio: float # window_count / total_windows
    is_recurring: bool


@dataclass
class TriageEntry:
    """A single entry in the triage priority list."""
    key: str
    count: int
    has_spike: bool
    is_recurring: bool
    priority_score: float


# ---------------------------------------------------------------------------
# Core aggregator
# ---------------------------------------------------------------------------

class DenialAggregator:
    """
    Stateless aggregation engine. Accepts a full list of DenialRecords and
    produces groupings, spike detection, and triage ordering.

    No sampling: every record in the input list is counted exactly once.
    """

    # -- Aggregation by dimension -------------------------------------------

    @staticmethod
    def by_failure_type(records: Sequence[DenialRecord]) -> list[AggregationBucket]:
        """Group by admissibility value (inadmissible | unresolved)."""
        return _aggregate(records, key_fn=lambda r: r.admissibility)

    @staticmethod
    def by_bind_point(records: Sequence[DenialRecord]) -> list[AggregationBucket]:
        """Group by bind_site."""
        return _aggregate(records, key_fn=lambda r: r.bind_site)

    @staticmethod
    def by_source(records: Sequence[DenialRecord]) -> list[AggregationBucket]:
        """Group by reason (the source / cause of denial)."""
        return _aggregate(records, key_fn=lambda r: r.reason)

    @staticmethod
    def by_composite_key(records: Sequence[DenialRecord]) -> list[AggregationBucket]:
        """Group by (admissibility, bind_site, reason) composite."""
        return _aggregate(
            records,
            key_fn=lambda r: f"{r.admissibility}|{r.bind_site}|{r.reason}",
        )

    # -- Spike detection ----------------------------------------------------

    @staticmethod
    def detect_spikes(
        records: Sequence[DenialRecord],
        *,
        window_size: int,
        spike_threshold: float = 2.0,
        key_fn=None,
    ) -> list[SpikeResult]:
        """
        Detect sudden increases in denial rate.

        Splits records into windows of ``window_size``. The last window is
        compared against the average rate of all prior windows. A spike is
        declared when current_rate >= baseline_rate * spike_threshold.

        Args:
            records:         Ordered sequence of DenialRecords (oldest first).
            window_size:     Number of records per window.
            spike_threshold: Multiplier above baseline that constitutes a spike.
            key_fn:          Grouping function (default: bind_site).

        Returns:
            One SpikeResult per key that appeared in the current window.
        """
        if key_fn is None:
            key_fn = lambda r: r.bind_site

        if len(records) < window_size * 2:
            # Need at least two windows for meaningful spike detection.
            return []

        n_windows = len(records) // window_size
        if n_windows < 2:
            return []

        # Split into windows
        windows: list[list[DenialRecord]] = []
        for i in range(n_windows):
            start = i * window_size
            end = start + window_size
            windows.append(list(records[start:end]))

        baseline_windows = windows[:-1]
        current_window = windows[-1]

        # Count per key in baseline
        baseline_counts: dict[str, list[int]] = defaultdict(lambda: [0] * len(baseline_windows))
        for wi, w in enumerate(baseline_windows):
            for r in w:
                k = key_fn(r)
                baseline_counts[k][wi] += 1

        # Count per key in current
        current_counts: Counter = Counter()
        for r in current_window:
            current_counts[key_fn(r)] += 1

        results = []
        for key, cur_count in current_counts.items():
            bl = baseline_counts.get(key, [0] * len(baseline_windows))
            baseline_avg = sum(bl) / len(bl) if bl else 0.0
            ratio = cur_count / baseline_avg if baseline_avg > 0 else math.inf
            results.append(SpikeResult(
                key=key,
                baseline_rate=baseline_avg,
                current_rate=float(cur_count),
                spike_ratio=ratio,
                is_spike=ratio >= spike_threshold,
            ))

        return results

    # -- Recurrence detection -----------------------------------------------

    @staticmethod
    def detect_recurrence(
        records: Sequence[DenialRecord],
        *,
        window_size: int,
        recurrence_threshold: float = 0.5,
        key_fn=None,
    ) -> list[RecurrenceResult]:
        """
        Detect denial patterns that recur across multiple windows.

        A key is recurring if it appears in >= recurrence_threshold fraction
        of all windows.

        Args:
            records:              Ordered sequence (oldest first).
            window_size:          Records per window.
            recurrence_threshold: Fraction of windows a key must appear in.
            key_fn:               Grouping function (default: bind_site).
        """
        if key_fn is None:
            key_fn = lambda r: r.bind_site

        n_windows = len(records) // window_size
        if n_windows < 2:
            return []

        presence: dict[str, int] = defaultdict(int)
        for i in range(n_windows):
            start = i * window_size
            end = start + window_size
            keys_in_window = {key_fn(r) for r in records[start:end]}
            for k in keys_in_window:
                presence[k] += 1

        results = []
        for key, wcount in presence.items():
            ratio = wcount / n_windows
            results.append(RecurrenceResult(
                key=key,
                window_count=wcount,
                total_windows=n_windows,
                recurrence_ratio=ratio,
                is_recurring=ratio >= recurrence_threshold,
            ))

        return results

    # -- Triage priority ordering -------------------------------------------

    @staticmethod
    def triage(
        records: Sequence[DenialRecord],
        *,
        window_size: int = 10,
        spike_threshold: float = 2.0,
        recurrence_threshold: float = 0.5,
        key_fn=None,
    ) -> list[TriageEntry]:
        """
        Produce a priority-ordered list of denial patterns.

        Scoring:
            priority_score = count + (spike_bonus if spike) + (recurrence_bonus if recurring)

        Higher score = higher priority. Ties broken by count desc, then key asc.
        """
        if key_fn is None:
            key_fn = lambda r: r.bind_site

        agg = _aggregate(records, key_fn=key_fn)
        count_map = {b.key: b.count for b in agg}

        spike_map: dict[str, SpikeResult] = {}
        spikes = DenialAggregator.detect_spikes(
            records, window_size=window_size,
            spike_threshold=spike_threshold, key_fn=key_fn,
        )
        for s in spikes:
            spike_map[s.key] = s

        recur_map: dict[str, RecurrenceResult] = {}
        recurrences = DenialAggregator.detect_recurrence(
            records, window_size=window_size,
            recurrence_threshold=recurrence_threshold, key_fn=key_fn,
        )
        for r in recurrences:
            recur_map[r.key] = r

        SPIKE_BONUS = 100
        RECURRENCE_BONUS = 50

        entries = []
        for key, count in count_map.items():
            has_spike = spike_map.get(key, SpikeResult(key, 0, 0, 0, False)).is_spike
            is_recurring = recur_map.get(key, RecurrenceResult(key, 0, 0, 0, False)).is_recurring
            score = float(count)
            if has_spike:
                score += SPIKE_BONUS
            if is_recurring:
                score += RECURRENCE_BONUS
            entries.append(TriageEntry(
                key=key,
                count=count,
                has_spike=has_spike,
                is_recurring=is_recurring,
                priority_score=score,
            ))

        entries.sort(key=lambda e: (-e.priority_score, -e.count, e.key))
        return entries


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _aggregate(
    records: Sequence[DenialRecord],
    *,
    key_fn,
) -> list[AggregationBucket]:
    """Group records by key_fn, return sorted desc by count."""
    groups: dict[str, list[DenialRecord]] = defaultdict(list)
    for r in records:
        groups[key_fn(r)].append(r)

    buckets = [
        AggregationBucket(key=k, count=len(v), records=tuple(v))
        for k, v in groups.items()
    ]
    buckets.sort(key=lambda b: (-b.count, b.key))
    return buckets
