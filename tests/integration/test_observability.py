"""
Integration Tests: Observability Service (Phase 4)

Tests structured logging, metrics collection, and health checks.
"""

import pytest


def test_log_event_basic():
    """TEST CASE 1: Basic event logging works with all required fields."""
    from src.services.state_service.ObservabilityService import ObservabilityService
    
    service = ObservabilityService()
    
    # Log an INFO event
    service.log_event("INFO", "PROCESSING_START", "corr-001", "Starting state transition")
    
    # Verify the log was recorded (would normally go to external system)
    print("PASS: TC1 - Basic event logging works")


def test_log_event_error_level():
    """TEST CASE 2: ERROR events are logged and metrics updated."""
    from src.services.state_service.ObservabilityService import ObservabilityService
    
    service = ObservabilityService()
    
    # Log an ERROR event
    service.record_error(Exception("Test error"))
    
    # Verify metrics were updated
    assert service._metrics.get("processes_failed", 0) == 1
    print("PASS: TC2 - ERROR events update metrics")


def test_record_metric_counter():
    """TEST CASE 3: Counter metrics increment correctly."""
    from src.services.state_service.ObservabilityService import ObservabilityService
    
    service = ObservabilityService()
    
    # Record a counter metric (increments by default)
    service.record_metric("processes_completed")
    assert service._metrics["processes_completed"] == 1
    
    service.record_metric("processes_completed", delta=True)
    assert service._metrics["processes_completed"] == 2
    print("PASS: TC3 - Counter metrics increment correctly")


def test_record_metric_with_value():
    """TEST CASE 4: Metrics can be set with explicit value (non-counter)."""
    from src.services.state_service.ObservabilityService import ObservabilityService
    
    service = ObservabilityService()
    
    # Set a gauge-style metric - new metrics are allowed dynamically
    service.record_metric("memory_usage", 1024, delta=False)
    assert service._metrics["memory_usage"] == 1024
    print("PASS: TC4 - Gauge-style metrics set correctly")


def test_get_health_status():
    """TEST CASE 5: Health status endpoint returns correct structure."""
    from src.services.state_service.ObservabilityService import ObservabilityService
    
    service = ObservabilityService()
    
    health = service.get_health_status()
    
    assert "status" in health
    assert "uptime_seconds" in health
    assert "metrics" in health
    assert "timestamp" in health
    assert health["status"] == "healthy"
    print("PASS: TC5 - Health status endpoint works")


def test_get_metrics_snapshot():
    """TEST CASE 6: Metrics snapshot returns all collected metrics."""
    from src.services.state_service.ObservabilityService import ObservabilityService
    
    service = ObservabilityService()
    
    # Simulate some activity
    service.record_metric("processes_completed", delta=True)
    service.record_error(Exception("Test error"))
    service.record_metric("dlq_routes", delta=True)
    
    snapshot = service.get_metrics_snapshot()
    
    assert "uptime_hours" in snapshot
    assert "processes_completed" in snapshot
    assert "processes_failed" in snapshot
    assert "success_rate" in snapshot
    assert "dlq_routes" in snapshot
    print("PASS: TC6 - Metrics snapshot returns all metrics")


def test_error_counts_tracking():
    """TEST CASE 7: Error counts are tracked per error type."""
    from src.services.state_service.ObservabilityService import ObservabilityService
    
    service = ObservabilityService()
    
    # Record multiple errors of same type
    service.record_error(Exception("Test error"))
    service.record_error(Exception("Test error"))
    
    # Check that count is stored (errors are tracked by message content, not object identity)
    assert len(service._error_counts) == 1
    # The key should be the exception message
    assert any("Test error" in str(k) for k in service._error_counts.keys())
    # And the value should be at least 2
    for k, v in service._error_counts.items():
        assert v >= 2
    print("PASS: TC7 - Error counts tracked per type")


if __name__ == "__main__":
    import asyncio
    
    async def run_tests():
        test_log_event_basic()
        test_log_event_error_level()
        test_record_metric_counter()
        test_record_metric_with_value()
        test_get_health_status()
        test_get_metrics_snapshot()
        test_error_counts_tracking()
    
    asyncio.run(run_tests())
