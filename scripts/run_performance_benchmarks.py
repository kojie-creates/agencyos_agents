#!/usr/bin/env python3
"""
Performance Benchmark Runner
Runs all benchmark tests and outputs results in JSON format.
"""

import asyncio
import json
import sys
from typing import Dict, Any


def run_message_throughput() -> Dict[str, float]:
    """Run message throughput benchmarks."""
    from tests.performance.test_throughput import ThroughputBenchmark
    
    benchmark = ThroughputBenchmark(num_concurrent=10)
    
    async def run():
        return await benchmark.run_full_benchmark()
    
    return asyncio.run(run())


def run_latency_benchmarks() -> Dict[str, float]:
    """Run latency benchmarks."""
    from tests.performance.test_latency import LatencyBenchmark
    
    benchmark = LatencyBenchmark()
    
    async def run():
        results = {}
        
        # Validation latency
        results["validation"] = await benchmark.benchmark_validation_latency(500)
        
        # Evidence capture latency
        results["evidence_capture"] = await benchmark.benchmark_evidence_capture_latency(500)
        
        # State update latency
        results["state_update"] = await benchmark.benchmark_state_update_latency(500)
        
        # Total transition latency
        results["total_transition"] = await benchmark.benchmark_total_transition_latency(500)
        
        return results
    
    return asyncio.run(run())


def run_all_benchmarks() -> Dict[str, Any]:
    """Run all benchmarks and return combined results."""
    
    print("=" * 70)
    print("PERFORMANCE BENCHMARK SUITE")
    print("=" * 70)
    print()
    
    # Run message throughput benchmarks
    print("Running message throughput benchmarks...")
    throughput_results = run_message_throughput()
    print(f"  Message throughput: {throughput_results['message_throughput']['messages_per_second']:.2f} msgs/sec")
    
    # Run latency benchmarks
    print("\nRunning latency benchmarks...")
    latency_results = run_latency_benchmarks()
    
    for phase, metrics in latency_results.items():
        if metrics:
            avg_ms = metrics.get('avg_latency_ms', 0)
            p99_ms = metrics.get('p99_latency_ms', 0)
            print(f"  {phase}: avg={avg_ms:.3f}ms, p99={p99_ms:.3f}ms")
    
    # Combine results
    all_results = {
        "message_throughput": throughput_results.get("message_throughput", {}),
        "state_transition": throughput_results.get("state_transition", {}),
        "memory": throughput_results.get("memory", {}),
        "latency": latency_results
    }
    
    print("\n" + "=" * 70)
    print("BENCHMARKS COMPLETE")
    print("=" * 70)
    
    return all_results


def main():
    """Main entry point."""
    try:
        results = run_all_benchmarks()
        
        # Output as JSON for programmatic use
        print("\nJSON Output:")
        print(json.dumps(results, indent=2))
        
        return results
        
    except Exception as e:
        print(f"\nBenchmark error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
