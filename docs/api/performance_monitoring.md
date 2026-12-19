# Performance Monitoring API Guide

## Overview
The Performance Monitoring system provides comprehensive observability with Prometheus metrics, Grafana dashboards, and circuit breakers. Implements ADR-022 (Performance Characteristics & Benchmarks).

## Quick Start

### Installation
```python
from src.metrics.performance_metrics import PerformanceTracker, CircuitBreaker
from src.monitoring.performance_monitor import PrometheusMetricsExporter, GrafanaDashboardConfig
from src.monitoring.latency_tracker import LatencyTracker

# Create instances
tracker = PerformanceTracker()
breaker = CircuitBreaker(failure_threshold=5, recovery_timeout_seconds=60)
exporter = PrometheusMetricsExporter(registry_name="agencyos_performance")
latency_tracker = LatencyTracker()
```

### Using Performance Tracker
```python
from src.metrics.performance_metrics import PerformanceTracker

tracker = PerformanceTracker()

# Track an operation with decorator
@tracker.track_operation("process_state_transition")
def process_state_transition(state_data):
    # Your state transition logic here
    time.sleep(0.1)  # Simulate work
    return {"status": "processed"}

result = process_state_transition({"from": "pending", "to": "completed"})
print(result)
```

### Using Context Manager for Tracking
```python
from src.monitoring.latency_tracker import LatencyTracker

tracker = LatencyTracker()

with tracker.track_context("database_query"):
    # Your database query logic here
    time.sleep(0.05)  # Simulate DB query
    result = fetch_data_from_database()

# Automatically records latency when exiting context
```

### Circuit Breaker Pattern
```python
from src.metrics.performance_metrics import CircuitBreaker

breaker = CircuitBreaker(failure_threshold=3, recovery_timeout_seconds=30)

def call_external_service():
    if not breaker.can_execute():
        raise Exception("Circuit breaker is open - service unavailable")
    
    try:
        # Your external service call here
        return external_service_call()
    except Exception as e:
        breaker.record_failure()
        raise
    
    # On success
    breaker.record_success()
```

### Prometheus Exporter
```python
from src.monitoring.performance_monitor import PrometheusMetricsExporter

exporter = PrometheusMetricsExporter(registry_name="agencyos_performance")

# Register metrics
exporter.register_metric("state_transition_duration", 125.5, {"operation": "process_state"})
exporter.register_metric("auth_duration", 45.2, {"operation": "verify_identity"})

# Get metrics in Prometheus format
prometheus_format = exporter.export_to_prometheus()
print(prometheus_format)
```

## API Reference

### PerformanceTracker Methods

#### `track_operation(operation_name)`
Decorator for tracking operation performance.

**Parameters:**
- `operation_name` (str): Name of the operation being tracked

**Returns:** Decorator function

**Example:**
```python
@tracker.track_operation("user_authentication")
def authenticate_user(user_id, password):
    return verify_credentials(user_id, password)
```

#### `track_context(operation_name)`
Context manager for tracking latency.

**Parameters:**
- `operation_name` (str): Name of the operation

**Returns:** Context manager object

**Example:**
```python
with tracker.track_context("file_upload"):
    upload_file_to_storage(file_data)
```

#### `get_operation_stats(operation_name)`
Get statistics for a specific operation.

**Parameters:**
- `operation_name` (str): Operation name

**Returns:** dict with statistics
```python
{
    "operation_name": str,
    "count": int,
    "avg_duration_ms": float,
    "min_duration_ms": float,
    "max_duration_ms": float,
    "p95_duration_ms": float,
    "success_rate": float
}
```

### CircuitBreaker Methods

#### `can_execute()`
Check if operation can be executed (circuit is closed).

**Returns:** bool - True if execution allowed

#### `record_success()`
Record a successful operation. Resets failure count.

#### `record_failure()`
Record a failed operation. Opens circuit if threshold reached.

#### `get_status()`
Get current circuit breaker status.

**Returns:** dict with status info
```python
{
    "is_open": bool,
    "failures": int,
    "failure_threshold": int,
    "recovery_timeout_seconds": int
}
```

## Grafana Dashboard Integration

### Loading Dashboard
```python
from src.monitoring.performance_monitor import GrafanaDashboardConfig

config = GrafanaDashboardConfig()

# Add panels for your metrics
config.add_panel(
    title="State Transition Latency",
    metric_name="state_transition_duration",
    y_axis_label="milliseconds"
)

config.add_panel(
    title="Authentication Latency",
    metric_name="auth_duration",
    y_axis_label="milliseconds"
)

# Get dashboard configuration
dashboard_config = config.get_dashboard_config()
print(dashboard_config)
```

### Importing to Grafana
1. Save `dashboard_config` to a JSON file
2. In Grafana, go to Dashboard → Import
3. Upload the JSON file
4. Select Prometheus datasource
5. Click "Import"

## Performance Budgets

### Setting Up Budgets
```python
from src.monitoring.performance_monitor import PerformanceBudget

budget = PerformanceBudget()

# Check if operation stayed within budget
result = budget.check_budget("state_transition", duration_ms=150)

if not result["within_budget"]:
    print(f"Budget exceeded! Duration: {result['duration_ms']}ms")
    print(f"Max allowed: {result['budget_max_ms']}ms")
```

## Monitoring Best Practices

1. **Track critical paths** - Focus on state transitions, authentication, token validation
2. **Set appropriate budgets** - Start conservative, adjust based on baseline metrics
3. **Monitor circuit breakers** - Watch for frequent opens indicating service issues
4. **Review p95 latencies** - Focus on tail latency for user experience
5. **Correlate with business metrics** - Link performance to SLA compliance

## Related Documentation
- [Security Foundation Guide](../guides/security-foundation.md)
- [Compliance Data Retention Guide](../guides/compliance-retention.md)
