"""Backpressure policy + saturation event tracking (WQ-UNI-3411).

When a monitor reports ``AssuranceStatus.saturated``, the configured
policy determines the reaction. The registry records saturation events
and surfaces them in the auditor export; downstream consumers execute
the actual policy actions (degrade fidelity, page on-call, etc.).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class BackpressurePolicy(str, Enum):
    """Per-monitor reaction policy when saturation is reported.

    - ``degrade`` — lower fidelity, continue with reduced checks.
    - ``queue``  — bounded buffer; hold signals, process when capacity returns.
    - ``drop``   — drop signals silently, increment drop counter.
    - ``page``   — emit alert / notify on-call.
    """

    degrade = "degrade"
    queue = "queue"
    drop = "drop"
    page = "page"


@dataclass(frozen=True)
class SaturationEvent:
    """Recorded when a monitor enters saturation.

    ``sequence`` is a monotonic counter per monitor, incremented on each
    consecutive saturation report without an intervening non-saturated
    verification.
    """

    monitor_id: str
    target: str
    policy: BackpressurePolicy
    occurred_at: str
    sequence: int


@dataclass
class BackpressureConfig:
    """Per-monitor backpressure policy configuration.

    Resolution: ``per_monitor[monitor_id]`` → ``default``.
    """

    default: BackpressurePolicy = BackpressurePolicy.degrade
    per_monitor: dict[str, BackpressurePolicy] = field(default_factory=dict)

    def policy_for(self, monitor_id: str) -> BackpressurePolicy:
        return self.per_monitor.get(monitor_id, self.default)
