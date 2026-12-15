"""
SnapshotCapturer — WQ-267.

Reads live state from the rule version store, assembles a ``SystemStateSnapshot``,
writes a ``state_snapshot`` event to the event log (fire-and-forget), and returns
the snapshot to the caller.

Hard constraints (must not be violated by Engineering):
  1. Do NOT modify ``ImmutableEventLog`` or ``CausalTraceRecord``.
  2. Constructor injection only — no module-level singletons.
  3. ``snapshot_id`` is UUID4 (uuid.uuid4()).
  4. Event log writes are fire-and-forget: exceptions must be caught and swallowed;
     the snapshot must always be returned to the caller regardless of log status.
  5. ``policy_store`` is optional.  When None, ``policy_versions`` in the
     snapshot is an empty dict — do not raise.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from .schema import RuleVersionEntry, SnapshotKind, SystemStateSnapshot


class SnapshotCapturer:
    """
    Assembles and stores a ``SystemStateSnapshot`` at the moment of capture.

    Constructor args:
        version_store:  An instance of
                        ``runtime.rule_engine.version_store.RuleVersionStore``.
                        Used to enumerate all known rule IDs and call
                        ``get_current_version()`` on each.  Must not be None.
        event_log:      An instance of
                        ``runtime.state.immutable_event_log.ImmutableEventLog``.
                        Used to append the ``state_snapshot`` event.  Must not
                        be None.
        snapshot_store: An instance of ``InMemorySnapshotStore`` (or compatible
                        store implementing put/get/get_by_decision/list_all).
                        The capturer calls ``put()`` after building the snapshot.
                        Must not be None.
        policy_store:   Optional.  When provided, must expose a
                        ``get_all_active_versions() -> dict[str, str]`` method
                        returning a mapping of policy_id -> version string.
                        When None, ``policy_versions`` in the snapshot is {}.

    Usage::

        capturer = SnapshotCapturer(
            version_store=version_store,
            event_log=event_log,
            snapshot_store=snapshot_store,
        )
        snapshot = capturer.capture(
            kind=SnapshotKind.decision_point,
            decision_id="dec-abc123",
        )
    """

    def __init__(
        self,
        version_store: Any,
        event_log: Any,
        snapshot_store: Any,
        policy_store: Optional[Any] = None,
    ) -> None:
        self._version_store = version_store
        self._event_log = event_log
        self._snapshot_store = snapshot_store
        self._policy_store = policy_store

    def capture(
        self,
        kind: SnapshotKind,
        decision_id: Optional[str] = None,
        extra_metadata: Optional[dict] = None,
    ) -> SystemStateSnapshot:
        """
        Capture the current system state and return an immutable snapshot.
        """
        if kind == SnapshotKind.decision_point and decision_id is None:
            raise ValueError(
                "decision_id must be set when kind == SnapshotKind.decision_point"
            )

        # 1. Generate UUID4 snapshot_id.
        snapshot_id = str(uuid.uuid4())

        # 2. Collect ACTIVE rule versions.
        rule_ids = self._version_store.list_rule_ids()
        rule_versions: tuple[RuleVersionEntry, ...] = tuple(
            RuleVersionEntry(rule_id=rule_id, version=entry.version)
            for rule_id in rule_ids
            for entry in [self._version_store.get_current_version(rule_id)]
            if entry is not None
        )

        # 3. Collect policy versions if policy_store is wired.
        if self._policy_store is not None:
            policy_versions: dict[str, str] = self._policy_store.get_all_active_versions()
        else:
            policy_versions = {}

        # 4. Build environment_metadata.
        environment_metadata: dict = dict(extra_metadata) if extra_metadata else {}

        # 5. Construct frozen snapshot.
        captured_at = datetime.now(timezone.utc).isoformat()
        snapshot = SystemStateSnapshot(
            snapshot_id=snapshot_id,
            kind=kind,
            decision_id=decision_id,
            rule_versions=rule_versions,
            policy_versions=policy_versions,
            environment_metadata=environment_metadata,
            captured_at=captured_at,
        )

        # 6. Persist to store — exceptions propagate.
        self._snapshot_store.put(snapshot)

        # 7. Write event log entry — fire-and-forget.
        try:
            self._event_log.append_event(
                trace_id="snapshot",
                turn_number=0,
                sequence=0,
                event_type="state_snapshot",
                payload={
                    "snapshot_id": snapshot_id,
                    "kind": kind.value,
                    "decision_id": decision_id,
                    "captured_at": captured_at,
                },
                region="",
                jurisdiction="",
                ai_system_id="obexgate",
            )
        except Exception:
            pass

        # 8. Return snapshot.
        return snapshot
