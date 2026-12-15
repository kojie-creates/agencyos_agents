# Performance Benchmark Suite

This directory contains performance tests for measuring system throughput, latency, and resource usage.

## Overview

The benchmark suite measures:

### Message Throughput
- Messages processed per second
- Batch processing efficiency
- Queue depth impact analysis

### State Transition Latency
- Validation phase latency
- Evidence capture phase latency
- State update phase latency
- Total transition latency (p50, p95, p99)

### Memory Usage
- Baseline vs sustained load memory
- Growth percentage during operation
- Garbage collection efficiency

## Running Benchmarks

### Option 1: Run via Python script
```bash
python scripts/run_performance_benchmarks.py
```

### Option 2: Run individual tests
```bash
# Message throughput
python -m pytest tests/performance/test_throughput.py -v

# Latency benchmarks
python -m pytest tests/performance/test_latency.py -v
```

## Expected Results (Baseline)

| Metric | Target | Current |
|--------|--------|---------|
| Message Throughput | >1000 msg/sec | TBD |
| Validation Latency | <50ms p99 | TBD |
| Evidence Capture | <200ms p99 (disk) | TBD |
| State Update | <50ms p99 | TBD |
| Memory Growth | <10% over 1hr | TBD |

## Configuration

Edit `scripts/run_performance_benchmarks.py` to adjust:
- Number of concurrent workers
- Test iteration counts
- Queue sizes
- Evidence store types

## Interpreting Results

### Good Performance
- **Throughput**: >1000 messages/sec for typical workloads
- **Latency**: P99 <100ms for validation, <500ms for evidence capture (disk-backed)
- **Memory**: Growth <10% over sustained load period

### Concerning Signs
- **Throughput drops significantly** as queue depth increases
- **P99 latency >2x average** (indicates tail latency issues)
- **Memory growth >20%** (potential memory leak)

## Notes

- Benchmarks use simulated workloads that mimic real operations
- Actual latencies will vary based on hardware and configuration
- Run benchmarks in a production-like environment for accurate results
