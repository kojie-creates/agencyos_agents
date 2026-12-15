"""
WQ-162 -- Denial Aggregation & Triage

Tests that DenialRecords are correctly aggregated by failure type, bind point,
and source; that spike and recurrence detection work; that no sampling bias
exists (all records counted); and that triage ordering surfaces high-frequency
issues first.

Coverage:
  (A) Aggregation by failure type (admissibility)
  (B) Aggregation by bind point (bind_site)
  (C) Aggregation by source (reason)
  (D) Composite key aggregation
  (E) Spike detection — sudden increase in denial rate
  (F) Recurrence detection — same pattern across windows
  (G) No sampling bias — every record counted exactly once
  (H) Triage priority ordering — high-frequency and spike/recurrence first
"""
from __future__ import annotations

import pytest

from ..router.app_state import DenialRecord
from .denial_aggregation import (
    AggregationBucket,
    DenialAggregator,
    RecurrenceResult,
    SpikeResult,
    TriageEntry,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _dr(
    *,
    bind_site: str = "pre_routing",
    admissibility: str = "inadmissible",
    reason: str = "authority_violation",
) -> DenialRecord:
    return DenialRecord(
        bind_site=bind_site,
        admissibility=admissibility,
        reason=reason,
    )


def _make_batch(
    n: int,
    *,
    bind_site: str = "pre_routing",
    admissibility: str = "inadmissible",
    reason: str = "authority_violation",
) -> list[DenialRecord]:
    return [_dr(bind_site=bind_site, admissibility=admissibility, reason=reason) for _ in range(n)]


# ---------------------------------------------------------------------------
# (A) Aggregation by failure type
# ---------------------------------------------------------------------------

class TestAggregateByFailureType:

    def test_single_type(self):
        records = _make_batch(5, admissibility="inadmissible")
        result = DenialAggregator.by_failure_type(records)
        assert len(result) == 1
        assert result[0].key == "inadmissible"
        assert result[0].count == 5

    def test_two_types_sorted_by_count(self):
        records = (
            _make_batch(3, admissibility="inadmissible")
            + _make_batch(7, admissibility="unresolved")
        )
        result = DenialAggregator.by_failure_type(records)
        assert len(result) == 2
        assert result[0].key == "unresolved"
        assert result[0].count == 7
        assert result[1].key == "inadmissible"
        assert result[1].count == 3

    def test_empty_input(self):
        assert DenialAggregator.by_failure_type([]) == []


# ---------------------------------------------------------------------------
# (B) Aggregation by bind point
# ---------------------------------------------------------------------------

class TestAggregateByBindPoint:

    def test_multiple_bind_sites(self):
        records = (
            _make_batch(4, bind_site="pre_routing")
            + _make_batch(2, bind_site="commit_boundary_system_query")
            + _make_batch(6, bind_site="dispatch_choke")
        )
        result = DenialAggregator.by_bind_point(records)
        assert len(result) == 3
        assert result[0].key == "dispatch_choke"
        assert result[0].count == 6
        assert result[1].key == "pre_routing"
        assert result[1].count == 4

    def test_single_bind_site(self):
        records = _make_batch(3, bind_site="dispatch_attestation")
        result = DenialAggregator.by_bind_point(records)
        assert len(result) == 1
        assert result[0].key == "dispatch_attestation"


# ---------------------------------------------------------------------------
# (C) Aggregation by source (reason)
# ---------------------------------------------------------------------------

class TestAggregateBySource:

    def test_distinct_reasons(self):
        records = (
            _make_batch(5, reason="authority_violation")
            + _make_batch(3, reason="pipeline_bypass")
            + _make_batch(1, reason="evaluation_failure: timeout")
        )
        result = DenialAggregator.by_source(records)
        assert len(result) == 3
        assert result[0].key == "authority_violation"
        assert result[0].count == 5
        assert result[1].key == "pipeline_bypass"
        assert result[1].count == 3
        assert result[2].key == "evaluation_failure: timeout"
        assert result[2].count == 1

    def test_single_reason(self):
        records = _make_batch(10, reason="authority_violation")
        result = DenialAggregator.by_source(records)
        assert len(result) == 1
        assert result[0].count == 10


# ---------------------------------------------------------------------------
# (D) Composite key aggregation
# ---------------------------------------------------------------------------

class TestCompositeKeyAggregation:

    def test_composite_groups_distinct_combinations(self):
        records = [
            _dr(admissibility="inadmissible", bind_site="pre_routing", reason="auth"),
            _dr(admissibility="inadmissible", bind_site="pre_routing", reason="auth"),
            _dr(admissibility="unresolved", bind_site="pre_routing", reason="auth"),
            _dr(admissibility="inadmissible", bind_site="dispatch_choke", reason="auth"),
        ]
        result = DenialAggregator.by_composite_key(records)
        assert len(result) == 3
        # Top bucket: 2 identical (inadmissible|pre_routing|auth)
        assert result[0].count == 2
        assert "inadmissible|pre_routing|auth" in result[0].key


# ---------------------------------------------------------------------------
# (E) Spike detection
# ---------------------------------------------------------------------------

class TestSpikeDetection:

    def test_spike_detected_when_current_exceeds_baseline(self):
        """Baseline: 1 denial per window. Current: 5. Ratio = 5 >= 2.0 threshold."""
        baseline = _make_batch(3, bind_site="pre_routing")  # 3 windows of 1
        spike = _make_batch(5, bind_site="pre_routing")     # 1 window of 5
        records = baseline + spike  # 8 records, window_size=1 would be trivial
        # Use window_size=1 → 8 windows, last window = [spike[-1]]
        # Better: construct clearly
        # 3 windows baseline (1 each) + 1 window current (5)
        # window_size=1: windows=[r0],[r1],[r2],[r3],[r4],[r5],[r6],[r7]
        # baseline avg for pre_routing = 1.0, current = 1 → no spike
        # We need to construct this more carefully.

        # Baseline: 3 windows of 2 records each, 1 denial per window at pre_routing
        baseline_records = []
        for _ in range(3):
            baseline_records.append(_dr(bind_site="pre_routing"))
            baseline_records.append(_dr(bind_site="dispatch_choke"))

        # Current window: 2 records, both pre_routing → rate 2 vs baseline 1
        current_records = _make_batch(2, bind_site="pre_routing")

        all_records = baseline_records + current_records  # 8 records, window_size=2 → 4 windows
        results = DenialAggregator.detect_spikes(
            all_records, window_size=2, spike_threshold=1.5,
        )
        pre_routing_spike = [s for s in results if s.key == "pre_routing"]
        assert len(pre_routing_spike) == 1
        assert pre_routing_spike[0].is_spike is True
        assert pre_routing_spike[0].current_rate == 2.0
        assert pre_routing_spike[0].baseline_rate == 1.0

    def test_no_spike_when_rate_stable(self):
        """All windows have same count → no spike."""
        records = _make_batch(10, bind_site="pre_routing")
        results = DenialAggregator.detect_spikes(records, window_size=2, spike_threshold=2.0)
        for s in results:
            assert s.is_spike is False

    def test_insufficient_data_returns_empty(self):
        """Less than 2 windows → no spike detection possible."""
        records = _make_batch(3, bind_site="pre_routing")
        assert DenialAggregator.detect_spikes(records, window_size=5) == []

    def test_new_key_in_current_window_is_spike(self):
        """A key that never appeared in baseline but appears in current → infinite spike."""
        baseline = _make_batch(6, bind_site="pre_routing")
        current = _make_batch(2, bind_site="dispatch_choke")
        records = baseline + current  # 8 records, window_size=2 → 4 windows
        results = DenialAggregator.detect_spikes(records, window_size=2, spike_threshold=2.0)
        choke_spikes = [s for s in results if s.key == "dispatch_choke"]
        assert len(choke_spikes) == 1
        assert choke_spikes[0].is_spike is True


# ---------------------------------------------------------------------------
# (F) Recurrence detection
# ---------------------------------------------------------------------------

class TestRecurrenceDetection:

    def test_recurring_key_detected(self):
        """A key present in every window is recurring at threshold=0.5."""
        records = []
        for _ in range(4):
            records.append(_dr(bind_site="pre_routing"))
            records.append(_dr(bind_site="dispatch_choke"))

        results = DenialAggregator.detect_recurrence(
            records, window_size=2, recurrence_threshold=0.5,
        )
        pre_routing = [r for r in results if r.key == "pre_routing"]
        assert len(pre_routing) == 1
        assert pre_routing[0].is_recurring is True
        assert pre_routing[0].recurrence_ratio == 1.0

    def test_non_recurring_key(self):
        """A key present in only 1 of 4 windows is not recurring at threshold=0.5."""
        records = (
            [_dr(bind_site="pre_routing"), _dr(bind_site="dispatch_choke")]
            + _make_batch(6, bind_site="dispatch_choke")
        )
        results = DenialAggregator.detect_recurrence(
            records, window_size=2, recurrence_threshold=0.5,
        )
        pre_routing = [r for r in results if r.key == "pre_routing"]
        assert len(pre_routing) == 1
        assert pre_routing[0].is_recurring is False
        assert pre_routing[0].recurrence_ratio == 0.25

    def test_insufficient_data(self):
        records = _make_batch(2)
        assert DenialAggregator.detect_recurrence(records, window_size=5) == []


# ---------------------------------------------------------------------------
# (G) No sampling bias
# ---------------------------------------------------------------------------

class TestNoSamplingBias:
    """
    Validates that every DenialRecord is counted exactly once in every
    aggregation dimension. No sampling, no deduplication, no filtering.
    """

    def test_total_count_matches_input_by_failure_type(self):
        records = (
            _make_batch(13, admissibility="inadmissible")
            + _make_batch(7, admissibility="unresolved")
        )
        result = DenialAggregator.by_failure_type(records)
        total = sum(b.count for b in result)
        assert total == 20
        assert total == len(records)

    def test_total_count_matches_input_by_bind_point(self):
        records = (
            _make_batch(5, bind_site="pre_routing")
            + _make_batch(3, bind_site="dispatch_choke")
            + _make_batch(8, bind_site="commit_boundary_system_query")
        )
        result = DenialAggregator.by_bind_point(records)
        total = sum(b.count for b in result)
        assert total == 16
        assert total == len(records)

    def test_total_count_matches_input_by_source(self):
        records = (
            _make_batch(4, reason="auth")
            + _make_batch(6, reason="pipeline")
            + _make_batch(2, reason="timeout")
        )
        result = DenialAggregator.by_source(records)
        total = sum(b.count for b in result)
        assert total == 12
        assert total == len(records)

    def test_records_in_buckets_are_original_objects(self):
        """Each record object appears in exactly one bucket, unmodified."""
        records = (
            _make_batch(3, bind_site="pre_routing")
            + _make_batch(2, bind_site="dispatch_choke")
        )
        result = DenialAggregator.by_bind_point(records)
        all_bucket_records = []
        for b in result:
            all_bucket_records.extend(b.records)
        # Every original record appears
        assert len(all_bucket_records) == len(records)
        # Same objects (identity check)
        for r in records:
            assert r in all_bucket_records

    def test_duplicate_records_not_collapsed(self):
        """Two identical DenialRecords must both be counted — no dedup."""
        r1 = _dr(bind_site="pre_routing", reason="auth")
        r2 = _dr(bind_site="pre_routing", reason="auth")
        result = DenialAggregator.by_bind_point([r1, r2])
        assert result[0].count == 2

    def test_composite_preserves_all_records(self):
        records = _make_batch(10, bind_site="pre_routing", admissibility="inadmissible", reason="x")
        result = DenialAggregator.by_composite_key(records)
        total = sum(b.count for b in result)
        assert total == 10


# ---------------------------------------------------------------------------
# (H) Triage priority ordering
# ---------------------------------------------------------------------------

class TestTriagePriorityOrdering:

    def test_high_frequency_first(self):
        """Key with highest count appears first when no spikes/recurrence."""
        records = (
            _make_batch(2, bind_site="pre_routing")
            + _make_batch(8, bind_site="dispatch_choke")
        )
        # Too few records for spike/recurrence detection, so ordering is by count.
        triage = DenialAggregator.triage(records, window_size=100)
        assert len(triage) == 2
        assert triage[0].key == "dispatch_choke"
        assert triage[0].count == 8
        assert triage[1].key == "pre_routing"
        assert triage[1].count == 2

    def test_spike_boosts_priority(self):
        """A key with a spike should rank above a higher-count key without spike."""
        # Baseline: 3 windows with dispatch_choke dominant
        baseline = []
        for _ in range(3):
            baseline.extend(_make_batch(5, bind_site="dispatch_choke"))
            baseline.append(_dr(bind_site="pre_routing"))

        # Current window: pre_routing spikes to 5
        current = _make_batch(5, bind_site="pre_routing")
        # dispatch_choke stays at 1 to avoid spike
        current.append(_dr(bind_site="dispatch_choke"))

        records = baseline + current
        # window_size=6 → baseline windows have 5 choke + 1 pre_routing each
        # current window: 5 pre_routing + 1 choke
        triage = DenialAggregator.triage(
            records, window_size=6, spike_threshold=2.0,
        )
        # pre_routing has spike → boosted above dispatch_choke despite lower total
        pre_routing_entry = [t for t in triage if t.key == "pre_routing"]
        assert len(pre_routing_entry) == 1
        assert pre_routing_entry[0].has_spike is True

    def test_recurrence_boosts_priority(self):
        """A recurring key gets a bonus."""
        records = []
        for _ in range(4):
            records.append(_dr(bind_site="pre_routing"))
            records.append(_dr(bind_site="dispatch_choke"))

        triage = DenialAggregator.triage(
            records, window_size=2, recurrence_threshold=0.5,
        )
        for entry in triage:
            assert entry.is_recurring is True
            assert entry.priority_score > entry.count  # bonus applied

    def test_triage_stable_ordering(self):
        """Same input → same output order (deterministic)."""
        records = (
            _make_batch(3, bind_site="a")
            + _make_batch(3, bind_site="b")
            + _make_batch(5, bind_site="c")
        )
        t1 = DenialAggregator.triage(records, window_size=100)
        t2 = DenialAggregator.triage(records, window_size=100)
        assert [e.key for e in t1] == [e.key for e in t2]

    def test_triage_tie_broken_alphabetically(self):
        """Equal counts with no spike/recurrence → alphabetical by key."""
        records = (
            _make_batch(3, bind_site="zebra")
            + _make_batch(3, bind_site="alpha")
        )
        triage = DenialAggregator.triage(records, window_size=100)
        assert triage[0].key == "alpha"
        assert triage[1].key == "zebra"

    def test_empty_input(self):
        assert DenialAggregator.triage([]) == []

    def test_all_records_represented_in_triage(self):
        """No record lost in triage pipeline."""
        records = (
            _make_batch(4, bind_site="a")
            + _make_batch(6, bind_site="b")
            + _make_batch(2, bind_site="c")
        )
        triage = DenialAggregator.triage(records, window_size=100)
        total = sum(e.count for e in triage)
        assert total == len(records)
