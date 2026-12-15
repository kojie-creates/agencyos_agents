"""Storage exhaustion ladder (full 5-tier — WQ-UNI-3403).

WQ-UNI-3296 (2-tier MVP) / 3272 §7 / WQ-UNI-3403 (full ladder). Implements
the complete 3272 §7 ladder: ``ok`` < 80% · ``warn`` 80% · ``evict`` 90%
(reclaim via :mod:`eviction`) · ``block_low_risk`` 95% (reject LOW-risk
writes, admit HIGH) · ``block_all`` 98%. Risk tier comes from
:func:`classify_risk`; reclaim is best-effort via an injected evictor.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable


# 3272 §7 five-tier ladder.
WARN_THRESHOLD = 0.80           # >= warn: allow all, emit warning
EVICT_THRESHOLD = 0.90          # >= evict: attempt reclaim, allow all
BLOCK_LOW_RISK_THRESHOLD = 0.95  # >= block low-risk writes, allow high-risk
BLOCK_ALL_THRESHOLD = 0.98      # >= block all writes


class ExhaustionState(str, Enum):
    ok = "ok"
    warn = "warn"
    evict = "evict"
    block_low_risk = "block_low_risk"
    block_all = "block_all"


class RiskTier(str, Enum):
    """Write-time risk tier governing selective block at 95%."""

    high = "high"  # governance-critical evidence — retained until 98%
    low = "low"    # blocked first, at 95%


# Decisions that make a receipt governance-critical (never dropped to free space).
_HIGH_RISK_DECISIONS = frozenset({"deny", "escalate", "hold"})


def classify_risk(receipt) -> RiskTier:
    """Classify a receipt's risk tier from its decision + override.

    HIGH (retained until 98%): ``decision in {deny, escalate, hold}`` OR
    ``user_override`` is set. Everything else is LOW (blocked first, at 95%).
    Duck-typed: accepts a :class:`LocalReceipt`, a sqlite row dict-surface,
    or anything exposing ``decision`` + ``user_override``. Pluggable — extend
    here when regulatory fields land on the receipt row.
    """
    decision = getattr(receipt, "decision", None)
    decision_val = getattr(decision, "value", decision)
    override = bool(getattr(receipt, "user_override", False))
    if override or decision_val in _HIGH_RISK_DECISIONS:
        return RiskTier.high
    return RiskTier.low


class StorageExhaustedError(RuntimeError):
    """Raised when a write is blocked by the exhaustion gate."""


@dataclass(frozen=True)
class ExhaustionReading:
    state: ExhaustionState
    used_fraction: float
    used_bytes: int
    capacity_bytes: int


class StorageExhaustionMonitor:
    """Reports exhaustion state for the directory backing the SQLite store.

    Capacity probe is injectable so tests can simulate full-disk conditions
    without filling real disks.
    """

    def __init__(
        self,
        path: Path | str,
        *,
        capacity_bytes: int,
        used_probe: Callable[[Path], int] | None = None,
        evictor: "object | None" = None,
        risk_classifier: Callable[[object], RiskTier] = classify_risk,
    ) -> None:
        if capacity_bytes <= 0:
            raise ValueError("capacity_bytes must be positive")
        self._path = Path(path)
        self._capacity = capacity_bytes
        self._probe = used_probe or _default_used_probe
        self._evictor = evictor
        self._classify = risk_classifier

    def reading(self) -> ExhaustionReading:
        used = self._probe(self._path)
        if used < 0:
            used = 0
        frac = used / self._capacity
        if frac >= BLOCK_ALL_THRESHOLD:
            state = ExhaustionState.block_all
        elif frac >= BLOCK_LOW_RISK_THRESHOLD:
            state = ExhaustionState.block_low_risk
        elif frac >= EVICT_THRESHOLD:
            state = ExhaustionState.evict
        elif frac >= WARN_THRESHOLD:
            state = ExhaustionState.warn
        else:
            state = ExhaustionState.ok
        return ExhaustionReading(
            state=state,
            used_fraction=frac,
            used_bytes=used,
            capacity_bytes=self._capacity,
        )

    def enforce_write_allowed(self, receipt=None) -> ExhaustionReading:
        """Apply the ladder to a pending write.

        At/above the evict tier an injected evictor is invoked best-effort to
        reclaim space; the decision is then made against the *post-eviction*
        reading. ``block_all`` rejects every write; ``block_low_risk`` rejects
        LOW-risk writes (a missing ``receipt`` cannot be proven HIGH, so it is
        blocked conservatively); HIGH-risk writes pass until ``block_all``.
        """
        reading = self.reading()
        if (
            self._evictor is not None
            and reading.state in (
                ExhaustionState.evict,
                ExhaustionState.block_low_risk,
                ExhaustionState.block_all,
            )
        ):
            self._evictor.evict_until(EVICT_THRESHOLD)
            reading = self.reading()

        if reading.state is ExhaustionState.block_all:
            raise StorageExhaustedError(
                f"storage at {reading.used_fraction:.1%} of "
                f"{reading.capacity_bytes} bytes — writes blocked"
            )
        if reading.state is ExhaustionState.block_low_risk:
            tier = self._classify(receipt) if receipt is not None else RiskTier.low
            if tier is RiskTier.low:
                raise StorageExhaustedError(
                    f"storage at {reading.used_fraction:.1%} — low-risk writes "
                    f"blocked (high-risk evidence still admitted)"
                )
        return reading


def _default_used_probe(path: Path) -> int:
    """Sum of file sizes under ``path``. Skips entries that vanish mid-scan.

    Uses recursive ``os.scandir`` (one syscall per entry via cached
    ``DirEntry``) instead of ``rglob`` + ``is_file`` + ``stat`` (three
    syscalls per entry). ~22x faster on many small files (perf-optimize-loop).
    """
    p = str(path)
    if not os.path.exists(p):
        return 0
    if os.path.isfile(p):
        return os.path.getsize(p)
    total = 0
    stack = [p]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_file(follow_symlinks=False):
                            total += e.stat().st_size
                        elif e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                    except (FileNotFoundError, PermissionError):  # pragma: no cover
                        continue
        except (FileNotFoundError, PermissionError):  # pragma: no cover
            continue
    return total
