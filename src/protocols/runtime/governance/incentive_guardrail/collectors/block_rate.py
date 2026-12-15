"""Block-rate collector. Pure function. Read-only."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Mapping


def compute_block_rate(decisions: Iterable[Mapping[str, object]]) -> float:
    """Fraction of decisions whose 'outcome' is 'block'.

    Returns 0.0 for empty input.
    """
    total = 0
    blocked = 0
    for d in decisions:
        total += 1
        if d.get("outcome") == "block":
            blocked += 1
    if total == 0:
        return 0.0
    return blocked / total
