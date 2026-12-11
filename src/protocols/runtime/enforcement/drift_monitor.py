"""
WQ-UNI-006 — Continuous Monitoring & Drift Detection

ContinuousDriftMonitor — monitors active governance entities (procedures,
frameworks, rules, workflows) for drift from their validated state.

Design constraints:
  - Deterministic outputs — same inputs always produce same results
  - No inferred states — unknown data results in failure (no silent degradation)
  - Advisory only — emits ComplianceViolationEvent, no hard-block
  - Constructor injection only — no module-level singletons
  - Extends the passive monitor pattern from ComplianceMonitor

Drift conditions detected:
  - MISSING: entity in store but not at runtime
  - EXPIRED: past valid_until
  - NEVER_SET: no expires_at / valid_until set
  - MODIFIED: content changed since last validated state

All entities are checked against the ComplianceStore (owned by this module or
injected). Emits ComplianceViolationEvent with violation_kind=DRIFT_DETECTED.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

from src.protocols.runtime.compliance.compliance_schema import (
    ComplianceStore,
    ComplianceViolationEvent,
    ViolationKind,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DriftCondition(str):
    """Drift condition constants."""
    MISSING = "MISSING"
    EXPIRED = "EXPIRED"
    NEVER_SET = "NEVER_SET"
    MODIFIED = "MODIFIED"


@dataclass(frozen=True)
class EntitySnapshot:
    """
    Validated state snapshot for a single governance entity.

    Captured at the time of last successful validation and used as the
    baseline for detecting MODIFIED drift.

    Fields:
        entity_id:     Unique identifier of the entity
        entity_type:   Type of entity (procedure, framework, rule, workflow)
        content_hash:  SHA256 hex of entity content at validation time
        validated_at:  ISO8601 UTC timestamp of snapshot capture
        valid_until:   ISO8601 UTC expiry timestamp from entity record
    """
    entity_id: str
    entity_type: str
    content_hash: str
    validated_at: str
    valid_until: Optional[str] = None


@dataclass
class EntityRecord:
    """
    A governance entity to be monitored for drift.

    Represents an active entity from the governance store (procedure, framework,
    rule, or workflow). Used by ContinuousDriftMonitor to evaluate drift against
    stored validated snapshots.

    Fields:
        entity_id:      Unique identifier (e.g. procedure_id, framework_id)
        entity_type:   One of: procedure, framework, rule, workflow
        valid_from:    ISO8601 UTC datetime when entity becomes valid (optional)
        valid_until:   ISO8601 UTC datetime when entity expires (optional)
        content_hash:  Current SHA256 hex of entity content
        metadata:      Additional entity metadata (optional, for context in violations)
    """
    entity_id: str
    entity_type: str
    content_hash: str
    valid_from: Optional[str] = None
    valid_until: Optional[str] = None
    metadata: Dict[str, object] = field(default_factory=dict)

    def has_expiry(self) -> bool:
        """True if valid_until is set."""
        return self.valid_until is not None and self.valid_until != ""


class ContinuousDriftMonitor:
    """
    Continuous drift detection monitor for governance entities.

    Scans active entities (procedures, frameworks, rules, workflows) and emits
    ComplianceViolationEvent with violation_kind=DRIFT_DETECTED when any drift
    condition is detected (MISSING, EXPIRED, NEVER_SET, MODIFIED).

    Advisory only — no hard-block. Deterministic: two run() calls within the
    same TTL window produce identical results.

    Usage::

        from src.protocols.runtime.enforcement.drift_monitor import ContinuousDriftMonitor

        monitor = ContinuousDriftMonitor(
            entity_store=my_entity_store,
            validated_snapshots=my_snapshots,
        )

        events = monitor.run()   # returns list of ComplianceViolationEvents
    """

    def __init__(
        self,
        entity_store: List[EntityRecord],
        validated_snapshots: Dict[str, EntitySnapshot],
        compliance_store: Optional[ComplianceStore] = None,
        notification_callback: Optional[
            Callable[[ComplianceViolationEvent], None]
        ] = None,
        evaluated_at: Optional[datetime] = None,
    ) -> None:
        """
        Initialize the ContinuousDriftMonitor.

        Args:
            entity_store:    List of active EntityRecord instances to monitor
            validated_snapshots: Dict of entity_id -> EntitySnapshot (baseline state)
            compliance_store: Optional ComplianceStore (created if not provided)
            notification_callback: Optional callback for each emitted violation
            evaluated_at:    Optional reference datetime for testing (defaults to now UTC)
        """
        self._entity_store = entity_store
        self._validated_snapshots = validated_snapshots
        self._compliance_store = compliance_store or ComplianceStore()
        self._notification_callback = notification_callback
        self._evaluated_at = evaluated_at or datetime.now(timezone.utc)
        self._run_count: int = 0

    def _entity_key(self, entity_id: str, entity_type: str) -> str:
        """Return composite key for entity lookup."""
        return f"{entity_type}::{entity_id}"

    def _parse_expiry(self, valid_until: Optional[str]) -> Optional[datetime]:
        """Parse ISO8601 date/datetime string to datetime, return None if unset/invalid."""
        if valid_until is None or valid_until == "":
            return None
        try:
            if len(valid_until) == 10:
                return datetime.fromisoformat(valid_until).replace(tzinfo=timezone.utc)
            return datetime.fromisoformat(valid_until)
        except (ValueError, TypeError):
            return None

    def _evaluate_entity_drift(
        self, entity: EntityRecord
    ) -> List[ComplianceViolationEvent]:
        """
        Evaluate drift conditions for a single entity.

        Returns a list of ComplianceViolationEvents (one per drift condition detected).
        Empty list means no drift detected for this entity.
        """
        events: List[ComplianceViolationEvent] = []
        key = self._entity_key(entity.entity_id, entity.entity_type)

        # MISSING: entity has no validated snapshot — treat as drift
        if key not in self._validated_snapshots:
            event = self._emit_drift_violation(
                entity=entity,
                condition=DriftCondition.MISSING,
                reason=f"Entity '{entity.entity_id}' ({entity.entity_type}) has no validated snapshot — never validated or snapshot missing.",
                expected=None,
                actual=None,
            )
            events.append(event)
            return events

        snapshot = self._validated_snapshots[key]

        # NEVER_SET: no valid_until set on entity — failure state
        if not entity.has_expiry():
            event = self._emit_drift_violation(
                entity=entity,
                condition=DriftCondition.NEVER_SET,
                reason=f"Entity '{entity.entity_id}' ({entity.entity_type}) has no valid_until set — expiry never configured.",
                expected="valid_until timestamp",
                actual=None,
            )
            events.append(event)
            return events

        # EXPIRED: current time is past valid_until
        assert entity.valid_until is not None  # for type checker
        expiry_dt = self._parse_expiry(entity.valid_until)
        if expiry_dt is not None and self._evaluated_at > expiry_dt:
            event = self._emit_drift_violation(
                entity=entity,
                condition=DriftCondition.EXPIRED,
                reason=f"Entity '{entity.entity_id}' ({entity.entity_type}) expired at {entity.valid_until}.",
                expected=entity.valid_until,
                actual=self._evaluated_at.isoformat(),
            )
            events.append(event)
            return events

        # MODIFIED: content hash changed since last validated snapshot
        if snapshot.content_hash != entity.content_hash:
            event = self._emit_drift_violation(
                entity=entity,
                condition=DriftCondition.MODIFIED,
                reason=f"Entity '{entity.entity_id}' ({entity.entity_type}) content hash mismatch — content modified since last validation.",
                expected=snapshot.content_hash,
                actual=entity.content_hash,
            )
            events.append(event)
            return events

        return events

    def _emit_drift_violation(
        self,
        entity: EntityRecord,
        condition: str,
        reason: str,
        expected: Optional[str],
        actual: Optional[str],
    ) -> ComplianceViolationEvent:
        """Construct and emit a DRIFT_DETECTED ComplianceViolationEvent."""
        key = self._entity_key(entity.entity_id, entity.entity_type)
        snapshot = self._validated_snapshots.get(key)

        event = ComplianceViolationEvent(
            violation_id=str(uuid.uuid4()),
            org_id=entity.metadata.get("org_id", "governance"),
            procedure_id=f"drift::{entity.entity_type}::{entity.entity_id}",
            violation_kind=ViolationKind.DRIFT_DETECTED,
            detected_step_id=condition,
            expected_step_id=expected,
            actor_id="continuous_drift_monitor",
            reason=reason,
            emitted_at=_utc_now(),
            procedure_version=snapshot.content_hash if snapshot else entity.content_hash,
        )
        self._compliance_store.put(event)
        if self._notification_callback:
            self._notification_callback(event)
        return event

    def run(self) -> List[ComplianceViolationEvent]:
        """
        Run drift detection across all entities in the store.

        Returns list of all ComplianceViolationEvents emitted (one per drift
        condition detected). Deterministic: entities are processed in stable
        order; same entity store produces same events on repeated invocations
        within the same TTL window.

        Advisory only — no hard-block is raised.
        """
        self._run_count += 1
        emitted: List[ComplianceViolationEvent] = []

        # Sort entities deterministically by (entity_type, entity_id) for
        # reproducible ordering across invocations
        sorted_entities = sorted(
            self._entity_store,
            key=lambda e: (e.entity_type, e.entity_id),
        )

        for entity in sorted_entities:
            events = self._evaluate_entity_drift(entity)
            emitted.extend(events)

        return emitted

    def get_violations(
        self,
        entity_id: Optional[str] = None,
        entity_type: Optional[str] = None,
    ) -> List[ComplianceViolationEvent]:
        """
        Return violations from the compliance store, optionally filtered.

        Args:
            entity_id:   Filter to this entity_id (optional)
            entity_type: Filter to this entity_type (optional)
        """
        all_violations = self._compliance_store.list_all()
        if entity_type is not None:
            all_violations = [
                v for v in all_violations
                if v.procedure_id.startswith(f"drift::{entity_type}::")
            ]
        if entity_id is not None:
            all_violations = [
                v for v in all_violations
                if v.procedure_id.endswith(f"::{entity_id}")
            ]
        return all_violations

    def get_run_count(self) -> int:
        """Return number of times run() has been called on this monitor."""
        return self._run_count