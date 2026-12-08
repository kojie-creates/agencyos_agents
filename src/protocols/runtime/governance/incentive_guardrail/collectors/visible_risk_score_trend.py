"""Visible-risk-score trend collector. Pure function. Read-only.

Computes the simple linear slope of risk_score over ordered samples.
Negative slope means visible risk is being suppressed over the window.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Mapping


def compute_visible_risk_score_trend(samples: Iterable[Mapping[str, object]]) -> float:
    """Linear-fit slope of 'risk_score' vs. sample index.

    Input order matters; caller should sort chronologically before passing.
    Fewer than 2 samples -> 0.0.
    """
    ys: list[float] = []
    for s in samples:
        v = s.get("risk_score")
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
