from __future__ import annotations
from datetime import datetime, timezone
from typing import List, Optional

from .schema import AdherenceRecord
from .score_store import AdherenceScoreStore


class AdherenceMetricsTracker:
    def __init__(self, store: AdherenceScoreStore) -> None:
        self._store = store

    def record_snapshot(self, snapshot) -> AdherenceRecord:
        """Accept a MonitoringSnapshot (or any object with org_id, workflow_name,
        gap_labels, total_weight) and persist an AdherenceRecord."""
        assessed_at = getattr(snapshot, "assessed_at", None)
        if assessed_at is None:
            assessed_at = datetime.now(timezone.utc).isoformat()

        record = AdherenceRecord.create(
            org_id=snapshot.org_id,
            workflow_name=snapshot.workflow_name,
            gap_count=len(snapshot.gap_labels),
            total_weight=snapshot.total_weight,
            assessed_at=assessed_at,
        )
        self._store.save(record)
        return record

    def score(self, org_id: str, workflow_name: str) -> Optional[float]:
        record = self._store.get_latest(org_id, workflow_name)
        if record is None:
            return None
        return record.adherence_score

    def history(self, org_id: str, workflow_name: str) -> List[AdherenceRecord]:
        return self._store.get_history(org_id, workflow_name)


_default_store = AdherenceScoreStore()
_default_tracker = AdherenceMetricsTracker(_default_store)


def get_default_tracker() -> AdherenceMetricsTracker:
    return _default_tracker
