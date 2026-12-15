"""WQ-382: Governance Adherence Metrics — unit tests."""
from __future__ import annotations
import concurrent.futures
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List

import pytest

from src.protocols.runtime.governance_adherence import (
    AdherenceMetricsTracker,
    AdherenceRecord,
    AdherenceScoreStore,
    get_default_tracker,
)


# ---------------------------------------------------------------------------
# Minimal stub that mimics the shape MonitoringSnapshot exposes
# ---------------------------------------------------------------------------

@dataclass
class _Snapshot:
    org_id: str
    workflow_name: str
    gap_labels: List[str]
    total_weight: float
    assessed_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


def _make_tracker() -> AdherenceMetricsTracker:
    return AdherenceMetricsTracker(AdherenceScoreStore())


# ---------------------------------------------------------------------------
# Score computation
# ---------------------------------------------------------------------------

class TestAdherenceScore:
    def test_score_zero_weight_is_one(self):
        record = AdherenceRecord.create(
            org_id="org1", workflow_name="wf", gap_count=0,
            total_weight=0.0, assessed_at=datetime.now(timezone.utc).isoformat()
        )
        assert record.adherence_score == 1.0

    def test_score_half_ceiling(self):
        record = AdherenceRecord.create(
            org_id="org1", workflow_name="wf", gap_count=3,
            total_weight=5.0, assessed_at=datetime.now(timezone.utc).isoformat()
        )
        assert record.adherence_score == pytest.approx(0.5, abs=1e-6)

    def test_score_at_ceiling_is_zero(self):
        record = AdherenceRecord.create(
            org_id="org1", workflow_name="wf", gap_count=5,
            total_weight=10.0, assessed_at=datetime.now(timezone.utc).isoformat()
        )
        assert record.adherence_score == 0.0

    def test_score_above_ceiling_clamped_to_zero(self):
        record = AdherenceRecord.create(
            org_id="org1", workflow_name="wf", gap_count=7,
            total_weight=99.0, assessed_at=datetime.now(timezone.utc).isoformat()
        )
        assert record.adherence_score == 0.0


# ---------------------------------------------------------------------------
# Tracker behaviour
# ---------------------------------------------------------------------------

class TestAdherenceMetricsTracker:
    def test_record_snapshot_returns_record(self):
        tracker = _make_tracker()
        snap = _Snapshot(org_id="org1", workflow_name="wf", gap_labels=[], total_weight=0.0)
        record = tracker.record_snapshot(snap)
        assert isinstance(record, AdherenceRecord)
        assert record.adherence_score == 1.0

    def test_score_returns_latest(self):
        tracker = _make_tracker()
        snap1 = _Snapshot(org_id="org1", workflow_name="wf", gap_labels=["g1"], total_weight=5.0)
        snap2 = _Snapshot(org_id="org1", workflow_name="wf", gap_labels=["g1", "g2"], total_weight=2.0)
        tracker.record_snapshot(snap1)
        tracker.record_snapshot(snap2)
        assert tracker.score("org1", "wf") == pytest.approx(0.8, abs=1e-6)

    def test_score_none_when_no_records(self):
        tracker = _make_tracker()
        assert tracker.score("org_missing", "wf_missing") is None

    def test_history_is_append_only(self):
        tracker = _make_tracker()
        for i in range(5):
            snap = _Snapshot(
                org_id="org1", workflow_name="wf",
                gap_labels=[f"g{i}"], total_weight=float(i)
            )
            tracker.record_snapshot(snap)
        history = tracker.history("org1", "wf")
        assert len(history) == 5

    def test_get_latest_returns_most_recent(self):
        store = AdherenceScoreStore()
        tracker = AdherenceMetricsTracker(store)
        snaps = [
            _Snapshot(org_id="org1", workflow_name="wf", gap_labels=[], total_weight=float(w))
            for w in [3.0, 7.0, 1.0]
        ]
        for s in snaps:
            tracker.record_snapshot(s)
        latest = store.get_latest("org1", "wf")
        assert latest is not None
        assert latest.total_weight == 1.0

    def test_history_independence_across_workflows(self):
        tracker = _make_tracker()
        tracker.record_snapshot(_Snapshot("org1", "wf-a", [], 1.0))
        tracker.record_snapshot(_Snapshot("org1", "wf-b", [], 2.0))
        tracker.record_snapshot(_Snapshot("org1", "wf-a", [], 3.0))
        assert len(tracker.history("org1", "wf-a")) == 2
        assert len(tracker.history("org1", "wf-b")) == 1


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestThreadSafety:
    def test_concurrent_record_snapshot_no_data_loss(self):
        tracker = _make_tracker()

        def do_record(i: int) -> None:
            snap = _Snapshot(
                org_id="org1", workflow_name="wf",
                gap_labels=[f"g{i}"], total_weight=float(i % 10)
            )
            tracker.record_snapshot(snap)

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            futures = [ex.submit(do_record, i) for i in range(10)]
            for f in concurrent.futures.as_completed(futures):
                f.result()  # raise if any thread threw

        history = tracker.history("org1", "wf")
        assert len(history) == 10


# ---------------------------------------------------------------------------
# Module-level default tracker
# ---------------------------------------------------------------------------

class TestDefaultTracker:
    def test_get_default_tracker_returns_instance(self):
        tracker = get_default_tracker()
        assert isinstance(tracker, AdherenceMetricsTracker)

    def test_default_tracker_is_singleton(self):
        assert get_default_tracker() is get_default_tracker()
