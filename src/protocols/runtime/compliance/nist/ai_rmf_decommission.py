"""
WQ-UNI-3459 — NIST AI RMF Decommission (Govern §1.7 + Manage §2.4).

Provides:
- DecommissionPlan / OrphanedSystemRecord frozen dataclasses
- SunsetRecommendation enum
- OrphanedSystemDetector (threshold-based)
- DecommissionAttestationBridge (KillSwitchEvent -> ManageRecord, no kill_switch mutation)
- DecommissionViolationEmitter (UCL-049 advisory violations)

UCL control: UCL-049
EVF instrument: nist-ai-rmf-decommission-v1
Regulatory basis: NIST AI RMF (2023), Govern §1.7 (decommission policy);
                  Manage §2.4 (kill-switch / shutdown attestation surface).
"""

from __future__ import annotations

import enum
import math
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Iterable, List, Optional

from src.protocols.runtime.governance.kill_switch import KillSwitchEvent
from src.protocols.runtime.compliance.nist.ai_rmf_manage import (
    AIRMFSManageEngine,
    ManageElement,
    ManageRecord,
)

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover - optional import fallback (mirrors govern/manage)
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


FRAMEWORK_ID = "NIST-AI-RMF"
UCL_CONTROL = "UCL-049"


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class SunsetRecommendation(str, enum.Enum):
    KEEP_ACTIVE = "keep_active"
    FLAG_FOR_REVIEW = "flag_for_review"
    IMMEDIATE_DECOMMISSION = "immediate_decommission"


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DecommissionPlan:
    system_id: str
    planned_sunset_date: datetime
    data_retention_policy: str
    downstream_dependency_inventory: tuple[str, ...]
    rollback_plan: str
    successor_system_id: Optional[str]
    approval_chain: tuple[str, ...]
    created_at: datetime
    created_by: str

    def __post_init__(self) -> None:
        if not self.system_id or not self.system_id.strip():
            raise ValueError("system_id must be non-empty")
        if not self.data_retention_policy or not self.data_retention_policy.strip():
            raise ValueError("data_retention_policy must be non-empty")
        if not self.rollback_plan or not self.rollback_plan.strip():
            raise ValueError("rollback_plan must be non-empty")
        if not self.created_by or not self.created_by.strip():
            raise ValueError("created_by must be non-empty")
        if self.planned_sunset_date.tzinfo is None:
            raise ValueError("planned_sunset_date must be tz-aware UTC")
        if self.created_at.tzinfo is None:
            raise ValueError("created_at must be tz-aware UTC")
        if len(self.approval_chain) < 1:
            raise ValueError("approval_chain must have at least one approver")

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "planned_sunset_date": self.planned_sunset_date.isoformat(),
            "data_retention_policy": self.data_retention_policy,
            "downstream_dependency_inventory": list(
                self.downstream_dependency_inventory
            ),
            "rollback_plan": self.rollback_plan,
            "successor_system_id": self.successor_system_id,
            "approval_chain": list(self.approval_chain),
            "created_at": self.created_at.isoformat(),
            "created_by": self.created_by,
        }


@dataclass(frozen=True)
class OrphanedSystemRecord:
    system_id: str
    last_activity_at: datetime
    days_idle: int
    has_active_dependents: bool
    recommendation: SunsetRecommendation

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "last_activity_at": self.last_activity_at.isoformat(),
            "days_idle": self.days_idle,
            "has_active_dependents": self.has_active_dependents,
            "recommendation": self.recommendation.value,
        }


# ---------------------------------------------------------------------------
# Detector
# ---------------------------------------------------------------------------


def _default_clock() -> datetime:
    return datetime.now(timezone.utc)


class OrphanedSystemDetector:
    """Stateless detector that classifies inventory entries by idle-time thresholds."""

    def __init__(
        self,
        clock: Callable[[], datetime] = _default_clock,
    ) -> None:
        self._clock = clock

    def scan(self, inventory: Iterable[dict]) -> list[OrphanedSystemRecord]:
        now_utc = self._clock()
        results: list[OrphanedSystemRecord] = []
        for entry in inventory:
            system_id: str = entry["system_id"]
            last_activity_at: datetime = entry["last_activity_at"]
            has_active_dependents: bool = entry["has_active_dependents"]
            delta_seconds = (now_utc - last_activity_at).total_seconds()
            days_idle = max(0, math.floor(delta_seconds / 86400))
            recommendation = _classify(days_idle, has_active_dependents)
            results.append(
                OrphanedSystemRecord(
                    system_id=system_id,
                    last_activity_at=last_activity_at,
                    days_idle=days_idle,
                    has_active_dependents=has_active_dependents,
                    recommendation=recommendation,
                )
            )
        return results


def _classify(days_idle: int, has_active_dependents: bool) -> SunsetRecommendation:
    if days_idle > 365 and not has_active_dependents:
        return SunsetRecommendation.IMMEDIATE_DECOMMISSION
    if days_idle > 180:
        return SunsetRecommendation.FLAG_FOR_REVIEW
    return SunsetRecommendation.KEEP_ACTIVE


# ---------------------------------------------------------------------------
# Kill-switch attestation bridge
# ---------------------------------------------------------------------------


class DecommissionAttestationBridge:
    """Bridges a KillSwitchEvent to a NIST AI RMF Mn2.4 ManageRecord.

    Pull model: the bridge OBSERVES events handed to it by callers. It never
    reaches into KillSwitchStore. Authority order preserved:
    KillSwitchStore owns kill-switch state; the bridge owns NIST attestation.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def record_attestation(
        self,
        *,
        kill_switch_event: KillSwitchEvent,
        manage_engine: AIRMFSManageEngine,
        article_ref: str = "NIST AI RMF Mn2.4",
    ) -> ManageRecord:
        description = (
            f"Kill-switch {kill_switch_event.action} on scope="
            f"{kill_switch_event.scope} by {kill_switch_event.actor_id} "
            f"at {kill_switch_event.timestamp}: {kill_switch_event.reason}"
        )
        record = ManageRecord(
            element=ManageElement.MANAGE_2_2,
            description=description,
            provided=True,
            article_ref=article_ref,
        )
        with self._lock:
            manage_engine.add_record(record)
        return record


# ---------------------------------------------------------------------------
# Violation emitter
# ---------------------------------------------------------------------------


class DecommissionViolationEmitter:
    """Emits UCL-049 ControlViolationRecords for two decommission gaps."""

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
        clock: Callable[[], datetime] = _default_clock,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine
        self._clock = clock

    def evaluate(
        self,
        *,
        orphans: list[OrphanedSystemRecord],
        plans: dict[str, DecommissionPlan],
    ) -> list["ControlViolationRecord"]:
        if self._control_writer is None:
            return []

        emitted: list[ControlViolationRecord] = []
        now_utc = self._clock()
        detected_at = now_utc.isoformat()

        # Path A: flagged orphan without a registered plan
        for orphan in orphans:
            if orphan.recommendation in (
                SunsetRecommendation.FLAG_FOR_REVIEW,
                SunsetRecommendation.IMMEDIATE_DECOMMISSION,
            ) and orphan.system_id not in plans:
                emitted.append(
                    self._emit(
                        actor_id=orphan.system_id,
                        rule_id="nist-rmf-decommission-orphaned-no-plan",
                        detected_at=detected_at,
                    )
                )

        # Path B: planned sunset overdue AND system still active in inventory
        active_system_ids = {o.system_id for o in orphans}
        for system_id, plan in plans.items():
            if (
                plan.planned_sunset_date < now_utc
                and system_id in active_system_ids
            ):
                emitted.append(
                    self._emit(
                        actor_id=system_id,
                        rule_id="nist-rmf-decommission-sunset-overdue",
                        detected_at=detected_at,
                    )
                )

        return emitted

    def _emit(
        self,
        *,
        actor_id: str,
        rule_id: str,
        detected_at: str,
    ) -> "ControlViolationRecord":
        record = ControlViolationRecord(
            control_id=UCL_CONTROL,
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="nist_rmf_decommission_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "role_descriptions.md: Engineering §Owns — implementation; "
                "Decommission emitter emission"
            ),
        )
        trace_id = f"decommission-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)
        return record
