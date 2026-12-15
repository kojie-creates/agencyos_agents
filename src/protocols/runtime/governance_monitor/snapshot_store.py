from __future__ import annotations
import json
import os
from pathlib import Path
from typing import List, Optional
from .schema import MonitoringSnapshot


_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_STORE_DIR = _PROJECT_ROOT / "runtime_state" / "governance_monitor"


def _store_path(org_id: str) -> Path:
    return _STORE_DIR / f"{org_id}_snapshots.json"


def _load_org_file(org_id: str) -> dict:
    path = _store_path(org_id)
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_org_file(org_id: str, data: dict) -> None:
    _STORE_DIR.mkdir(parents=True, exist_ok=True)
    path = _store_path(org_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


class SnapshotStore:
    def save(self, snapshot: MonitoringSnapshot) -> None:
        data = _load_org_file(snapshot.org_id)
        key = f"{snapshot.org_id}::{snapshot.workflow_name}"
        if key not in data:
            data[key] = []
        data[key].append(snapshot.to_dict())
        _save_org_file(snapshot.org_id, data)

    def get_latest(self, org_id: str, workflow_name: str) -> Optional[MonitoringSnapshot]:
        data = _load_org_file(org_id)
        key = f"{org_id}::{workflow_name}"
        entries = data.get(key, [])
        if not entries:
            return None
        return self._from_dict(entries[-1])

    def get_all(self, org_id: str, workflow_name: str) -> List[MonitoringSnapshot]:
        data = _load_org_file(org_id)
        key = f"{org_id}::{workflow_name}"
        return [self._from_dict(e) for e in data.get(key, [])]

    def _from_dict(self, d: dict) -> MonitoringSnapshot:
        return MonitoringSnapshot(
            snapshot_id=d["snapshot_id"],
            org_id=d["org_id"],
            workflow_name=d["workflow_name"],
            gap_labels=d["gap_labels"],
            total_weight=d["total_weight"],
            assessed_at=d["assessed_at"],
            created_at=d["created_at"],
            prior_snapshot_id=d.get("prior_snapshot_id"),
            new_gaps=d.get("new_gaps", []),
            weight_delta=d.get("weight_delta", 0.0),
            drift_detected=d.get("drift_detected", False),
        )
