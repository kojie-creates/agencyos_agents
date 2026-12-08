from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


_WEIGHT_CEILING = 10.0


@dataclass
class AdherenceRecord:
    record_id: str
    org_id: str
    workflow_name: str
    gap_count: int
    total_weight: float
    adherence_score: float
    assessed_at: str

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "org_id": self.org_id,
            "workflow_name": self.workflow_name,
            "gap_count": self.gap_count,
            "total_weight": self.total_weight,
            "adherence_score": self.adherence_score,
            "assessed_at": self.assessed_at,
        }

    @staticmethod
    def create(
        org_id: str,
        workflow_name: str,
        gap_count: int,
        total_weight: float,
        assessed_at: str,
    ) -> "AdherenceRecord":
        score = round(1.0 - min(total_weight / _WEIGHT_CEILING, 1.0), 6)
        return AdherenceRecord(
            record_id=str(uuid.uuid4()),
            org_id=org_id,
            workflow_name=workflow_name,
            gap_count=gap_count,
            total_weight=total_weight,
            adherence_score=score,
            assessed_at=assessed_at,
        )
