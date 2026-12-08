"""Approval-latency p50 collector. Pure function. Read-only."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Mapping


def compute_approval_latency_p50(approvals: Iterable[Mapping[str, object]]) -> float:
    """Median latency in seconds across approval events.

    Each record must expose 'latency_seconds' (numeric). Returns 0.0 if empty.
    """
    values: list[float] = []
    for a in approvals:
        v = a.get("latency_seconds")
        if v is None:
            continue
        values.append(float(v))  # type: ignore[arg-type]
    if not values:
        return 0.0
    values.sort()
    n = len(values)
    mid = n // 2
    if n % 2 == 1:
        return values[mid]
    return (values[mid - 1] + values[mid]) / 2.0
