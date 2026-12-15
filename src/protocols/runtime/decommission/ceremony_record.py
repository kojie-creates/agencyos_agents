"""
runtime/decommission/ceremony_record.py — WQ-UNI-3089.

Ceremony state machine types. No external deps — stdlib only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class CeremonyStatus(Enum):
    PENDING = "pending"
    CREDENTIALS_REVOKING = "credentials_revoking"
    ACCESS_REMOVING = "access_removing"
    MEMORY_PURGING = "memory_purging"
    AUDIT_CLOSING = "audit_closing"
    IDENTITY_DECOMMISSIONING = "identity_decommissioning"
    COMPLETED = "completed"
    FAILED = "failed"
    ROLLING_BACK = "rolling_back"


class PhaseName(Enum):
    CREDENTIALS = "credentials"
    ACCESS = "access"
    MEMORY = "memory"
    AUDIT = "audit"
    IDENTITY = "identity"


PHASE_ORDER: list[PhaseName] = [
    PhaseName.CREDENTIALS,
    PhaseName.ACCESS,
    PhaseName.MEMORY,
    PhaseName.AUDIT,
    PhaseName.IDENTITY,
]

CEREMONY_PHASE_MAP: dict[CeremonyStatus, PhaseName | None] = {
    CeremonyStatus.CREDENTIALS_REVOKING: PhaseName.CREDENTIALS,
    CeremonyStatus.ACCESS_REMOVING: PhaseName.ACCESS,
    CeremonyStatus.MEMORY_PURGING: PhaseName.MEMORY,
    CeremonyStatus.AUDIT_CLOSING: PhaseName.AUDIT,
    CeremonyStatus.IDENTITY_DECOMMISSIONING: PhaseName.IDENTITY,
}


@dataclass(frozen=True)
class PhaseResult:
    phase: PhaseName
    success: bool
    details: str = ""
    store_statuses: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class CeremonyRecord:
    ceremony_id: str
    agent_id: str
    status: CeremonyStatus
    phases: dict[PhaseName, PhaseResult]
    created_at: str
    completed_at: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "ceremony_id": self.ceremony_id,
            "agent_id": self.agent_id,
            "status": self.status.value,
            "phases": {
                p.value: {
                    "phase": r.phase.value,
                    "success": r.success,
                    "details": r.details,
                    "store_statuses": dict(r.store_statuses),
                }
                for p, r in self.phases.items()
            },
            "created_at": self.created_at,
            "completed_at": self.completed_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> CeremonyRecord:
        return cls(
            ceremony_id=d["ceremony_id"],
            agent_id=d["agent_id"],
            status=CeremonyStatus(d["status"]),
            phases={
                PhaseName(p): PhaseResult(
                    phase=PhaseName(ph["phase"]),
                    success=ph["success"],
                    details=ph.get("details", ""),
                    store_statuses=ph.get("store_statuses", {}),
                )
                for p, ph in d.get("phases", {}).items()
            },
            created_at=d["created_at"],
            completed_at=d.get("completed_at"),
        )
