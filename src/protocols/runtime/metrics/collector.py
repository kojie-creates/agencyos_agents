"""
runtime.metrics.collector — Request-level metrics collector — WQ-336.

Tracks latency (p50/p95/p99), error rate, and throughput for named
operation labels. All operations are thread-safe; no external dependencies.

Usage:
    from src.protocols.runtime.metrics.collector import RequestMetricsCollector

    collector = RequestMetricsCollector()

    with collector.track("profile_run"):
        ...  # operation under measurement

    summary = collector.snapshot()
"""

from __future__ import annotations

import threading
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Deque, Dict, Generator, List, Optional

# Maximum number of raw latency samples retained per label (ring-buffer semantics).
_MAX_SAMPLES = 10_000


@dataclass
class _Sample:
    latency_ms: float
    success: bool
    timestamp: float  # monotonic epoch (time.monotonic())


@dataclass(frozen=True)
class OperationMetrics:
    """
    Aggregated metrics for a single operation label.

    Fields:
        label           — operation name
        total_calls     — total number of recorded calls (success + error)
        error_count     — number of calls that completed with an error
        error_rate      — error_count / total_calls, or 0.0 when total_calls == 0
        throughput_rps  — calls per second computed over the retention window
        latency_p50_ms  — median latency in milliseconds (None when no samples)
        latency_p95_ms  — 95th-percentile latency in milliseconds (None when no samples)
        latency_p99_ms  — 99th-percentile latency in milliseconds (None when no samples)
        latency_min_ms  — minimum observed latency in milliseconds (None when no samples)
        latency_max_ms  — maximum observed latency in milliseconds (None when no samples)
        sampled_at      — ISO-8601 UTC timestamp of snapshot creation
    """

    label: str
    total_calls: int
    error_count: int
    error_rate: float
    throughput_rps: float
    latency_p50_ms: Optional[float]
    latency_p95_ms: Optional[float]
    latency_p99_ms: Optional[float]
    latency_min_ms: Optional[float]
    latency_max_ms: Optional[float]
    sampled_at: str

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "total_calls": self.total_calls,
            "error_count": self.error_count,
            "error_rate": self.error_rate,
            "throughput_rps": self.throughput_rps,
            "latency_p50_ms": self.latency_p50_ms,
            "latency_p95_ms": self.latency_p95_ms,
            "latency_p99_ms": self.latency_p99_ms,
            "latency_min_ms": self.latency_min_ms,
            "latency_max_ms": self.latency_max_ms,
            "sampled_at": self.sampled_at,
        }


def _percentile(sorted_vals: List[float], pct: float) -> float:
    """
    Return the `pct`-th percentile from a pre-sorted list of floats.

    Uses the nearest-rank method.  Assumes sorted_vals is non-empty.
    """
    idx = max(0, int(len(sorted_vals) * pct / 100) - 1)
    return sorted_vals[min(idx, len(sorted_vals) - 1)]


class _LabelBucket:
    """Thread-safe ring-buffer of samples for one operation label."""

    def __init__(self, max_samples: int = _MAX_SAMPLES) -> None:
        self._lock = threading.Lock()
        self._samples: Deque[_Sample] = deque(maxlen=max_samples)

    def record(self, latency_ms: float, success: bool) -> None:
        with self._lock:
            self._samples.append(
                _Sample(
                    latency_ms=latency_ms,
                    success=success,
                    timestamp=time.monotonic(),
                )
            )

    def snapshot(self, label: str, window_seconds: float = 60.0) -> OperationMetrics:
        """
        Build an OperationMetrics snapshot.

        Throughput is computed as calls per second within the most recent
        `window_seconds` interval (default: 60 s).  Latency percentiles are
        derived from all retained samples (up to _MAX_SAMPLES).
        """
        now = time.monotonic()
        now_iso = datetime.now(timezone.utc).isoformat()

        with self._lock:
            samples = list(self._samples)

        if not samples:
            return OperationMetrics(
                label=label,
                total_calls=0,
                error_count=0,
                error_rate=0.0,
                throughput_rps=0.0,
                latency_p50_ms=None,
                latency_p95_ms=None,
                latency_p99_ms=None,
                latency_min_ms=None,
                latency_max_ms=None,
                sampled_at=now_iso,
            )

        total_calls = len(samples)
        error_count = sum(1 for s in samples if not s.success)
        error_rate = round(error_count / total_calls, 6) if total_calls else 0.0

        # Throughput: calls within window
        window_samples = [s for s in samples if (now - s.timestamp) <= window_seconds]
        throughput_rps = round(len(window_samples) / window_seconds, 4)

        # Latency percentiles
        latencies = sorted(s.latency_ms for s in samples)
        p50 = round(_percentile(latencies, 50), 3)
        p95 = round(_percentile(latencies, 95), 3)
        p99 = round(_percentile(latencies, 99), 3)
        lat_min = round(latencies[0], 3)
        lat_max = round(latencies[-1], 3)

        return OperationMetrics(
            label=label,
            total_calls=total_calls,
            error_count=error_count,
            error_rate=error_rate,
            throughput_rps=throughput_rps,
            latency_p50_ms=p50,
            latency_p95_ms=p95,
            latency_p99_ms=p99,
            latency_min_ms=lat_min,
            latency_max_ms=lat_max,
            sampled_at=now_iso,
        )


class RequestMetricsCollector:
    """
    Thread-safe in-process metrics collector.

    Records latency, success/error state, and throughput for named
    operation labels.  Each label maintains an independent ring buffer
    of up to _MAX_SAMPLES observations.

    Thread safety: all public methods are safe for concurrent callers.
    """

    def __init__(self, throughput_window_seconds: float = 60.0) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[str, _LabelBucket] = {}
        self._window = throughput_window_seconds

    def _get_or_create(self, label: str) -> _LabelBucket:
        with self._lock:
            if label not in self._buckets:
                self._buckets[label] = _LabelBucket()
            return self._buckets[label]

    def record(self, label: str, latency_ms: float, *, success: bool = True) -> None:
        """
        Record a single observation for `label`.

        Args:
            label:       Operation name (e.g. "profile_run", "handle_user_turn").
            latency_ms:  Wall-clock duration in milliseconds.
            success:     False when the call raised an exception or returned an error.
        """
        self._get_or_create(label).record(latency_ms, success)

    @contextmanager
    def track(self, label: str) -> Generator[None, None, None]:
        """
        Context manager that records latency and success/failure automatically.

        Marks the call as failed when the body raises any exception (the
        exception is re-raised after recording).

        Example::

            with collector.track("profile_run"):
                result = run_profile(...)
        """
        start = time.perf_counter()
        success = True
        try:
            yield
        except Exception:
            success = False
            raise
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            self.record(label, elapsed_ms, success=success)

    def snapshot(self, label: Optional[str] = None) -> List[OperationMetrics]:
        """
        Return a list of OperationMetrics snapshots.

        When `label` is given, returns a single-element list for that label
        (empty list if the label has never been recorded).
        When `label` is None, returns snapshots for all known labels sorted
        alphabetically.
        """
        with self._lock:
            if label is not None:
                bucket = self._buckets.get(label)
                if bucket is None:
                    return []
                return [bucket.snapshot(label, self._window)]
            labels = sorted(self._buckets.keys())
            pairs = [(lbl, self._buckets[lbl]) for lbl in labels]

        return [bucket.snapshot(lbl, self._window) for lbl, bucket in pairs]

    @property
    def labels(self) -> List[str]:
        """Return sorted list of all known operation labels."""
        with self._lock:
            return sorted(self._buckets.keys())


# ---------------------------------------------------------------------------
# Module-level default collector — used by the HTTP endpoint and MCP tools.
# ---------------------------------------------------------------------------

_default_collector = RequestMetricsCollector()


def get_default_collector() -> RequestMetricsCollector:
    """Return the module-level default RequestMetricsCollector instance."""
    return _default_collector


def get_metrics_summary() -> dict:
    """
    Return a JSON-serialisable metrics summary from the default collector.

    Shape::

        {
            "collected_at": "<ISO-8601>",
            "operations": [ {OperationMetrics.to_dict()}, ... ]
        }
    """
    snapshots = _default_collector.snapshot()
    return {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "operations": [s.to_dict() for s in snapshots],
    }
