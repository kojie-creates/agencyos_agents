"""RegulatoryLandscapeMonitor — internal framework registry change detection.

WQ-UNI-3237 (MOCK-BR-004). REQ IDs: 011, 012

Tracks changes to the ``FRAMEWORK_REGISTRY`` by comparing current state
against stored snapshots.  When a framework is added/removed or a requirement
is added/removed/changed, emits a ``LandscapeChangeEvent`` with the set of
affected controls.

This monitor only detects changes to the *internal representation* of
regulatory frameworks.  External regulatory text parsing is a separate
problem (future MOCK-BR).
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class LandscapeChangeType(str, Enum):
    """Category of regulatory landscape change detected."""

    FRAMEWORK_ADDED = "framework_added"
    FRAMEWORK_REMOVED = "framework_removed"
    REQUIREMENT_ADDED = "requirement_added"
    REQUIREMENT_REMOVED = "requirement_removed"
    REQUIREMENT_CHANGED = "requirement_changed"


@dataclass(frozen=True)
class LandscapeChangeEvent:
    """Record of a detected regulatory landscape change.

    Fields
    ------
    event_id:
        Unique UUID string for this event.
    framework_id:
        The affected framework identifier (e.g. "SOC2_TSC").
    change_type:
        Category of change.
    detail:
        Human-readable description (e.g. "New requirement 'CC1.3' added").
    affected_controls:
        List of control_ids that are potentially impacted.
    detected_at:
        ISO8601 UTC timestamp.
    """

    event_id: str
    framework_id: str
    change_type: LandscapeChangeType
    detail: str
    affected_controls: list[str]
    detected_at: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict."""
        return {
            "event_id": self.event_id,
            "framework_id": self.framework_id,
            "change_type": self.change_type.value,
            "detail": self.detail,
            "affected_controls": self.affected_controls,
            "detected_at": self.detected_at,
        }


class RegulatoryLandscapeMonitor:
    """Monitors the internal framework registry for structural changes.

    Parameters
    ----------
    store:
        ControlInventoryStore instance for resolving affected controls.
    framework_registry:
        The current ``FRAMEWORK_REGISTRY`` dict mapping framework_id to
        ``list[FrameworkRequirement]``.
    snapshot_store:
        RiskSnapshotStore for persisting and retrieving registry snapshots.
    """

    def __init__(
        self,
        store: Any,
        framework_registry: dict[str, Any],
        snapshot_store: Any,
    ) -> None:
        self._store = store
        self._framework_registry = framework_registry
        self._snapshot_store = snapshot_store

    def check_for_changes(self) -> list[LandscapeChangeEvent]:
        """Compare current registry against the stored snapshot.

        Detects:
          - Entire frameworks added or removed
          - Individual requirements added or removed within a framework
          - Requirement metadata changed (artifact_kinds, staleness_days)

        After comparison, the snapshot is automatically advanced to the
        current registry state so that subsequent calls only detect new
        changes.

        Returns
        -------
        list[LandscapeChangeEvent]
            One event per detected change.  Empty list if no changes found
            or no snapshot exists.
        """
        snapshot = self._snapshot_store.get_registry_snapshot()
        if snapshot is None:
            return []  # No baseline snapshot yet

        events: list[LandscapeChangeEvent] = []
        now = datetime.now(timezone.utc).isoformat()

        # Build current framework ID -> requirement IDs map
        current_fw_reqs: dict[str, list[dict[str, Any]]] = {}
        for fw_id, reqs in self._framework_registry.items():
            current_fw_reqs[fw_id] = [
                {"req_id": r.req_id, "artifact_kinds": list(r.artifact_kinds), "staleness_days": r.staleness_days}
                if hasattr(r, "req_id")
                else {"req_id": r.get("req_id", ""), "artifact_kinds": r.get("artifact_kinds", []),
                      "staleness_days": r.get("staleness_days", 90)}
                for r in reqs
            ]

        # Snapshot is stored as a dict mapping framework_id -> list[req dicts]
        # Normalise snapshot to the same format
        previous_fw_reqs: dict[str, list[dict[str, Any]]] = {}
        for fw_id, reqs in snapshot.items():
            if isinstance(reqs, list):
                previous_fw_reqs[fw_id] = [
                    {"req_id": r.get("req_id", r) if isinstance(r, dict) else r,
                     "artifact_kinds": r.get("artifact_kinds", []) if isinstance(r, dict) else [],
                     "staleness_days": r.get("staleness_days", 90) if isinstance(r, dict) else 90}
                    for r in reqs
                ]
            else:
                previous_fw_reqs[fw_id] = []

        current_fw_ids = set(current_fw_reqs.keys())
        previous_fw_ids = set(previous_fw_reqs.keys())

        # Detect frameworks added
        for fw_id in current_fw_ids - previous_fw_ids:
            affected = self._find_affected_controls(fw_id)
            events.append(LandscapeChangeEvent(
                event_id=str(uuid.uuid4()),
                framework_id=fw_id,
                change_type=LandscapeChangeType.FRAMEWORK_ADDED,
                detail=f"New framework '{fw_id}' registered with {len(current_fw_reqs[fw_id])} requirement(s)",
                affected_controls=affected,
                detected_at=now,
            ))

        # Detect frameworks removed
        for fw_id in previous_fw_ids - current_fw_ids:
            affected = self._find_affected_controls(fw_id)
            events.append(LandscapeChangeEvent(
                event_id=str(uuid.uuid4()),
                framework_id=fw_id,
                change_type=LandscapeChangeType.FRAMEWORK_REMOVED,
                detail=f"Framework '{fw_id}' removed from registry",
                affected_controls=affected,
                detected_at=now,
            ))

        # Detect requirement-level changes within existing frameworks
        for fw_id in current_fw_ids & previous_fw_ids:
            current_reqs = {r["req_id"]: r for r in current_fw_reqs[fw_id]}
            previous_reqs = {r["req_id"]: r for r in previous_fw_reqs[fw_id]}

            curr_req_ids = set(current_reqs.keys())
            prev_req_ids = set(previous_reqs.keys())

            # Requirements added
            for req_id in curr_req_ids - prev_req_ids:
                affected = self._find_affected_controls(fw_id)
                events.append(LandscapeChangeEvent(
                    event_id=str(uuid.uuid4()),
                    framework_id=fw_id,
                    change_type=LandscapeChangeType.REQUIREMENT_ADDED,
                    detail=f"New requirement '{req_id}' added to '{fw_id}'",
                    affected_controls=affected,
                    detected_at=now,
                ))

            # Requirements removed
            for req_id in prev_req_ids - curr_req_ids:
                affected = self._find_affected_controls(fw_id)
                events.append(LandscapeChangeEvent(
                    event_id=str(uuid.uuid4()),
                    framework_id=fw_id,
                    change_type=LandscapeChangeType.REQUIREMENT_REMOVED,
                    detail=f"Requirement '{req_id}' removed from '{fw_id}'",
                    affected_controls=affected,
                    detected_at=now,
                ))

            # Requirements changed (metadata difference)
            for req_id in curr_req_ids & prev_req_ids:
                curr_r = current_reqs[req_id]
                prev_r = previous_reqs[req_id]
                if (curr_r.get("artifact_kinds") != prev_r.get("artifact_kinds")
                        or curr_r.get("staleness_days") != prev_r.get("staleness_days")):
                    affected = self._find_affected_controls(fw_id)
                    events.append(LandscapeChangeEvent(
                        event_id=str(uuid.uuid4()),
                        framework_id=fw_id,
                        change_type=LandscapeChangeType.REQUIREMENT_CHANGED,
                        detail=f"Requirement '{req_id}' in '{fw_id}' changed (artifact kinds or staleness)",
                        affected_controls=affected,
                        detected_at=now,
                    ))

        # Auto-advance baseline so subsequent calls only detect new changes
        self.snapshot_registry()

        return events

    def snapshot_registry(self) -> None:
        """Store the current registry state for future comparison.

        Should be called once at startup to establish the baseline.
        """
        registry: dict[str, list[dict[str, Any]]] = {}
        for fw_id, reqs in self._framework_registry.items():
            registry[fw_id] = [
                {"req_id": r.req_id, "artifact_kinds": list(r.artifact_kinds), "staleness_days": r.staleness_days}
                if hasattr(r, "req_id")
                else {"req_id": r.get("req_id", ""), "artifact_kinds": r.get("artifact_kinds", []),
                      "staleness_days": r.get("staleness_days", 90)}
                for r in reqs
            ]
        self._snapshot_store.save_registry_snapshot(registry)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _find_affected_controls(self, framework_id: str) -> list[str]:
        """Find control_ids that reference *framework_id*."""
        affected: list[str] = []
        try:
            for entry in self._store.list_all():
                fw_refs = getattr(entry, "framework_refs", None) or []
                if framework_id in fw_refs:
                    affected.append(entry.control_id)
        except Exception:
            logger.warning("Failed to find affected controls for %s", framework_id, exc_info=True)
            return []
        return affected
