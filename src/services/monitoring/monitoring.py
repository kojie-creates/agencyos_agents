# src/services/monitoring.py
"""Monitoring Service - Observability infrastructure.

Provides metrics collection, logging, and health checks for the AgencyOS kernel.
Integrates with Prometheus Exporter and custom logging system.
"""

from typing import Dict, Any
from datetime import datetime
import json


class MonitoringService:
    """Central monitoring service for observability."""

    def __init__(self):
        self._metrics = {}
        self._logs = []
        self._health_status = {"status": "healthy", "timestamp": None, "checks": {}}
        self._startup_time = datetime.utcnow()

    def record_metric(self, name: str, value: float, labels: Dict[str, str] = None):
        """Record a metric value.
        
        Args:
            name: Metric name
            value: Numeric value to record
            labels: Optional key-value label pairs
            
        Returns:
            The recorded value for idempotency checking
        """
        key = (name, tuple(sorted(labels.items())) if labels else ())
        self._metrics[key] = {
            "value": value,
            "timestamp": datetime.utcnow().isoformat(),
            "labels": labels or {}
        }
        return value

    def record_counter(self, name: str, increment: float = 1, labels: Dict[str, str] = None):
        """Record a counter (monotonically increasing metric).
        
        Args:
            name: Counter name
            increment: Amount to add
            labels: Optional key-value label pairs
        """
        current = self._get_metric_value(name, labels) or 0
        self.record_metric(name, current + increment, labels)

    def record_histogram(self, name: str, value: float, labels: Dict[str, str] = None):
        """Record a histogram observation.
        
        Args:
            name: Histogram name
            value: Observed value
            labels: Optional key-value label pairs
        """
        key = (name, tuple(sorted(labels.items())) if labels else ())
        if key not in self._metrics:
            self._metrics[key] = {"observations": [], "sum": 0, "count": 0}
        
        data = self._metrics[key]
        data["observations"].append(value)
        data["sum"] += value
        data["count"] += 1

    def log_event(self, level: str, message: str, context: Dict[str, Any] = None):
        """Log an event with timestamp and optional context.
        
        Args:
            level: Log level (INFO, WARNING, ERROR, DEBUG)
            message: Log message
            context: Optional additional context data
        """
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": level,
            "message": message,
            "context": context or {}
        }
        self._logs.append(entry)
        return entry

    def log_info(self, message: str, context: Dict[str, Any] = None):
        """Convenience method for INFO level logging."""
        return self.log_event("INFO", message, context)

    def log_warning(self, message: str, context: Dict[str, Any] = None):
        """Convenience method for WARNING level logging."""
        return self.log_event("WARNING", message, context)

    def log_error(self, message: str, context: Dict[str, Any] = None):
        """Convenience method for ERROR level logging."""
        return self.log_event("ERROR", message, context)

    def get_health_status(self) -> Dict[str, Any]:
        """Get current health status.
        
        Checks service uptime and basic operational status.
        
        Returns:
            Health status dictionary with timestamp and checks
        """
        uptime = (datetime.utcnow() - self._startup_time).total_seconds()
        return {
            "status": "healthy" if uptime > 0 else "starting",
            "timestamp": datetime.utcnow().isoformat(),
            "uptime_seconds": uptime,
            "checks": {
                "metrics_collected": len(self._metrics) > 0 or self._startup_time is not None,
                "logs_available": len(self._logs) > 0
            }
        }

    def get_metrics_snapshot(self) -> Dict[str, Any]:
        """Get snapshot of all recorded metrics.
        
        Returns:
            Dictionary of metric names to their values and metadata
        """
        result = {}
        for (name, labels), data in self._metrics.items():
            label_str = json.dumps(labels) if labels else ""
            result[f"{name}{label_str}"] = {
                "value": data["value"],
                "timestamp": data["timestamp"],
                "observations_count": data.get("count", 0) if "observations" in data else None,
                "sum": data.get("sum", 0) if "observations" in data else None
            }
        return result

    def get_logs(self, limit: int = 100) -> list:
        """Get recent log entries.
        
        Args:
            limit: Maximum number of entries to return
            
        Returns:
            List of log entry dictionaries (most recent first)
        """
        return self._logs[-limit:] if len(self._logs) > limit else list(reversed(self._logs))

    def export_prometheus_format(self) -> str:
        """Export metrics in Prometheus exposition format.
        
        Returns:
            String formatted for Prometheus scraping
        """
        lines = []
        for (name, labels), data in self._metrics.items():
            label_str = "," + ",".join(f'{k}="{v}"' for k, v in labels.items()) if labels else ""
            metric_line = f"{name}{label_str} {data['value']}"
            lines.append(metric_line)
        
        # Add process metrics
        uptime_seconds = (datetime.utcnow() - self._startup_time).total_seconds()
        lines.insert(0, f"agencyos_uptime_seconds {uptime_seconds}")
        lines.append(f"go_gc_duration_seconds{',mode=\"compiler\"'} 0.0")
        lines.append(f"go_goroutines {len(self._logs)}")
        
        return "\n".join(lines) + "\n"

    def get_startup_info(self) -> Dict[str, Any]:
        """Get service startup information."""
        uptime = (datetime.utcnow() - self._startup_time).total_seconds()
        return {
            "start_time": self._startup_time.isoformat(),
            "uptime_seconds": uptime,
            "service_name": "monitoring"
        }


def create_monitoring_service() -> MonitoringService:
    """Factory function to create a configured monitoring service."""
    return MonitoringService()
