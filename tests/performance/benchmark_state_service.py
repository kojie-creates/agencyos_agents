"""
Performance benchmarks for StateService message processing.
Tests high-volume scenarios and latency measurements.
"""

import asyncio
import time
from typing import cast
from unittest.mock import AsyncMock, MagicMock

from src.core.exceptions import ComplianceValidationError
from src.contracts.agencyos_contracts import AgencyOSMessageEnvelope
from src.services.state_service.StateService import StateService


def create_benchmark_database():
    """Create a mock database optimized for benchmarking."""

    async def mock_fetch_rules(*args):
        return []

    async def mock_resource_exists(*args):
        return True

    mock_db = MagicMock()
    mock_db.fetch_rules = AsyncMock(side_effect=mock_fetch_rules)
    mock_db.resource_exists = AsyncMock(side_effect=mock_resource_exists)

    class BenchmarkTransactionContext:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            if exc_type is not None:
                print(
                    f"  [ROLLBACK] Transaction rolled back due to {exc_type.__name__}"
                )
            return False

        def commit(self):
            return True

        def rollback(self):
            return True

    async def mock_begin():
        return BenchmarkTransactionContext()

    begin_count = 0
    commit_count = 0
    rollback_count = 0

    async def mock_commit():
        nonlocal commit_count
        commit_count += 1
        return True

    async def mock_rollback():
        nonlocal rollback_count
        rollback_count += 1
        return True

    async def mock_execute(sql, *args):
        return MagicMock()

    mock_db.begin_transaction = AsyncMock(side_effect=mock_begin)
    mock_db.commit_transaction = AsyncMock(side_effect=mock_commit)
    mock_db.rollback_transaction = AsyncMock(side_effect=mock_rollback)
    mock_db.execute = mock_execute

    return mock_db


def create_benchmark_service(validator_type="PASS"):
    """Create a benchmark-ready StateService."""

    mock_db = create_benchmark_database()
    service = StateService(mock_db)

    if validator_type == "PASS":
        validator = MagicMock()

        async def validate_pass(envelope, payload):
            return type(
                "MockReport",
                (),
                {"is_compliant": True, "violations": [], "warnings": []},
            )()

        validator.validate_message = AsyncMock(side_effect=validate_pass)
    else:
        validator = MagicMock()

        async def validate_fail(envelope, payload):
            return type(
                "MockReport",
                (),
                {
                    "is_compliant": False,
                    "violations": [{"field": "test", "detail": "validation failed"}],
                    "warnings": [],
                },
            )()

        validator.validate_message = AsyncMock(side_effect=validate_fail)

    service.inject_validator(validator)

    mock_evidence = MagicMock()

    async def mock_store(**kwargs):
        receipt = MagicMock()
        receipt.receipt_uuid = f"receipt-{kwargs.get('correlation_id', 'test')}"
        return receipt

    mock_evidence.store_evidence = AsyncMock(side_effect=mock_store)
    service.inject_evidence(mock_evidence)

    async def mock_commit(*args, **kwargs):
        envelope = args[0] if len(args) > 0 else kwargs.get("envelope", MagicMock())
        return {"status": "COMPLETED", "entity_type": "user"}

    service._commit_state = AsyncMock(side_effect=mock_commit)

    return service


def create_benchmark_envelope(correlation_id):
    """Create a benchmark envelope."""
    return AgencyOSMessageEnvelope(
        envelope_version="v1.0",
        message_id=f"benchmark-{correlation_id}",
        correlation_id=correlation_id,
        from_service="BenchmarkRunner",
        to_service="StateService",
        created_at="2026-12-03T00:00:00Z",
    )


async def benchmark_successful_processing():
    """Benchmark successful message processing latency."""

    print("\n" + "=" * 70)
    print("BENCHMARK: Successful Message Processing (Happy Path)")
    print("=" * 70)

    service = create_benchmark_service(validator_type="PASS")

    payload = {"entity_id": "test-user", "proposed_state": {"status": "ACTIVE"}}
    envelope = cast("MessageEnvelope", create_benchmark_envelope("benchmark-warmup"))

    await service.process_message(envelope, payload)
    print("  [WARMUP] Completed")

    num_runs = 100
    total_time = 0

    for i in range(num_runs):
        start = time.perf_counter()
        await service.process_message(envelope, payload)
        elapsed = time.perf_counter() - start
        total_time += elapsed

    avg_time = total_time / num_runs * 1000

    print(f"\n  Results:")
    print(f"  [PASS] Total runs: {num_runs}")
    print(f"  [PASS] Average latency: {avg_time:.3f} ms")
    print(f"  [PASS] Throughput: {num_runs/avg_time:.0f} msg/sec")


async def benchmark_failure_path():
    """Benchmark validation failure path."""

    print("\n" + "=" * 70)
    print("BENCHMARK: Validation Failure Path (Rollback)")
    print("=" * 70)

    service = create_benchmark_service(validator_type="FAIL")

    payload = {"entity_id": None, "proposed_state": {"status": "ACTIVE"}}
    envelope = create_benchmark_envelope("benchmark-fail-warmup")

    await service.process_message(envelope, payload)
    print("  [WARMUP] Completed (rollback occurred)")

    num_runs = 100
    total_time = 0

    for i in range(num_runs):
        start = time.perf_counter()
        try:
            await service.process_message(envelope, payload)
        except ComplianceValidationError:
            pass
        elapsed = time.perf_counter() - start
        total_time += elapsed

    avg_time = total_time / num_runs * 1000

    print(f"\n  Results:")
    print(f"  [FAIL] Total runs: {num_runs}")
    print(f"  [FAIL] Average latency (incl. rollback): {avg_time:.3f} ms")
    print(f"  [FAIL] Throughput: {num_runs/avg_time:.0f} msg/sec")


async def benchmark_concurrent_processing():
    """Benchmark concurrent message processing."""

    print("\n" + "=" * 70)
    print("BENCHMARK: Concurrent Message Processing (Async)")
    print("=" * 70)

    service = create_benchmark_service(validator_type="PASS")

    payloads = [
        {"entity_id": f"user-{i}", "proposed_state": {"status": "ACTIVE"}}
        for i in range(50)
    ]
    envelopes = [
        create_benchmark_envelope(f"benchmark-concurrent-{i}") for i in range(50)
    ]

    await asyncio.gather(
        *[service.process_message(envelopes[i], payloads[i]) for i in range(10)]
    )
    print("  [WARMUP] Completed (10 messages)")

    start = time.perf_counter()
    results = await asyncio.gather(
        *[
            service.process_message(envelopes[i], payloads[i])
            for i in range(10, len(envelopes))
        ]
    )
    elapsed = time.perf_counter() - start

    print(f"\n  Results:")
    print(f"  [PASS] Messages processed: {len(results)}")
    print(f"  [PASS] Total elapsed: {elapsed:.3f} s")
    print(f"  [PASS] Concurrent throughput: {len(results)/elapsed:.0f} msg/sec")


async def benchmark_large_payload():
    """Benchmark processing with large payload data."""

    print("\n" + "=" * 70)
    print("BENCHMARK: Large Payload Processing (10KB)")
    print("=" * 70)

    large_state = {f"field_{i}": "value_x_" * 50 for i in range(100)}
    payload = {
        "entity_id": "large-payload-test",
        "proposed_state": large_state,
        "proposed_state_diff": {"user": "test", "status": "ACTIVE"},
    }

    service = create_benchmark_service(validator_type="PASS")
    envelope = create_benchmark_envelope("benchmark-large")

    await service.process_message(envelope, payload)
    print("  [WARMUP] Completed")

    num_runs = 20
    total_time = 0

    for i in range(num_runs):
        start = time.perf_counter()
        await service.process_message(envelope, payload)
        elapsed = time.perf_counter() - start
        total_time += elapsed

    avg_time = total_time / num_runs * 1000

    print(f"\n  Results:")
    print(f"  [PASS] Payload size: ~10KB")
    print(f"  [PASS] Average latency: {avg_time:.3f} ms")
    print(f"  [PASS] Throughput: {num_runs/avg_time:.0f} msg/sec")


async def run_all_benchmarks():
    """Run all benchmark tests and summarize results."""

    print("\n" + "=" * 70)
    print("STATESERVICE PERFORMANCE BENCHMARKS - Sprint 2C Preparation")
    print("=" * 70)
    print("\nConfiguration:")
    print("  - Database: Mock (for isolated benchmarks)")
    print("  - Validator: PASS/FAIL scenarios tested separately")

    await benchmark_successful_processing()
    await benchmark_failure_path()
    await benchmark_concurrent_processing()
    await benchmark_large_payload()

    print("\n" + "=" * 70)
    print("BENCHMARK SUMMARY - COMPLETE ✅")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(run_all_benchmarks())
