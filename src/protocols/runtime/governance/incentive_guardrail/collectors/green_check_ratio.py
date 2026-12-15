"""Green-check ratio collector. Pure function. Read-only."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Mapping


def compute_green_check_ratio(checks: Iterable[Mapping[str, object]]) -> float:
    """Fraction of checks whose 'status' is 'green'. Empty -> 0.0."""
    total = 0
    green = 0
    for c in checks:
        total += 1
        if c.get("status") == "green":
            green += 1
    if total == 0:
        return 0.0
    return green / total
