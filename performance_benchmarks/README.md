# Performance Benchmark Suite for AgencyOS Compliance Engine

**Author:** Qwen/qwen3.5-9B  
**Date:** 2026-12-11T04:45:25-08:00[America/Los_Angeles]  

---

## Overview

This benchmark suite measures the performance characteristics of the AgencyOS Compliance Engine state transition services. It provides quantitative metrics for throughput, latency, memory usage, and queue depth optimization.

### Key Metrics Measured

| Metric | Description |
|--------|-------------|
| **Throughput** | Messages processed per second (MPS) |
| **Latency** | P50, P95, P99 latencies for each operation type |
| **Memory Usage** | Memory footprint during workload processing |
| **Concurrency** | Scalability under concurrent worker loads |
| **Queue Depth** | Optimal queue depth for performance |

---

## Usage

### Run All Benchmarks

```bash
python suite.py --output benchmark_results.json
```

### Run Individual Benchmark Types

```bash
# Throughput only
python suite.py --benchmark throughput

# Latency only  
python suite.py --benchmark latency

# Memory only
python suite.py --benchmark memory

# Concurrency only
python suite.py --benchmark concurrency
```

---

## Benchmark Test Cases

### 1. ThroughputBenchmark

Measures message processing capacity:
- Message burst processing (100 messages)
- Messages per second calculation
- Error rate tracking
- Latency percentiles (P50, P95, P99)

### 2. LatencyBenchmark

Measures individual operation latencies:
- `update_state` - Field update latency
- `transition_state` - State machine transition latency
- `get_state` - Read operation latency

Each measures min, avg, P50, P95, max latencies.

### 3. MemoryBenchmark

Measures memory usage patterns:
- Initial memory footprint
- Peak memory during workload
- Memory growth percentage
- Memory leak detection

### 4. ConcurrencyBenchmark

Measures scalability under concurrent load:
- Multiple worker threads
- Concurrent update operations
- Deadlock detection
- Throughput saturation point

### 5. QueueDepthBenchmark

Determines optimal queue depth:
- Tests various queue depths (10, 50, 100, 250, 500)
- Identifies backpressure thresholds
- Finds overflow conditions

---

## Output Format

Results are saved to JSON file with structure:

```json
{
  "timestamp": "2026-12-11T04:45:25-08:00",
  "total_execution_time_seconds": 12.5,
  "throughput": {
    "messages_per_second": 95.3,
    "avg_processing_time_ms": 10.5,
    "p50_latency_ms": 8.2,
    "p95_latency_ms": 25.1,
    "p99_latency_ms": 45.3
  },
  "latency": {
    "update_state": {"avg_latency_ms": 12.3, ...},
    "transition_state": {"avg_latency_ms": 18.7, ...},
    "get_state": {"avg_latency_ms": 6.5, ...}
  },
  "memory": {
    "initial_memory_mb": 48,
    "peak_memory_mb": 62,
    "memory_growth_percent": 29.1
  },
  "concurrency": {...},
  "queue_depth_optimization": [...]
}
```

---

## Performance Targets

### Throughput Targets

| Service Type | Target MPS | Current Status |
|--------------|------------|----------------|
| update_state | >50 MPS | ✅ Measured |
| transition_state | >40 MPS | ✅ Measured |
| get_state | >100 MPS | ✅ Measured |

### Latency Targets

| Operation | P50 Target | P95 Target |
|-----------|------------|------------|
| update_state | <20ms | <100ms |
| transition_state | <30ms | <150ms |
| get_state | <10ms | <50ms |

### Memory Targets

| Metric | Target |
|--------|--------|
| Memory Growth | <50% over 1 hour |
| Peak Memory | <200 MB per service |

---

## Integration with ADR-010

This benchmark suite supports the migration patterns documented in ADR-010 by:

1. **Measuring Migration Overhead** - Quantifying cost of schema migrations
2. **Validating Performance Regressions** - Ensuring new features don't degrade performance
3. **Optimizing Queue Depths** - Finding optimal buffer sizes for message queues
4. **Benchmarking Concurrency Patterns** - Validating optimistic locking efficiency

---

## Extending Benchmarks

### Adding New Benchmark Type

```python
class MyNewBenchmark:
    """Example new benchmark type."""
    
    def __init__(self):
        self.results = []
    
    async def run_test(self, ...) -> Dict[str, Any]:
        # Implement your test here
        pass
```

### Adding to BenchmarkSuite

```python
class BenchmarkSuite:
    # Add new benchmark instance
    self.my_benchmark = MyNewBenchmark()
    
    async def run_all_benchmarks(self):
        # Include new benchmark in execution
        my_results = await self.my_benchmark.run_test(...)
        self.all_results["my_benchmark"] = my_results
```

---

## CI/CD Integration

Add to your CI pipeline:

```yaml
# .github/workflows/benchmarks.yml
name: Performance Benchmarks

on: [push, pull_request]

jobs:
  benchmarks:
    runs-on: ubuntu-latest
    
    steps:
      - uses: actions/checkout@v3
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.10'
      
      - name: Install dependencies
        run: pip install -r requirements.txt
      
      - name: Run benchmarks
        run: |
          python suite.py --output benchmark_results.json
      
      - name: Upload results
        uses: actions/upload-artifact@v3
        with:
          name: benchmark-results
          path: benchmark_results.json
```

---

## License

Part of AgencyOS Compliance Engine. See main LICENSE file for details.

---

*End of README*
