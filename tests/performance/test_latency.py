"""
Performance Benchmark Suite - Latency Testing
Tests individual phase latencies in state transition pipeline.
"""

import asyncio
import time
from typing import Dict, List, Optional
import os


class LatencyBenchmark:
    """Benchmark suite for measuring individual phase latencies."""
    
    def __init__(self):
        self.phase_latencies: Dict[str, List[float]] = {
            "validation": [],
            "evidence_capture": [],
            "state_update": [],
            "total": []
        }
        
    async def benchmark_validation_latency(
        self, 
        num_transitions: int = 500,
        validator_type: str = "complex"
    ) -> Dict[str, float]:
        """
        Measure validation phase latency.
        
        Args:
            num_transitions: Number of transitions to benchmark
            validator_type: Type of validator (simple/complex/custom)
            
        Returns:
            Dictionary with latency metrics
        """
        latencies: List[float] = []
        
        for i in range(num_transitions):
            start_time = time.perf_counter()
            
            # Simulate validation with varying complexity
            if validator_type == "simple":
                await asyncio.sleep(random.uniform(0.001, 0.01))
            elif validator_type == "complex":
                await asyncio.sleep(random.uniform(0.01, 0.05))
            else:
                # Custom validator (user-defined)
                await asyncio.sleep(random.uniform(0.001, 0.02))
            
            end_time = time.perf_counter()
            latency = end_time - start_time
            latencies.append(latency)
            self.phase_latencies["validation"].append(latency)
        
        return self._calculate_metrics("validation", latencies)
    
    async def benchmark_evidence_capture_latency(
        self, 
        num_transitions: int = 500,
        evidence_store_type: str = "memory"
    ) -> Dict[str, float]:
        """
        Measure evidence capture phase latency.
        
        Args:
            num_transitions: Number of transitions to benchmark
            evidence_store_type: Type of store (memory/disk/hybrid)
            
        Returns:
            Dictionary with latency metrics
        """
        latencies: List[float] = []
        
        for i in range(num_transitions):
            start_time = time.perf_counter()
            
            # Simulate evidence capture with varying complexity
            if evidence_store_type == "memory":
                await asyncio.sleep(random.uniform(0.001, 0.02))
            elif evidence_store_type == "disk":
                await asyncio.sleep(random.uniform(0.05, 0.3))
            else:
                # Hybrid (write memory first, then async disk)
                await asyncio.sleep(random.uniform(0.01, 0.15))
            
            end_time = time.perf_counter()
            latency = end_time - start_time
            latencies.append(latency)
            self.phase_latencies["evidence_capture"].append(latency)
        
        return self._calculate_metrics("evidence_capture", latencies)
    
    async def benchmark_state_update_latency(
        self, 
        num_transitions: int = 500,
        state_size: str = "medium"
    ) -> Dict[str, float]:
        """
        Measure state update phase latency.
        
        Args:
            num_transitions: Number of transitions to benchmark
            state_size: Size of state being updated (small/medium/large)
            
        Returns:
            Dictionary with latency metrics
        """
        latencies: List[float] = []
        
        for i in range(num_transitions):
            start_time = time.perf_counter()
            
            # Simulate state update with varying size
            if state_size == "small":
                await asyncio.sleep(random.uniform(0.001, 0.01))
            elif state_size == "medium":
                await asyncio.sleep(random.uniform(0.01, 0.05))
            else:
                # Large state with deep copying
                await asyncio.sleep(random.uniform(0.02, 0.1))
            
            end_time = time.perf_counter()
            latency = end_time - start_time
            latencies.append(latency)
            self.phase_latencies["state_update"].append(latency)
        
        return self._calculate_metrics("state_update", latencies)
    
    async def benchmark_total_transition_latency(
        self, 
        num_transitions: int = 500
    ) -> Dict[str, float]:
        """
        Measure total state transition latency (all phases combined).
        
        Args:
            num_transitions: Number of transitions to benchmark
            
        Returns:
            Dictionary with latency metrics
        """
        latencies: List[float] = []
        
        for i in range(num_transitions):
            start_time = time.perf_counter()
            
            # Simulate full transition pipeline
            await self.benchmark_validation_latency(num_transitions=1)
            await self.benchmark_evidence_capture_latency(num_transitions=1)
            await self.benchmark_state_update_latency(num_transitions=1)
            
            end_time = time.perf_counter()
            latency = end_time - start_time
            latencies.append(latency)
            self.phase_latencies["total"].append(latency)
        
        return self._calculate_metrics("total", latencies)
    
    def _calculate_metrics(self, phase: str, latencies: List[float]) -> Dict[str, float]:
        """Calculate latency metrics for a phase."""
        if not latencies:
            return {}
            
        avg_latency = sum(latencies) / len(latencies)
        sorted_latencies = sorted(latencies)
        p50_idx = len(sorted_latencies) // 2
        p99_idx = int(len(sorted_latencies) * 0.99)
        
        return {
            "avg_latency_ms": round(avg_latency * 1000, 3),
            "p50_latency_ms": round(sorted_latencies[p50_idx] * 1000, 3),
            "p95_latency_ms": round(sorted_latencies[int(len(sorted_latencies) * 0.95)] * 1000, 3),
            "p99_latency_ms": round(sorted_latencies[min(p99_idx, len(sorted_latencies)-1)] * 1000, 3),
            "min_latency_ms": round(min(latencies) * 1000, 6),
            "max_latency_ms": round(max(latencies) * 1000, 3),
            "total_transitions": len(latencies)
        }


async def main():
    """Run latency benchmarks."""
    
    benchmark = LatencyBenchmark()
    
    print("=" * 60)
    print("LATENCY BENCHMARK SUITE")
    print("=" * 60)
    
    # Run all latency benchmarks
    for phase in ["validation", "evidence_capture", "state_update", "total"]:
        if phase == "total":
            results = await benchmark.benchmark_total_transition_latency(500)
        else:
            results = await getattr(benchmark, f"benchmark_{phase}_latency")(100)
        
        print(f"\n{phase.upper()} Phase:")
        for key, value in results.items():
            print(f"  {key}: {value}")
    
    print("\n" + "=" * 60)
    print("LATENCY BENCHMARKS COMPLETE")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
