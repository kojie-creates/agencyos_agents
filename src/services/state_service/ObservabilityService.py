"""
Observability Service for State Management System (Phase 4)

Provides structured logging, metrics collection, and health check functionality.
"""

import json
import time
from datetime import datetime, timezone
from typing import Any, Dict


class ObservabilityService:
    """
    Provides observability features for state management system.
    
    Features:
    - Structured logging with correlation IDs
    - Metrics collection (counters, gauges)
    - Health check endpoints
    """
    
    def __init__(self):
        self._start_time = time.time()
        self._metrics = {
            "processes_completed": 0,
            "processes_failed": 0,
            "validation_errors": 0,
            "dlq_routes": 0,
            "schema_validation_errors": 0,
        }
        self._last_error_time: float = None
        self._error_counts: Dict[str, int] = {}
    
    def log_event(self, level: str, event_type: str, correlation_id: str, message: str):
        """
        Log an event with structured format.
        
        Args:
            level: Log level (INFO, WARN, ERROR)
            event_type: Type of event (PROCESSING_START, PROCESSING_COMPLETE, etc.)
            correlation_id: Message correlation ID
            message: Event description
        """
        timestamp = datetime.now(timezone.utc).isoformat()
        
        log_entry = {
            "timestamp": timestamp,
            "correlation_id": correlation_id,
            "level": level,
            "event_type": event_type,
            "message": message,
        }
        
        # In production, send to logging system
        print(f"[{level}] [{event_type}] {message}")
    
    def record_metric(self, metric_name: str, value: int = None, delta: bool = True):
        """
        Record a metric value.
        
        Args:
            metric_name: Metric name (e.g., "processes_completed")
            value: Current value (if None, increments counter)
            delta: If True and value is None, increment by 1
        """
        # Allow unknown metrics to be added dynamically
        if metric_name not in self._metrics:
            self._metrics[metric_name] = 0
        
        if delta:
            self._metrics[metric_name] = self._metrics.get(metric_name, 0) + 1
        else:
            self._metrics[metric_name] = value
        
    def record_error(self, error_type: str):
        """Record an error for metrics and alerting."""
        self.record_metric("processes_failed")
        
        timestamp = datetime.now(timezone.utc).isoformat()
        self.log_event("ERROR", "PROCESSING_FAILURE", 
                      getattr(error_type, 'correlation_id', None) or "unknown",
                      f"{error_type}: {str(error_type)}")
        
        # Convert error to string for consistent key handling
        if isinstance(error_type, Exception):
            error_key = str(error_type.args[0]) if error_type.args else "Error"
        else:
            error_key = str(error_type)
        
        if error_key not in self._error_counts:
            self._error_counts[error_key] = 0
        self._error_counts[error_key] += 1
    
    def get_health_status(self) -> Dict[str, Any]:
        """Get current health status for monitoring systems."""
        uptime_seconds = time.time() - self._start_time
        
        return {
            "status": "healthy",
            "uptime_seconds": uptime_seconds,
            "uptime_hours": uptime_seconds / 3600,
            "metrics": dict(self._metrics),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    
    def get_metrics_snapshot(self) -> Dict[str, Any]:
        """Get a snapshot of all metrics for reporting."""
        uptime_seconds = time.time() - self._start_time
        
        return {
            "uptime_hours": round(uptime_seconds / 3600, 2),
            "processes_completed": self._metrics.get("processes_completed", 0),
            "processes_failed": self._metrics.get("processes_failed", 0),
            "success_rate": (self._metrics.get("processes_completed", 0) + 
                          self._metrics.get("processes_failed", 0) > 0 and
                           self._metrics.get("processes_completed", 0) / 
                           (self._metrics.get("processes_completed", 0) + 
                            self._metrics.get("processes_failed", 0)) * 100 or 100),
            "validation_errors": self._metrics.get("validation_errors", 0),
            "dlq_routes": self._metrics.get("dlq_routes", 0),
            "schema_validation_errors": self._metrics.get("schema_validation_errors", 0),
            "error_counts": dict(self._error_counts),
        }


# Singleton instance for use in StateService
observability_service = ObservabilityService()

