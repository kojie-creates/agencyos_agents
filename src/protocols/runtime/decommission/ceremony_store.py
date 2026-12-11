"""
runtime/decommission/ceremony_store.py — WQ-UNI-3089.

JSONL persistence for CeremonyRecords. Append-only, never rewrites.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.protocols.runtime.decommission.ceremony_record import (
    CEREMONY_PHASE_MAP,
    PHASE_ORDER,
    CeremonyRecord,
    CeremonyStatus,
    PhaseName,
    PhaseResult,
)

DEFAULT_STORE_PATH = "runtime_state/decommission/ceremonies.jsonl"


class CeremonyStore:
    """Append-only JSONL store for ceremony records."""

    def __init__(self, path: str | Path = DEFAULT_STORE_PATH) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def create(self, agent_id: str) -> CeremonyRecord:
        now = datetime.now(timezone.utc).isoformat()
        record = CeremonyRecord(
            ceremony_id=f"sunset-{uuid.uuid4().hex[:12]}",
            agent_id=agent_id,
            status=CeremonyStatus.PENDING,
            phases={},
            created_at=now,
        )
        self._append(record)
        return record

    def update_status(
        self, ceremony_id: str, status: CeremonyStatus
    ) -> CeremonyRecord | None:
        existing = self._load(ceremony_id)
        if existing is None:
            return None
        now = (
            datetime.now(timezone.utc).isoformat()
            if status == CeremonyStatus.COMPLETED
            else None
        )
        phase = CEREMONY_PHASE_MAP.get(status)
        phases = dict(existing.phases)
        if phase and phase not in phases:
            phases[phase] = PhaseResult(
                phase=phase, success=True, details="completed"
            )
        updated = CeremonyRecord(
            ceremony_id=existing.ceremony_id,
            agent_id=existing.agent_id,
            status=status,
            phases=phases,
            created_at=existing.created_at,
            completed_at=now or existing.completed_at,
        )
        self._append(updated)
        return updated

    def record_phase_failure(
        self,
        ceremony_id: str,
        phase: PhaseName,
        details: str = "",
        store_statuses: dict[str, str] | None = None,
    ) -> CeremonyRecord | None:
        existing = self._load(ceremony_id)
        if existing is None:
            return None
        phases = dict(existing.phases)
        phases[phase] = PhaseResult(
            phase=phase,
            success=False,
            details=details,
            store_statuses=store_statuses or {},
        )
        updated = CeremonyRecord(
            ceremony_id=existing.ceremony_id,
            agent_id=existing.agent_id,
            status=CeremonyStatus.FAILED,
            phases=phases,
            created_at=existing.created_at,
            completed_at=existing.completed_at,
        )
        self._append(updated)
        return updated

    def record_phase_result(
        self,
        ceremony_id: str,
        phase: PhaseName,
        result: PhaseResult,
    ) -> CeremonyRecord | None:
        existing = self._load(ceremony_id)
        if existing is None:
            return None
        phases = dict(existing.phases)
        phases[phase] = result
        next_status = _next_status(phase, result.success)
        updated = CeremonyRecord(
            ceremony_id=existing.ceremony_id,
            agent_id=existing.agent_id,
            status=next_status,
            phases=phases,
            created_at=existing.created_at,
            completed_at=(
                datetime.now(timezone.utc).isoformat()
                if next_status == CeremonyStatus.COMPLETED
                else existing.completed_at
            ),
        )
        self._append(updated)
        return updated

    def get(self, ceremony_id: str) -> CeremonyRecord | None:
        return self._load(ceremony_id)

    def list_by_agent(self, agent_id: str) -> list[CeremonyRecord]:
        records = self._load_all()
        return [r for r in records if r.agent_id == agent_id]

    def _append(self, record: CeremonyRecord) -> None:
        line = json.dumps(record.to_dict(), sort_keys=True)
        with open(self._path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def _load(self, ceremony_id: str) -> CeremonyRecord | None:
        records = self._load_all()
        matched = [r for r in records if r.ceremony_id == ceremony_id]
        if not matched:
            return None
        return matched[-1]

    def _load_all(self) -> list[CeremonyRecord]:
        if not self._path.exists():
            return []
        records: list[CeremonyRecord] = []
        with open(self._path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(CeremonyRecord.from_dict(json.loads(line)))
                except (json.JSONDecodeError, KeyError):
                    continue
        return records


def _next_status(phase: PhaseName, success: bool) -> CeremonyStatus:
    if not success:
        return CeremonyStatus.FAILED
    idx = PHASE_ORDER.index(phase)
    if idx + 1 >= len(PHASE_ORDER):
        return CeremonyStatus.COMPLETED
    next_phase = PHASE_ORDER[idx + 1]
    reverse_map = {v: k for k, v in CEREMONY_PHASE_MAP.items()}
    return reverse_map.get(next_phase, CeremonyStatus.PENDING)
