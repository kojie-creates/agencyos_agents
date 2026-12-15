"""
runtime.metrics — System observability & runtime metrics — WQ-336.

Public API:
  RequestMetricsCollector   — thread-safe in-process latency/error/throughput tracker
  CriticalEventLogger       — structured append-only logger for critical system events
  get_metrics_summary       — return a serialisable snapshot of current collector state
"""

from src.protocols.runtime.metrics.collector import RequestMetricsCollector, get_metrics_summary
from src.protocols.runtime.metrics.event_logger import CriticalEventLogger, CriticalEventKind

__all__ = [
    "CriticalEventKind",
    "CriticalEventLogger",
    "RequestMetricsCollector",
    "get_metrics_summary",
]
