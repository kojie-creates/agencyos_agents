"""
Performance Metrics Collection - ADR-022 Implementation
StateService Performance Characteristics & Benchmarks
"""

import time
from typing import Dict, Any, List
from datetime import datetime
from dataclasses import dataclass, asdict
import threading


@dataclass
class PerformanceMetrics:
    """Performance metrics for state transitions."""
    operation_name: str
    duration_ms: float
    timestamp: str
    success: bool
    error_message: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class PerformanceTracker:
    """
    Performance tracking for state transitions.
    
    Implements ADR-022: Performance Characteristics & Benchmarks
    Collects latency metrics at state transition points.
    """
    
    def __init__(self):
        self.metrics: List[PerformanceMetrics] = []
        self.lock = threading.Lock()
        self._start_times: Dict[str, float] = {}
    
    def track_operation(self, operation_name: str) -> callable:
        """
        Decorator to track operation performance.
        
        Args:
            operation_name: Name of the operation being tracked
            
        Returns:
            Decorated function wrapper
        """
        def decorator(func):
            def wrapper(*args, **kwargs):
                start_time = time.perf_counter()
                
                try:
                    result = func(*args, **kwargs)
                    duration_ms = (time.perf_counter() - start_time) * 1000
                    
                    with self.lock:
                        self.metrics.append(PerformanceMetrics(
                            operation_name=operation_name,
                            duration_ms=duration_ms,
                            timestamp=datetime.utcnow().isoformat(),
                            success=True
                        ))
                        
                        return result
                        
                except Exception as e:
                    duration_ms = (time.perf_counter() - start_time) * 1000
                    
                    with self.lock:
                        self.metrics.append(PerformanceMetrics(
                            operation_name=operation_name,
                            duration_ms=duration_ms,
                            timestamp=datetime.utcnow().isoformat(),
                            success=False,
                            error_message=str(e)
                        ))
                        
                    raise
                    
                finally:
                    # Clean up start times
                    if operation_name in self._start_times:
                        del self._start_times[operation_name]
            
            return wrapper
        return decorator
    
    def record_metric(self, operation_name: str, duration_ms: float, success: bool = True, error_message: str = ""):
        """Manually record a performance metric."""
        with self.lock:
            self.metrics.append(PerformanceMetrics(
                operation_name=operation_name,
                duration_ms=duration_ms,
                timestamp=datetime.utcnow().isoformat(),
                success=success,
                error_message=error_message
            ))
    
    def get_operation_stats(self, operation_name: str) -> Dict[str, Any]:
        """Get statistics for a specific operation."""
        op_metrics = [m for m in self.metrics if m.operation_name == operation_name]
        
        if not op_metrics:
            return {
                "operation_name": operation_name,
                "count": 0,
                "avg_duration_ms": 0,
                "min_duration_ms": 0,
                "max_duration_ms": 0,
                "p95_duration_ms": 0,
                "success_rate": 0
            }
        
        durations = [m.duration_ms for m in op_metrics]
        
        # Calculate percentiles
        sorted_durations = sorted(durations)
        p95_index = int(len(sorted_durations) * 0.95)
        p95_duration = sorted_durations[min(p95_index, len(sorted_durations) - 1)]
        
        return {
            "operation_name": operation_name,
            "count": len(op_metrics),
            "avg_duration_ms": sum(durations) / len(durations),
            "min_duration_ms": min(durations),
            "max_duration_ms": max(durations),
            "p95_duration_ms": p95_duration,
            "success_rate": sum(1 for m in op_metrics if m.success) / len(op_metrics) * 100
        }
    
    def get_all_stats(self) -> Dict[str, Any]:
        """Get overall performance statistics."""
        if not self.metrics:
            return {}
        
        all_durations = [m.duration_ms for m in self.metrics]
        
        # Calculate percentiles
        sorted_durations = sorted(all_durations)
        p95_index = int(len(sorted_durations) * 0.95)
        p95_duration = sorted_durations[min(p95_index, len(sorted_durations) - 1)]
        
        return {
            "total_operations": len(self.metrics),
            "avg_duration_ms": sum(all_durations) / len(all_durations),
            "min_duration_ms": min(all_durations),
            "max_duration_ms": max(all_durations),
            "p95_duration_ms": p95_duration,
            "success_count": sum(1 for m in self.metrics if m.success),
            "failure_count": len(self.metrics) - sum(1 for m in self.metrics if m.success),
            "success_rate": sum(1 for m in self.metrics if m.success) / len(self.metrics) * 100
        }


class CircuitBreaker:
    """Circuit breaker pattern for handling slow operations."""
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout_seconds: float = 60.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout_seconds = float(recovery_timeout_seconds)
        self.failures = 0
        self.last_failure_time = None
        self.is_open = False
        
    def record_success(self):
        """Record a successful operation."""
        now = datetime.utcnow()
        if self.is_open:
            if self.last_failure_time:
                time_since_last_failure = (now - self.last_failure_time).total_seconds()
                if time_since_last_failure >= self.recovery_timeout_seconds:
                    self.is_open = False
                    self.failures = 0
            else:
                self.is_open = False
        self.failures = max(0, self.failures - 1)
        
    def cleanup(self):
        """Clean up - close circuit if recovery timeout has passed."""
        now = datetime.utcnow()
        if self.is_open:
            time_since_last_failure = (now - self.last_failure_time).total_seconds()
            if time_since_last_failure >= self.recovery_timeout_seconds:
                self.is_open = False
                self.failures = 0
        
    def record_failure(self):
        """Record a failed operation."""
        now = datetime.utcnow()
        
        # If already open, check if recovery has passed and close if so
        if self.is_open:
            time_since_last_failure = (now - self.last_failure_time).total_seconds()
            if time_since_last_failure >= self.recovery_timeout_seconds:
                self.is_open = False
                self.failures = 0
                return
            
            # Circuit still open, update last failure time and increment counter
            self.last_failure_time = now
            self.failures += 1
        else:
            # Circuit is half-open or closed
            self.last_failure_time = now
            self.failures += 1
            
            # Check if we should open the circuit
            if self.failures >= self.failure_threshold:
                self.is_open = True
        
    def can_execute(self) -> bool:
        """Check if operation can be executed."""
        if not self.is_open:
            return True
        
        # Check if recovery timeout has passed
        time_since_last_failure = (datetime.utcnow() - self.last_failure_time).total_seconds() if self.last_failure_time else 0
        
        if time_since_last_failure >= self.recovery_timeout_seconds:
            self.is_open = False
            self.failures = 0
            
        return not self.is_open
    
    def get_status(self) -> Dict[str, Any]:
        """Get circuit breaker status."""
        return {
            "is_open": self.is_open,
            "failures": self.failures,
            "failure_threshold": self.failure_threshold,
            "recovery_timeout_seconds": self.recovery_timeout_seconds
        }


# Factory functions
def create_performance_tracker() -> PerformanceTracker:
    """Create and configure performance tracker instance."""
    return PerformanceTracker()


def create_circuit_breaker(failure_threshold: int = 5, recovery_timeout_seconds: int = 60) -> CircuitBreaker:
    """Create and configure circuit breaker instance."""
    return CircuitBreaker(failure_threshold=failure_threshold, recovery_timeout_seconds=recovery_timeout_seconds)
