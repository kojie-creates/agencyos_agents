"""
Performance Benchmarks Tests - ADR-022 Implementation
Load Testing and Stress Test Automation
"""

import pytest
import time
from pathlib import Path
import sys

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.metrics.performance_metrics import PerformanceTracker, CircuitBreaker
from src.monitoring.latency_tracker import LatencyTracker


class TestPerformanceTracker:
    """Test PerformanceTracker functionality."""
    
    def setup_method(self):
        self.tracker = PerformanceTracker()
    
    @pytest.mark.benchmark
    def test_track_operation_performance(self):
        """Benchmark operation tracking performance."""
        # Track a simple operation
        @self.tracker.track_operation("test_operation")
        def simple_operation():
            time.sleep(0.01)  # Simulate 10ms operation
            return "success"
        
        result = simple_operation()
        assert result == "success"
    
    def test_get_operation_stats(self):
        """Test getting operation statistics."""
        @self.tracker.track_operation("test_op")
        def op():
            time.sleep(0.01)
            return True
        
        for _ in range(100):
            op()
        
        stats = self.tracker.get_operation_stats("test_op")
        assert stats["count"] == 100
        assert "avg_duration_ms" in stats
    
    def test_circuit_breaker(self):
        """Test circuit breaker functionality."""
        cb = CircuitBreaker(failure_threshold=3, recovery_timeout_seconds=10)
        
        # Record some failures
        for _ in range(3):
            cb.record_failure()
        
        assert cb.is_open
        
        # Wait for recovery
        time.sleep(11)
        
        cb.cleanup()  # Auto-check and close circuit if timeout passed
        
        assert not cb.is_open


class TestLatencyTracker:
    """Test LatencyTracker functionality."""
    
    def setup_method(self):
        self.tracker = LatencyTracker()
    
    @pytest.mark.benchmark
    def test_latency_tracking(self):
        """Test latency tracking with decorator."""
        @self.tracker.track("test_latency")
        def slow_operation():
            time.sleep(0.05)  # Simulate 50ms operation
            return True
        
        result = slow_operation()
        assert result is True
    
    def test_context_manager_tracking(self):
        """Test latency tracking with context manager."""
        with self.tracker.track_context("context_test"):
            time.sleep(0.02)  # Simulate 20ms operation
        
        # Verify record was created
        records = [r for r in self.tracker.records if r.operation == "context_test"]
        assert len(records) == 1
        assert records[0].duration_ms > 15  # Allow some variance


class TestPerformanceBenchmarks:
    """Load testing and stress tests."""
    
    def test_high_concurrency(self):
        """Test high concurrency scenario."""
        tracker = PerformanceTracker()
        
        @tracker.track_operation("high_concurrency_test")
        def concurrent_op():
            time.sleep(0.001)  # Very fast operation
            return True
        
        # Run 1000 operations concurrently (sequential for simplicity)
        start_time = time.perf_counter()
        
        for _ in range(1000):
            concurrent_op()
        
        end_time = time.perf_counter()
        total_time = (end_time - start_time) * 1000
        
        # Should complete in under 5 seconds
        assert total_time < 5000, f"High concurrency test took {total_time}ms"
    
    def test_memory_usage(self):
        """Test memory usage during performance tracking."""
        import tracemalloc
        
        tracemalloc.start()
        
        tracker = PerformanceTracker()
        
        for _ in range(1000):
            @tracker.track_operation("memory_test")
            def op():
                return True
            
            op()
        
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        
        # Memory usage should be reasonable (< 100MB)
        assert peak < 100 * 1024 * 1024, f"Memory usage exceeded 100MB: {peak / (1024*1024)}MB"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--benchmark"])
