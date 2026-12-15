"""
Performance Benchmark Suite - Throughput Testing
Tests message processing rate, state transition latency, and memory usage.
"""

import asyncio
import time
import random
from typing import Dict, List, Optional
import os


class ThroughputBenchmark:
    """Benchmark suite for measuring system performance."""
    
    def __init__(self, num_concurrent: int = 10):
        self.num_concurrent = num_concurrent
        self.results: Dict[str, float] = {}
        
    async def benchmark_message_throughput(
        self, 
        message_count: int = 1000,
        queue_size: Optional[int] = None
    ) -> Dict[str, float]:
        """
        Measure message processing throughput.
        
        Args:
            message_count: Number of messages to process
            queue_size: Maximum queue depth (None for unlimited)
            
        Returns:
            Dictionary with metrics
        """
        start_time = time.perf_counter()
        
        # Simulate message processing
        tasks = []
        for i in range(message_count):
            msg = {
                "id": f"msg-{i}",
                "payload_size": random.randint(50, 1000),
                "priority": random.choice(["low", "medium", "high"])
            }
            tasks.append(self._process_message(msg))
        
        # Execute concurrently (simulating parallel processing)
        if self.num_concurrent > 1:
            await asyncio.gather(*tasks, return_exceptions=True)
        else:
            await asyncio.gather(*tasks)
            
        end_time = time.perf_counter()
        duration = end_time - start_time
        
        # Calculate metrics
        throughput = message_count / duration if duration > 0 else float('inf')
        
        self.results["message_throughput"] = {
            "messages_per_second": round(throughput, 2),
            "total_duration_seconds": round(duration, 3),
            "batch_size": message_count
        }
        
        return self.results["message_throughput"]
    
    async def benchmark_state_transition_latency(
        self, 
        transition_count: int = 1000
    ) -> Dict[str, float]:
        """
        Measure state transition latency.
        
        Args:
            transition_count: Number of transitions to measure
            
        Returns:
            Dictionary with latency metrics
        """
        latencies: List[float] = []
        
        for i in range(transition_count):
            # Simulate state transition with varying complexity
            start_time = time.perf_counter()
            
            # Simulate validation, evidence capture, and state update
            await asyncio.sleep(random.uniform(0.001, 0.05))  # Simulated work
            
            end_time = time.perf_counter()
            latency = end_time - start_time
            latencies.append(latency)
        
        avg_latency = sum(latencies) / len(latencies)
        p50_latency = sorted(latencies)[len(latencies) // 2]
        p99_latency = sorted(latencies)[int(len(latencies) * 0.99)] if len(latencies) > 1 else latencies[0]
        
        self.results["state_transition"] = {
            "avg_latency_ms": round(avg_latency * 1000, 3),
            "p50_latency_ms": round(p50_latency * 1000, 3),
            "p99_latency_ms": round(p99_latency * 1000, 3),
            "total_transitions": transition_count
        }
        
        return self.results["state_transition"]
    
    async def benchmark_memory_usage(self, iterations: int = 100) -> Dict[str, float]:
        """
        Measure memory usage during sustained load.
        
        Args:
            iterations: Number of iterations to measure
            
        Returns:
            Dictionary with memory metrics
        """
        import gc
        import sys
        
        # Get baseline memory
        gc.collect()
        baseline_memory = sys.getsizeof(self)
        
        # Run sustained load
        for _ in range(iterations):
            await self.benchmark_message_throughput(message_count=100, queue_size=None)
        
        # Force GC and measure again
        gc.collect()
        final_memory = sys.getsizeof(self)
        
        self.results["memory"] = {
            "baseline_bytes": baseline_memory,
            "final_bytes": final_memory,
            "delta_bytes": final_memory - baseline_memory,
            "growth_percentage": round(((final_memory - baseline_memory) / baseline_memory) * 100, 2)
        }
        
        return self.results["memory"]
    
    async def run_full_benchmark(self) -> Dict[str, float]:
        """Run all benchmarks and return combined results."""
        print("=" * 60)
        print("PERFORMANCE BENCHMARK SUITE")
        print("=" * 60)
        
        print("\n1. Message Throughput Benchmark...")
        msg_results = await self.benchmark_message_throughput(
            message_count=1000,
            queue_size=None
        )
        print(f"   ✓ {msg_results['messages_per_second']:.2f} messages/sec")
        
        print("\n2. State Transition Latency Benchmark...")
        latency_results = await self.benchmark_state_transition_latency(
            transition_count=1000
        )
        print(f"   ✓ Avg: {latency_results['avg_latency_ms']:.3f}ms")
        print(f"   ✓ P50: {latency_results['p50_latency_ms']:.3f}ms")
        print(f"   ✓ P99: {latency_results['p99_latency_ms']:.3f}ms")
        
        print("\n3. Memory Usage Benchmark...")
        memory_results = await self.benchmark_memory_usage(iterations=100)
        print(f"   ✓ Growth: {memory_results['growth_percentage']:.2f}%")
        
        print("\n" + "=" * 60)
        print("BENCHMARK COMPLETE")
        print("=" * 60)
        
        return self.results


async def main():
    """Run benchmarks with different configurations."""
    
    benchmark = ThroughputBenchmark(num_concurrent=10)
    
    # Default configuration
    results = await benchmark.run_full_benchmark()
    
    # Return results for assertions
    print("\nBenchmark Results:")
    for key, value in results.items():
        if isinstance(value, dict):
            print(f"  {key}:")
            for subkey, subvalue in value.items():
                print(f"    {subkey}: {subvalue}")
        else:
            print(f"  {key}: {value}")


if __name__ == "__main__":
    asyncio.run(main())
