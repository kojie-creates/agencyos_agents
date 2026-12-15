from __future__ import annotations
import threading
from typing import Dict, List, Optional, Tuple

from .schema import AdherenceRecord


class AdherenceScoreStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: Dict[Tuple[str, str], List[AdherenceRecord]] = {}

    def save(self, record: AdherenceRecord) -> None:
        key = (record.org_id, record.workflow_name)
        with self._lock:
            if key not in self._records:
                self._records[key] = []
            self._records[key].append(record)

    def get_latest(self, org_id: str, workflow_name: str) -> Optional[AdherenceRecord]:
        key = (org_id, workflow_name)
        with self._lock:
            records = self._records.get(key)
            if not records:
                return None
            return records[-1]

    def get_history(self, org_id: str, workflow_name: str) -> List[AdherenceRecord]:
        key = (org_id, workflow_name)
        with self._lock:
            return list(self._records.get(key, []))
