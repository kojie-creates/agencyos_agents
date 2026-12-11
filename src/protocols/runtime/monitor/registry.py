"""MonitorRegistry — inventory + verification history + auditor export.

WQ-UNI-3376 AC:
- Cover at least six monitor target categories.
- Independent auditor export includes monitor verification status.
- Failed verification routes to degraded coverage (separation of
  observation from adjudication — registry only stores observations;
  adjudication lives in :mod:`runtime.monitor.policy`).
- No actor self-certifies their own monitor unless dual role is
  explicit and authorized (Witness Tetrad §4).

WQ-UNI-3408: optional SQLite persistence. When ``db_path`` is provided,
monitor inventory and verification history are durably stored and
reloaded on init. When omitted, the registry is in-memory only.

WQ-UNI-3409: per-monitor freshness window. When ``freshness_window`` is
configured, :meth:`evaluate_freshness` auto-stales monitors whose latest
verification is older than the window, distinguishing clock-stale from
verifier-observed-stale.

WQ-UNI-3411: saturation backpressure. When ``backpressure`` is configured,
recording a saturated verification triggers a :class:`SaturationEvent`
with the resolved policy. Events and drop counters surface in the
auditor export.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Iterable, Iterator, Optional

from src.protocols.runtime.monitor.backpressure import (
    BackpressureConfig,
    BackpressurePolicy,
    SaturationEvent,
)
from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult

_SCHEMA_PATH = Path(__file__).with_name("schema.sql")


class MonitorTarget(str, Enum):
    """Six monitor target categories per 3376 AC."""

    monitor = "monitor"
    claim_gate = "claim_gate"
    evidence_validator = "evidence_validator"
    reviewer_check = "reviewer_check"
    auditor_export = "auditor_export"
    admin_override = "admin_override"


class MonitorRegistryError(RuntimeError):
    """Base class for registry errors."""


class UnknownMonitorError(MonitorRegistryError):
    """Raised when verifying or querying a monitor id not registered."""


class SelfCertificationError(MonitorRegistryError):
    """Raised when an actor attempts to verify their own monitor without
    explicit dual-role authorization (Witness Tetrad §4)."""


@dataclass
class _MonitorEntry:
    monitor_id: str
    target: MonitorTarget
    owner: str
    dual_role_authorized: bool = False
    history: list[VerificationResult] = field(default_factory=list)


@dataclass
class FreshnessWindow:
    """Per-monitor freshness policy (WQ-UNI-3409).

    Resolution order: ``per_monitor[monitor_id]`` → ``per_target[target]``
    → ``default``.  When a window is ``None`` for a given monitor, freshness
    is not enforced (the monitor never auto-stales).
    """

    default: timedelta | None = timedelta(hours=1)
    per_target: dict[MonitorTarget, timedelta | None] = field(default_factory=dict)
    per_monitor: dict[str, timedelta | None] = field(default_factory=dict)

    def window_for(self, monitor_id: str, target: MonitorTarget) -> timedelta | None:
        """Resolve effective freshness window for a monitor."""
        if monitor_id in self.per_monitor:
            return self.per_monitor[monitor_id]
        if target in self.per_target:
            return self.per_target[target]
        return self.default


class MonitorRegistry:
    """Monitor inventory + verification history with optional SQLite persistence.

    When ``db_path`` is provided (WQ-UNI-3408), monitor inventory and
    verification history are durably stored in SQLite and reloaded on init.
    When omitted, the registry is in-memory only (backward compatible).

    The registry deliberately does not adjudicate adequacy — callers consume
    :meth:`status_for` and pass through
    :func:`runtime.monitor.policy.assured_verdict_allowed` for the gate.
    """

    def __init__(
        self,
        *,
        db_path: Path | str | None = None,
        freshness_window: FreshnessWindow | None = None,
        backpressure: BackpressureConfig | None = None,
    ) -> None:
        self._monitors: dict[str, _MonitorEntry] = {}
        self._conn: sqlite3.Connection | None = None
        self.freshness_window = freshness_window
        self.backpressure = backpressure
        self._saturation_events: list[SaturationEvent] = []
        self._saturation_sequences: dict[str, int] = {}
        self._drop_counters: dict[str, int] = {}
        if db_path is not None:
            self._db_path = Path(db_path)
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(
                str(self._db_path),
                isolation_level=None,
                check_same_thread=False,
            )
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.execute("PRAGMA busy_timeout = 5000")
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._init_schema()
            self._init_from_store()

    def _init_schema(self) -> None:
        ddl = _SCHEMA_PATH.read_text(encoding="utf-8")
        self._conn.executescript(ddl)  # type: ignore[union-attr]

    def _init_from_store(self) -> None:
        """Load persisted monitors and verification history into memory."""
        rows = self._conn.execute(  # type: ignore[union-attr]
            "SELECT monitor_id, target, owner, dual_role_authorized "
            "FROM monitor_inventory"
        ).fetchall()
        for row in rows:
            self._monitors[row["monitor_id"]] = _MonitorEntry(
                monitor_id=row["monitor_id"],
                target=MonitorTarget(row["target"]),
                owner=row["owner"],
                dual_role_authorized=bool(row["dual_role_authorized"]),
            )
        vrows = self._conn.execute(  # type: ignore[union-attr]
            "SELECT monitor_id, target, status, observed_at, evidence, notes "
            "FROM verification_history ORDER BY id"
        ).fetchall()
        for vrow in vrows:
            entry = self._monitors.get(vrow["monitor_id"])
            if entry is not None:
                entry.history.append(
                    VerificationResult(
                        monitor_id=vrow["monitor_id"],
                        target=MonitorTarget(vrow["target"]),
                        status=AssuranceStatus(vrow["status"]),
                        observed_at=vrow["observed_at"],
                        evidence=json.loads(vrow["evidence"]) if vrow["evidence"] else {},
                        notes=vrow["notes"],
                    )
                )

    @property
    def is_persisted(self) -> bool:
        return self._conn is not None

    # ----------------------------------------------------------------- register
    def register(
        self,
        *,
        monitor_id: str,
        target: MonitorTarget,
        owner: str,
        dual_role_authorized: bool = False,
    ) -> None:
        """Register a new monitor. Re-register updates owner + authorization."""
        if not monitor_id:
            raise ValueError("monitor_id must be non-empty")
        if not owner:
            raise ValueError("owner must be non-empty")
        existing = self._monitors.get(monitor_id)
        if existing is None:
            self._monitors[monitor_id] = _MonitorEntry(
                monitor_id=monitor_id,
                target=target,
                owner=owner,
                dual_role_authorized=dual_role_authorized,
            )
        else:
            existing.owner = owner
            existing.dual_role_authorized = dual_role_authorized
            existing.target = target
        if self._conn is not None:
            self._persist_register(monitor_id, target, owner, dual_role_authorized)

    def _persist_register(
        self,
        monitor_id: str,
        target: MonitorTarget,
        owner: str,
        dual_role_authorized: bool,
    ) -> None:
        self._conn.execute(  # type: ignore[union-attr]
            "INSERT OR REPLACE INTO monitor_inventory "
            "(monitor_id, target, owner, dual_role_authorized, registered_at) "
            "VALUES (?, ?, ?, ?, datetime('now'))",
            (monitor_id, target.value, owner, 1 if dual_role_authorized else 0),
        )

    def list_monitors(self) -> list[dict]:
        return [
            {
                "monitor_id": e.monitor_id,
                "target": e.target.value,
                "owner": e.owner,
                "dual_role_authorized": e.dual_role_authorized,
            }
            for e in self._monitors.values()
        ]

    # --------------------------------------------------------------- verify
    def record_verification(
        self,
        result: VerificationResult,
        *,
        verifier: str,
    ) -> None:
        """Append a verification result for a registered monitor.

        ``verifier`` is the actor performing the second-order check.
        Self-certification (verifier == owner) is rejected unless the
        monitor was registered with ``dual_role_authorized=True``.
        """
        entry = self._monitors.get(result.monitor_id)
        if entry is None:
            raise UnknownMonitorError(
                f"monitor {result.monitor_id!r} not registered"
            )
        if result.target is not entry.target:
            raise MonitorRegistryError(
                f"target mismatch for {result.monitor_id!r}: "
                f"registered as {entry.target.value!r}, "
                f"verification reports {result.target.value!r}"
            )
        if verifier == entry.owner and not entry.dual_role_authorized:
            raise SelfCertificationError(
                f"actor {verifier!r} cannot self-certify monitor "
                f"{result.monitor_id!r}; dual_role_authorized=False"
            )
        entry.history.append(result)
        if self._conn is not None:
            self._persist_verification(result, verifier)
        if result.status is AssuranceStatus.saturated:
            self._record_saturation_event(result, entry.target)
        else:
            self._saturation_sequences.pop(result.monitor_id, None)

    def _persist_verification(
        self,
        result: VerificationResult,
        verifier: str,
    ) -> None:
        self._conn.execute(  # type: ignore[union-attr]
            "INSERT INTO verification_history "
            "(monitor_id, target, status, observed_at, evidence, notes, verifier, recorded_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))",
            (
                result.monitor_id,
                result.target.value,
                result.status.value,
                result.observed_at,
                json.dumps(dict(result.evidence), sort_keys=True),
                result.notes,
                verifier,
            ),
        )

    # ---------------------------------------------------------------- status
    def latest(self, monitor_id: str) -> Optional[VerificationResult]:
        entry = self._monitors.get(monitor_id)
        if entry is None:
            raise UnknownMonitorError(f"monitor {monitor_id!r} not registered")
        return entry.history[-1] if entry.history else None

    def status_for(self, monitor_id: str) -> AssuranceStatus:
        """Return ``unknown`` when no verification recorded, else latest status."""
        latest = self.latest(monitor_id)
        return latest.status if latest is not None else AssuranceStatus.unknown

    def evaluate_freshness(
        self,
        now: datetime | None = None,
    ) -> dict[str, AssuranceStatus]:
        """Return monitors auto-staled by clock (WQ-UNI-3409).

        Only flags monitors whose latest recorded status is ``current``
        but whose ``observed_at`` is older than the configured freshness
        window.  Monitors with no verification, or whose verifier already
        set a non-``current`` status, are excluded from the result.

        When no ``freshness_window`` is configured, returns an empty dict
        (no auto-staleness).

        The result distinguishes *clock-stale* from *verifier-observed-stale*:
        a monitor in this dict with value ``stale`` was recorded as current
        but has aged out; a monitor whose verifier set ``stale`` directly
        already has that status in :meth:`status_for`.
        """
        if self.freshness_window is None:
            return {}
        effective_now = now or datetime.now(timezone.utc)
        stale: dict[str, AssuranceStatus] = {}
        for monitor_id, entry in self._monitors.items():
            if not entry.history:
                continue
            latest = entry.history[-1]
            if latest.status is not AssuranceStatus.current:
                continue
            window = self.freshness_window.window_for(
                monitor_id, entry.target
            )
            if window is None:
                continue
            try:
                observed = datetime.fromisoformat(latest.observed_at)
            except ValueError:
                continue
            if effective_now - observed > window:
                stale[monitor_id] = AssuranceStatus.stale
        return stale

    def effective_status(
        self,
        monitor_id: str,
        now: datetime | None = None,
    ) -> AssuranceStatus:
        """Return the effective status considering freshness (WQ-UNI-3409).

        If the latest recorded status is ``current`` but the verification
        is older than the freshness window, returns ``stale``.  Otherwise
        returns the recorded status.
        """
        recorded = self.status_for(monitor_id)
        if recorded is not AssuranceStatus.current:
            return recorded
        fresh = self.evaluate_freshness(now=now)
        return fresh.get(monitor_id, AssuranceStatus.current)

    def history(self, monitor_id: str) -> list[VerificationResult]:
        entry = self._monitors.get(monitor_id)
        if entry is None:
            raise UnknownMonitorError(f"monitor {monitor_id!r} not registered")
        return list(entry.history)

    # --------------------------------------------------------- saturation
    def _record_saturation_event(
        self,
        result: VerificationResult,
        target: MonitorTarget,
    ) -> None:
        """Record a saturation event with the resolved backpressure policy.

        Increments the per-monitor saturation sequence. When no backpressure
        config is set, events are still recorded for auditor visibility.
        """
        mid = result.monitor_id
        seq = self._saturation_sequences.get(mid, 0) + 1
        self._saturation_sequences[mid] = seq
        policy = (
            self.backpressure.policy_for(mid)
            if self.backpressure is not None
            else BackpressurePolicy.degrade
        )
        if policy is BackpressurePolicy.drop:
            self._drop_counters[mid] = self._drop_counters.get(mid, 0) + 1
        event = SaturationEvent(
            monitor_id=mid,
            target=target.value,
            policy=policy,
            occurred_at=result.observed_at,
            sequence=seq,
        )
        self._saturation_events.append(event)

    @property
    def saturation_events(self) -> list[SaturationEvent]:
        """Saturation events in chronological order (WQ-UNI-3411)."""
        return list(self._saturation_events)

    def saturation_drop_count(self, monitor_id: str) -> int:
        """Number of drop-policy saturation events for a monitor."""
        return self._drop_counters.get(monitor_id, 0)

    def saturation_sequence(self, monitor_id: str) -> int:
        """Current consecutive saturation count for a monitor.

        Resets when a non-saturated verification is recorded (the next
        non-saturated ``record_verification`` call creates a gap in the
        sequence; a fresh saturation after recovery starts at 1 again).
        """
        return self._saturation_sequences.get(monitor_id, 0)

    # ---------------------------------------------------------------- export
    def auditor_export(self) -> dict:
        """Deterministic audit export covering every registered monitor.

        Includes monitor inventory, latest status per monitor, and a
        summary count per status. Auditor export is itself one of the
        six monitor targets; its own freshness should be tracked via a
        separate :class:`VerificationResult` with
        ``target=MonitorTarget.auditor_export``.
        """
        monitors: list[dict] = []
        summary: dict[str, int] = {s.value: 0 for s in AssuranceStatus}
        for entry in self._monitors.values():
            status = (
                entry.history[-1].status if entry.history else AssuranceStatus.unknown
            )
            summary[status.value] += 1
            monitors.append({
                "monitor_id": entry.monitor_id,
                "target": entry.target.value,
                "owner": entry.owner,
                "dual_role_authorized": entry.dual_role_authorized,
                "status": status.value,
                "latest": entry.history[-1].to_dict() if entry.history else None,
                "history_count": len(entry.history),
            })
        monitors.sort(key=lambda m: m["monitor_id"])
        saturation_summary = {
            "total_events": len(self._saturation_events),
            "drop_counts": dict(self._drop_counters),
            "active_sequences": {
                mid: seq
                for mid, seq in self._saturation_sequences.items()
                if seq > 0
            },
        }
        return {
            "monitors": monitors,
            "summary": summary,
            "total_monitors": len(monitors),
            "saturation": saturation_summary,
        }

    def iter_targets(self) -> Iterator[MonitorTarget]:
        seen: set[MonitorTarget] = set()
        for entry in self._monitors.values():
            if entry.target not in seen:
                seen.add(entry.target)
                yield entry.target

    def coverage_targets_missing(
        self,
        required: Iterable[MonitorTarget] = tuple(MonitorTarget),
    ) -> list[MonitorTarget]:
        """Return required targets not yet covered by any registered monitor."""
        present = set(self.iter_targets())
        return [t for t in required if t not in present]

    # ------------------------------------------------------------ persistence
    def close(self) -> None:
        """Close the backing SQLite connection, if any."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> "MonitorRegistry":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
