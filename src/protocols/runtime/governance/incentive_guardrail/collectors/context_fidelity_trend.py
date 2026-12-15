"""Context-fidelity trend collector. Pure function. Read-only.

Slope of 'fidelity_score' over ordered samples; downstream signal from
WQ-UNI-3373 context-fidelity events.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Mapping


def compute_context_fidelity_trend(samples: Iterable[Mapping[str, object]]) -> float:
    """Linear-fit slope of 'fidelity_score' vs. sample index.

    Fewer than 2 samples -> 0.0.
    """
    ys: list[float] = []
    for s in samples:
        v = s.get("fidelity_score")
        if v is None:
            continue
        ys.append(float(v))  # type: ignore[arg-type]
    n = len(ys)
    if n < 2:
        return 0.0
    xs = list(range(n))
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((xs[i] - mean_x) * (ys[i] - mean_y) for i in range(n))
    den = sum((xs[i] - mean_x) ** 2 for i in range(n))
    if den == 0:  # pragma: no cover - xs=range(n>=2) always has nonzero variance
        return 0.0
    return num / den
