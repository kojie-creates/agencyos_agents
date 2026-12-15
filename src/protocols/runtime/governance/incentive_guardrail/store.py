"""WQ-UNI-3371 REQ-3371-1 — In-memory time-series store for GuardrailMetric.

Append + query by (tenant_id, metric_id) over a time window. Thread-safe.
Read-only contract: the store ONLY persists guardrail-owned metrics; it
never calls into EVF/OBEXGATE/governance mutation APIs.
"""

from __future__ import annotations

import threading
from collections import defaultdict

from src.protocols.runtime.governance.incentive_guardrail.schema import (
    GuardrailMetric,
    MetricId,
)


class GuardrailMetricStore:
    """Time-series store of GuardrailMetric, keyed by (tenant_id, metric_id)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._series: dict[tuple[str, MetricId], list[GuardrailMetric]] = defaultdict(list)

    def append(self, metric: GuardrailMetric) -> None:
        with self._lock:
            key = (metric.tenant_id, metric.metric_id)
            self._series[key].append(metric)
            # Keep series chronologically sorted by window_end (ISO-8601 sortable).
            self._series[key].sort(key=lambda m: m.window_end)

    def window(
        self,
        tenant_id: str,
        metric_id: MetricId,
        start: str,
        end: str,
    ) -> list[GuardrailMetric]:
        """Return metrics whose window_end is in [start, end] inclusive."""
        with self._lock:
            series = list(self._series.get((tenant_id, metric_id), ()))
        return [m for m in series if start <= m.window_end <= end]

    def latest(
        self,
        tenant_id: str,
        metric_id: MetricId,
        limit: int,
    ) -> list[GuardrailMetric]:
        if limit <= 0:
            return []
        with self._lock:
            series = list(self._series.get((tenant_id, metric_id), ()))
        return series[-limit:]

    def all_for_tenant(self, tenant_id: str) -> list[GuardrailMetric]:
        with self._lock:
            out: list[GuardrailMetric] = []
            for (tid, _mid), series in self._series.items():
                if tid == tenant_id:
                    out.extend(series)
        return out
