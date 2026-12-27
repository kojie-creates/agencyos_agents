"""
Latency Tracking Module - ADR-022 Implementation
Timing Instrumentation for State Transitions
"""

import time
from typing import Dict, Any, List
from datetime import datetime
from dataclasses import dataclass, asdict


@dataclass
class LatencyRecord:
    """Record of a latency measurement."""
    operation: str
    start_time: float
    end_time: float
    duration_ms: float
    timestamp: str
    success: bool
    error: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class LatencyTracker:
    """
    Timing instrumentation for state transitions.
    
    Implements latency tracking at state transition points.
    """
    
    def __init__(self):
        self.records: List[LatencyRecord] = []
        self._active_timings: Dict[str, float] = {}
    
    def track(self, operation: str) -> callable:
        """
        Context manager or decorator for tracking latency.
        
        Args:
            operation: Name of the operation being tracked
            
        Returns:
            Decorated function or context manager
        """
        def decorator(func):
            def wrapper(*args, **kwargs):
                start_time = time.perf_counter()
                
                try:
                    result = func(*args, **kwargs)
                    end_time = time.perf_counter()
                    duration_ms = (end_time - start_time) * 1000
                    
                    self.records.append(LatencyRecord(
                        operation=operation,
                        start_time=start_time,
                        end_time=end_time,
                        duration_ms=duration_ms,
                        timestamp=datetime.utcnow().isoformat(),
                        success=True
                    ))
                    
                    return result
                    
                except Exception as e:
                    end_time = time.perf_counter()
                    duration_ms = (end_time - start_time) * 1000
                    
                    self.records.append(LatencyRecord(
                        operation=operation,
                        start_time=start_time,
                        end_time=end_time,
                        duration_ms=duration_ms,
                        timestamp=datetime.utcnow().isoformat(),
                        success=False,
                        error=str(e)
                    ))
                    
                    raise
                    
            return wrapper
        
        return decorator
    
    def track_context(self, operation: str):
        """Context manager for tracking latency."""
        class TrackingContext:
            def __init__(self, tracker: 'LatencyTracker', operation: str):
                self.tracker = tracker
                self.operation = operation
                self.start_time = None
            
            def __enter__(self):
                self.start_time = time.perf_counter()
                return self
            
            def __exit__(self, exc_type, exc_val, exc_tb):
                if self.start_time is not None:
                    end_time = time.perf_counter()
                    duration_ms = (end_time - self.start_time) * 1000
                    
                    success = exc_type is None
                    error = str(exc_val) if exc_type else ""
                    
                    self.tracker.records.append(LatencyRecord(
                        operation=self.operation,
                        start_time=self.start_time,
                        end_time=end_time,
                        duration_ms=duration_ms,
                        timestamp=datetime.utcnow().isoformat(),
                        success=success,
                        error=error
                    ))
        
        return TrackingContext(self, operation)
    
    def get_latency_report(self, operation: str = None) -> Dict[str, Any]:
        """Generate latency report for operations."""
        if operation:
            op_records = [r for r in self.records if r.operation == operation]
        else:
            op_records = self.records
        
        if not op_records:
            return {"operation": operation or "all", "count": 0}
        
        durations = [r.duration_ms for r in op_records]
        
        return {
            "operation": operation or "all",
            "count": len(op_records),
            "avg_latency_ms": sum(durations) / len(durations),
            "min_latency_ms": min(durations),
            "max_latency_ms": max(durations),
            "p50_latency_ms": sorted(durations)[len(durations) // 2],
            "p95_latency_ms": sorted(durations)[int(len(durations) * 0.95)] if len(durations) > 0 else 0,
            "success_rate": sum(1 for r in op_records if r.success) / len(op_records) * 100
        }


# Factory function
def create_latency_tracker() -> LatencyTracker:
    """Create and configure latency tracker instance."""
    return LatencyTracker()
