"""Governance Action Memory — pattern observation + alerting (WQ-UNI-3290).

See docs/architecture/cluster_5c_memory_archival.md section 3.1.

Pure-function core: ``observe`` and ``evaluate_thresholds`` operate over
(prior_entry, new_observation) and (memory, policy) respectively. The
``InfrastructureStore`` is the only side-effect surface. ``recommend_from_alert``
routes a threshold-crossing into the cluster 5b learning lifecycle via
``submit_observation``; no method bypasses 5b.

REQ coverage: 3290-R4 .. R6 (memory + observe), R9 .. R10 (evaluate +
AlertReceipt), R11 (learning routing), R12 (expiry iterator), R13 (audit
export).
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Iterator, Mapping

from .alert_threshold import (
    AlertThreshold,
    AlertThresholdPolicy,
    Confidence,
    confidence_rank,
)
from .pattern_signature import (
    MemoryRoutingError,
    PatternKind,
    PatternSignature,
)
from .store import InfrastructureStore, get_default_store


_DEFAULT_WINDOW = "P30D"
_DEFAULT_LEAD = "P7D"


# --------------------------------------------------------------------- duration parser
_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)


def parse_iso_duration(duration: str) -> timedelta:
    """Parse a restricted ISO8601 duration (days/hours/minutes/seconds)."""
    match = _DURATION_RE.match(duration)
    if not match or duration == "P" or duration == "PT":
        raise ValueError(f"invalid ISO8601 duration: {duration!r}")
    parts = {k: int(v) if v is not None else 0 for k, v in match.groupdict().items()}
    if not any(parts.values()):
        raise ValueError(f"invalid ISO8601 duration: {duration!r}")
    return timedelta(
        days=parts["days"],
        hours=parts["hours"],
        minutes=parts["minutes"],
        seconds=parts["seconds"],
    )


def _parse_iso_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------- confidence
def confidence_for_count(count: int) -> Confidence:
    """REQ 3290-R4 — derive confidence from count."""
    if count < 3:
        return "low"
    if count < 10:
        return "medium"
    return "high"


# --------------------------------------------------------------------- dataclasses
@dataclass(frozen=True)
class MemoryEntry:
    """REQ 3290-R4 — pattern memory entry."""

    signature: PatternSignature
    count: int
    first_seen: str
    last_seen: str
    expires_at: str
    confidence: Confidence

    def to_dict(self) -> dict[str, Any]:
        return {
            "signature": self.signature.to_dict(),
            "count": self.count,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "expires_at": self.expires_at,
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class ActionMemory:
    """REQ 3290-R6 — append/replace-by-key store of MemoryEntry."""

    entries: tuple[MemoryEntry, ...] = ()
    window: str = _DEFAULT_WINDOW
    evaluated_at: str = ""

    def by_key(self) -> dict[str, MemoryEntry]:
        return {e.signature.dimension_key: e for e in self.entries}


@dataclass(frozen=True)
class MemoryUpdateResult:
    """REQ 3290-R5 — observe() return contract."""

    entry: MemoryEntry
    was_new: bool
    prior_count: int
    memory: ActionMemory


@dataclass(frozen=True)
class AlertReceipt:
    """REQ 3290-R10 — immutable alert receipt."""

    alert_id: str
    threshold_id: str
    signature: PatternSignature
    entry_count_at_alert: int
    recorded_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "threshold_id": self.threshold_id,
            "signature": self.signature.to_dict(),
            "entry_count_at_alert": self.entry_count_at_alert,
            "recorded_at": self.recorded_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AlertReceipt":
        return cls(
            alert_id=str(payload["alert_id"]),
            threshold_id=str(payload["threshold_id"]),
            signature=PatternSignature.from_dict(payload["signature"]),
            entry_count_at_alert=int(payload["entry_count_at_alert"]),
            recorded_at=str(payload["recorded_at"]),
        )


# --------------------------------------------------------------------- observe (REQ 3290-R5,R6)
def observe(
    memory: ActionMemory,
    signature: PatternSignature,
    *,
    observed_at: str,
) -> MemoryUpdateResult:
    """Append/extend a pattern observation. Pure function over (memory, signature)."""
    window_delta = parse_iso_duration(memory.window)
    observed_dt = _parse_iso_dt(observed_at)
    new_expires = (observed_dt + window_delta).isoformat()

    existing = memory.by_key()
    prior = existing.get(signature.dimension_key)
    if prior is None:
        new_count = 1
        entry = MemoryEntry(
            signature=signature,
            count=new_count,
            first_seen=observed_at,
            last_seen=observed_at,
            expires_at=new_expires,
            confidence=confidence_for_count(new_count),
        )
        was_new = True
        prior_count = 0
    else:
        new_count = prior.count + 1
        entry = MemoryEntry(
            signature=signature,
            count=new_count,
            first_seen=prior.first_seen,
            last_seen=observed_at,
            expires_at=new_expires,  # sliding window extends
            confidence=confidence_for_count(new_count),
        )
        was_new = False
        prior_count = prior.count

    next_entries = {**existing, signature.dimension_key: entry}
    sorted_entries = tuple(
        next_entries[k] for k in sorted(next_entries.keys())
    )
    next_memory = replace(memory, entries=sorted_entries, evaluated_at=observed_at)
    return MemoryUpdateResult(
        entry=entry, was_new=was_new, prior_count=prior_count, memory=next_memory
    )


# --------------------------------------------------------------------- thresholds (REQ 3290-R9)
def _meets_threshold(entry: MemoryEntry, threshold: AlertThreshold) -> bool:
    if entry.signature.kind is not threshold.pattern_kind:
        return False
    if entry.count < threshold.min_count:
        return False
    if confidence_rank(entry.confidence) < confidence_rank(threshold.min_confidence):
        return False
    return True


def _last_alert_at(
    threshold_id: str,
    dimension_key: str,
    prior_alerts: Iterable[AlertReceipt],
) -> str | None:
    matching = [
        a for a in prior_alerts
        if a.threshold_id == threshold_id
        and a.signature.dimension_key == dimension_key
    ]
    if not matching:
        return None
    matching.sort(key=lambda a: a.recorded_at)
    return matching[-1].recorded_at


def evaluate_thresholds(
    memory: ActionMemory,
    policy: AlertThresholdPolicy,
    *,
    now: str | None = None,
    prior_alerts: Iterable[AlertReceipt] = (),
) -> tuple[AlertReceipt, ...]:
    """REQ 3290-R9 — emit one AlertReceipt per (entry, threshold) crossing.

    Cool-off: an alert for the same ``(threshold_id, dimension_key)`` is
    suppressed if a prior alert exists within ``threshold.cool_off`` of
    ``now``. ``prior_alerts`` is the caller-supplied audit history.
    """
    now_iso = now if now is not None else _utc_now_iso()
    now_dt = _parse_iso_dt(now_iso)
    prior_list = tuple(prior_alerts)
    out: list[AlertReceipt] = []
    for entry in memory.entries:
        for threshold in policy:
            if not _meets_threshold(entry, threshold):
                continue
            last_at = _last_alert_at(
                threshold.threshold_id,
                entry.signature.dimension_key,
                prior_list,
            )
            if last_at is not None:
                last_dt = _parse_iso_dt(last_at)
                if now_dt - last_dt < parse_iso_duration(threshold.cool_off):
                    continue  # cool-off active; suppress
            out.append(
                AlertReceipt(
                    alert_id=str(uuid.uuid4()),
                    threshold_id=threshold.threshold_id,
                    signature=entry.signature,
                    entry_count_at_alert=entry.count,
                    recorded_at=now_iso,
                )
            )
    return tuple(out)


# --------------------------------------------------------------------- learning lifecycle routing (REQ 3290-R11)
def recommend_from_alert(
    alert: AlertReceipt,
    *,
    observer_id: str,
    submit_observation: Callable[..., Any] | None = None,
) -> str:
    """Route a threshold-crossing into 5b ``learning_lifecycle.submit_observation``.

    Returns the ``proposal_id``. The caller-injected ``submit_observation``
    keyword exists for testing; production callers MUST leave it ``None`` so
    the real cluster 5b function is used. There is no API on this module to
    apply a policy change directly — every recommendation passes through 5b.
    """
    if submit_observation is None:  # pragma: no cover  (resolved at runtime; tests inject)
        from src.protocols.runtime.governance.resilience.learning_lifecycle import (
            submit_observation as _real_submit,
        )
        submit_fn: Callable[..., Any] = _real_submit
    else:
        submit_fn = submit_observation

    proposal_id = f"action-memory-{alert.alert_id}"
    payload = {
        "alert_id": alert.alert_id,
        "threshold_id": alert.threshold_id,
        "pattern_kind": alert.signature.kind.value,
        "dimension_key": alert.signature.dimension_key,
        "dimension_labels": list(alert.signature.dimension_labels),
        "entry_count_at_alert": alert.entry_count_at_alert,
        "recorded_at": alert.recorded_at,
    }
    try:
        result = submit_fn(
            proposal_id=proposal_id,
            observation_author=observer_id,
            pattern_source=f"action_memory:{alert.threshold_id}",
            proposed_policy_delta=payload,
            reason=f"action-memory threshold crossing {alert.threshold_id}",
        )
    except Exception as exc:  # surface as MemoryRoutingError per REQ 3290-R14
        raise MemoryRoutingError(
            f"submit_observation failed for alert {alert.alert_id}: {exc}"
        ) from exc
    # learning_lifecycle returns (proposal, receipt); accept either shape.
    if isinstance(result, tuple) and len(result) >= 1 and hasattr(result[0], "proposal_id"):
        return result[0].proposal_id
    if hasattr(result, "proposal_id"):
        return result.proposal_id  # type: ignore[no-any-return]
    return proposal_id


# --------------------------------------------------------------------- expiry (REQ 3290-R12)
def iter_expiring(
    memory: ActionMemory,
    now: str,
    lead: str = _DEFAULT_LEAD,
) -> Iterator[MemoryEntry]:
    """Yield entries whose ``expires_at <= now + lead``."""
    threshold_dt = _parse_iso_dt(now) + parse_iso_duration(lead)
    for entry in memory.entries:
        if _parse_iso_dt(entry.expires_at) <= threshold_dt:
            yield entry


# --------------------------------------------------------------------- audit export (REQ 3290-R13)
def export_memory(memory: ActionMemory) -> dict[str, Any]:
    """Deterministic export of memory entries sorted by ``dimension_key``."""
    sorted_entries = sorted(memory.entries, key=lambda e: e.signature.dimension_key)
    return {
        "schema_version": "1",
        "generated_at": _utc_now_iso(),
        "window": memory.window,
        "evaluated_at": memory.evaluated_at,
        "entries": [e.to_dict() for e in sorted_entries],
    }


def export_alerts(
    *,
    since: str | None = None,
    store: InfrastructureStore | None = None,
) -> dict[str, Any]:
    """Deterministic export of alert receipts sorted by (recorded_at, alert_id)."""
    target = store if store is not None else get_default_store()
    alerts = [AlertReceipt.from_dict(d) for d in target.iter_memory_alerts()]
    if since is not None:
        alerts = [a for a in alerts if a.recorded_at >= since]
    alerts.sort(key=lambda a: (a.recorded_at, a.alert_id))
    return {
        "schema_version": "1",
        "generated_at": _utc_now_iso(),
        "alerts": [a.to_dict() for a in alerts],
    }


# --------------------------------------------------------------------- store side-effect helpers
def persist_entry(entry: MemoryEntry, *, store: InfrastructureStore | None = None) -> None:
    """Append a memory entry to the JSONL store."""
    target = store if store is not None else get_default_store()
    target.append_memory_entry(entry.to_dict())


def persist_alert(alert: AlertReceipt, *, store: InfrastructureStore | None = None) -> None:
    """Append an alert receipt to the JSONL store."""
    target = store if store is not None else get_default_store()
    target.append_memory_alert(alert.to_dict())


# Re-export for typing convenience.
__all__ = [
    "ActionMemory",
    "AlertReceipt",
    "MemoryEntry",
    "MemoryUpdateResult",
    "confidence_for_count",
    "evaluate_thresholds",
    "export_alerts",
    "export_memory",
    "iter_expiring",
    "observe",
    "parse_iso_duration",
    "persist_alert",
    "persist_entry",
    "recommend_from_alert",
]
