"""
Integration Tests for Performance Monitoring
End-to-end tests verifying performance monitoring works with core services
"""

import pytest
import time
from src.metrics.performance_metrics import PerformanceTracker, CircuitBreaker
from src.monitoring.latency_tracker import LatencyTracker
from src.monitoring.performance_monitor import PrometheusMetricsExporter


class TestPerformanceMonitoringIntegration:
    """Integration tests for Performance Monitoring."""
    
    def setup_method(self):
        self.tracker = PerformanceTracker()
        self.latency_tracker = LatencyTracker()
        self.exporter = PrometheusMetricsExporter(registry_name="integration-tests")
    
    @pytest.mark.benchmark
    def test_operation_tracking_integration(self):
        """Test that operations are tracked and metrics are collected."""
        # Track multiple operations
        @self.tracker.track_operation("test_operation_1")
        def op1():
            time.sleep(0.01)
            return True
        
        @self.tracker.track_operation("test_operation_2")
        def op2():
            time.sleep(0.02)
            return True
        
        # Execute operations
        result1 = op1()
        result2 = op2()
        
        assert result1 is True
        assert result2 is True
        
        # Verify metrics were collected
        stats1 = self.tracker.get_operation_stats("test_operation_1")
        stats2 = self.tracker.get_operation_stats("test_operation_2")
        
        assert stats1["count"] == 1
        assert stats2["count"] == 1
    
    def test_circuit_breaker_integration(self):
        """Test circuit breaker integration with failing operations."""
        breaker = CircuitBreaker(failure_threshold=3, recovery_timeout_seconds=10)
        
        # Simulate failures
        for i in range(3):
            breaker.record_failure()
        
        assert breaker.is_open
        
        # Wait for recovery
        time.sleep(11)
        
        breaker.cleanup()  # Auto-check and close circuit if timeout passed
        
        assert not breaker.is_open
        
        # Record success
        breaker.record_success()
        assert not breaker.is_open
    
    def test_latency_tracking_integration(self):
        """Test latency tracking with context manager."""
        with self.latency_tracker.track_context("integration_test"):
            time.sleep(0.05)
        
        # Verify record was created
        records = [r for r in self.latency_tracker.records 
                   if r.operation == "integration_test"]
        
        assert len(records) == 1
        assert records[0].duration_ms > 45  # Allow some variance


class TestPrometheusExporterIntegration:
    """Test Prometheus exporter integration."""
    
    def setup_method(self):
        self.exporter = PrometheusMetricsExporter(registry_name="integration-exporter")
    
    def test_metric_registration(self):
        """Test metric registration and retrieval."""
        # Register metrics
        self.exporter.register_metric("test_metric_1", 100.0, {"operation": "test"})
        self.exporter.register_metric("test_metric_2", 200.0, {"operation": "test2"})
        
        # Get metrics
        metrics = self.exporter.get_metrics()
        
        assert "metrics" in metrics
        assert len(metrics["metrics"]) == 2
    
    def test_prometheus_format_export(self):
        """Test Prometheus text format export."""
        self.exporter.register_metric("export_test", 50.5, {"operation": "export"})
        
        prometheus_output = self.exporter.export_to_prometheus()
        
        assert "# HELP" in prometheus_output
        assert "# TYPE" in prometheus_output
        assert "export_test" in prometheus_output


class TestCircuitBreakerWithExternalService:
    """Test circuit breaker with simulated external service."""
    
    def setup_method(self):
        self.breaker = CircuitBreaker(failure_threshold=2, recovery_timeout_seconds=5)
        self.call_count = 0
    
    def failing_external_service(self):
        """Simulate a failing external service."""
        self.call_count += 1
        if self.call_count <= 2:
            raise Exception("Service temporarily unavailable")
        return {"status": "success"}
    
    def test_circuit_breaker_prevents_cascading_failures(self):
        """Test that circuit breaker prevents cascading failures."""
        # First two calls should fail and open circuit
        try:
            result = self.failing_external_service()
        except Exception:
            # Explicitly record the failure to the circuit breaker
            self.breaker.record_failure()
        
        try:
            result = self.failing_external_service()
        except Exception:
            # Explicitly record the failure to the circuit breaker
            self.breaker.record_failure()
        
        assert self.breaker.is_open
        
        # Subsequent calls should be blocked until recovery - just check can_execute(), don't call the service
        for i in range(3):
            result = self.breaker.can_execute()
            if i < 2:  # First two attempts should be blocked while still failing
                assert result is False, f"Call {i+1} should be blocked"
        
        # Third attempt: circuit still open (only opened after 2 failures)
        result = self.breaker.can_execute()
        assert result is False
        
        # Wait for recovery (more than the 5 second threshold)
        time.sleep(6)
        
        # Trigger auto-check to close circuit
        self.breaker.cleanup()
        
        assert not self.breaker.is_open



if __name__ == "__main__":
    pytest.main([__file__, "-v"])
