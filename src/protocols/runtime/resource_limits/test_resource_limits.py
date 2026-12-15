"""
Tests for Resource Limits & Execution Guardrails -- WQ-364.

Coverage:
  - ResourceLimitsConfig: validation of each field
  - ResourceLimitsEnforcer.evaluate_payload / check_payload
  - ResourceLimitsEnforcer.evaluate_execution_time / check_execution_time
  - ResourceLimitsEnforcer.evaluate_memory / check_memory
  - ResourceViolation carries correct result artifact
  - Boundary values (exactly at limit are allowed; one above are denied)
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.resource_limits import (
    ResourceCheckResult,
    ResourceLimitsConfig,
    ResourceLimitsEnforcer,
    ResourceViolation,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def config() -> ResourceLimitsConfig:
    return ResourceLimitsConfig(
        max_payload_bytes=1_024,       # 1 KiB
        max_execution_seconds=5.0,
        max_memory_bytes=65_536,       # 64 KiB
    )


@pytest.fixture()
def enforcer(config: ResourceLimitsConfig) -> ResourceLimitsEnforcer:
    return ResourceLimitsEnforcer(config)


# ---------------------------------------------------------------------------
# ResourceLimitsConfig validation
# ---------------------------------------------------------------------------

class TestResourceLimitsConfigValidation:
    def test_valid_config_constructs(self) -> None:
        cfg = ResourceLimitsConfig(
            max_payload_bytes=1,
            max_execution_seconds=0.001,
            max_memory_bytes=1,
        )
        assert cfg.max_payload_bytes == 1

    def test_zero_payload_bytes_raises(self) -> None:
        with pytest.raises(ValueError, match="max_payload_bytes must be >= 1"):
            ResourceLimitsConfig(
                max_payload_bytes=0,
                max_execution_seconds=5.0,
                max_memory_bytes=1024,
            )

    def test_negative_payload_bytes_raises(self) -> None:
        with pytest.raises(ValueError, match="max_payload_bytes must be >= 1"):
            ResourceLimitsConfig(
                max_payload_bytes=-1,
                max_execution_seconds=5.0,
                max_memory_bytes=1024,
            )

    def test_zero_execution_seconds_raises(self) -> None:
        with pytest.raises(ValueError, match="max_execution_seconds must be > 0"):
            ResourceLimitsConfig(
                max_payload_bytes=1024,
                max_execution_seconds=0.0,
                max_memory_bytes=1024,
            )

    def test_negative_execution_seconds_raises(self) -> None:
        with pytest.raises(ValueError, match="max_execution_seconds must be > 0"):
            ResourceLimitsConfig(
                max_payload_bytes=1024,
                max_execution_seconds=-1.0,
                max_memory_bytes=1024,
            )

    def test_zero_memory_bytes_raises(self) -> None:
        with pytest.raises(ValueError, match="max_memory_bytes must be >= 1"):
            ResourceLimitsConfig(
                max_payload_bytes=1024,
                max_execution_seconds=5.0,
                max_memory_bytes=0,
            )


# ---------------------------------------------------------------------------
# Payload enforcement
# ---------------------------------------------------------------------------

class TestPayloadEnforcement:
    def test_payload_within_limit_allowed(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_payload(512)
        assert result.allowed is True
        assert result.dimension == "payload"
        assert result.measured == 512.0
        assert result.limit == 1024.0

    def test_payload_at_exact_limit_allowed(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_payload(1_024)
        assert result.allowed is True

    def test_payload_one_byte_over_limit_denied(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_payload(1_025)
        assert result.allowed is False
        assert result.dimension == "payload"

    def test_payload_check_passes_within_limit(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.check_payload(100)
        assert result.allowed is True

    def test_payload_check_raises_when_exceeded(self, enforcer: ResourceLimitsEnforcer) -> None:
        with pytest.raises(ResourceViolation) as exc_info:
            enforcer.check_payload(2_000)
        assert exc_info.value.result.dimension == "payload"
        assert exc_info.value.result.allowed is False

    def test_payload_violation_message_contains_dimension(self, enforcer: ResourceLimitsEnforcer) -> None:
        with pytest.raises(ResourceViolation) as exc_info:
            enforcer.check_payload(9_999)
        assert "payload" in str(exc_info.value)

    def test_zero_byte_payload_allowed(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_payload(0)
        assert result.allowed is True

    def test_very_large_payload_denied(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_payload(10_000_000)
        assert result.allowed is False


# ---------------------------------------------------------------------------
# Execution time enforcement
# ---------------------------------------------------------------------------

class TestExecutionTimeEnforcement:
    def test_execution_within_budget_allowed(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_execution_time(2.5)
        assert result.allowed is True
        assert result.dimension == "execution_time"
        assert result.measured == 2.5
        assert result.limit == 5.0

    def test_execution_at_exact_limit_allowed(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_execution_time(5.0)
        assert result.allowed is True

    def test_execution_one_ms_over_limit_denied(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_execution_time(5.001)
        assert result.allowed is False
        assert result.dimension == "execution_time"

    def test_execution_check_passes_within_budget(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.check_execution_time(1.0)
        assert result.allowed is True

    def test_execution_check_raises_when_exceeded(self, enforcer: ResourceLimitsEnforcer) -> None:
        with pytest.raises(ResourceViolation) as exc_info:
            enforcer.check_execution_time(10.0)
        assert exc_info.value.result.dimension == "execution_time"
        assert exc_info.value.result.allowed is False

    def test_execution_violation_message_contains_dimension(self, enforcer: ResourceLimitsEnforcer) -> None:
        with pytest.raises(ResourceViolation) as exc_info:
            enforcer.check_execution_time(999.0)
        assert "execution_time" in str(exc_info.value)

    def test_zero_elapsed_time_allowed(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_execution_time(0.0)
        assert result.allowed is True


# ---------------------------------------------------------------------------
# Memory enforcement
# ---------------------------------------------------------------------------

class TestMemoryEnforcement:
    def test_memory_within_limit_allowed(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_memory(32_768)
        assert result.allowed is True
        assert result.dimension == "memory"
        assert result.measured == 32_768.0
        assert result.limit == 65_536.0

    def test_memory_at_exact_limit_allowed(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_memory(65_536)
        assert result.allowed is True

    def test_memory_one_byte_over_limit_denied(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_memory(65_537)
        assert result.allowed is False
        assert result.dimension == "memory"

    def test_memory_check_passes_within_limit(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.check_memory(1_000)
        assert result.allowed is True

    def test_memory_check_raises_when_exceeded(self, enforcer: ResourceLimitsEnforcer) -> None:
        with pytest.raises(ResourceViolation) as exc_info:
            enforcer.check_memory(200_000)
        assert exc_info.value.result.dimension == "memory"
        assert exc_info.value.result.allowed is False

    def test_memory_violation_message_contains_dimension(self, enforcer: ResourceLimitsEnforcer) -> None:
        with pytest.raises(ResourceViolation) as exc_info:
            enforcer.check_memory(1_000_000)
        assert "memory" in str(exc_info.value)

    def test_zero_memory_allowed(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_memory(0)
        assert result.allowed is True


# ---------------------------------------------------------------------------
# ResourceCheckResult structure
# ---------------------------------------------------------------------------

class TestResourceCheckResultStructure:
    def test_result_is_frozen(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_payload(10)
        with pytest.raises((AttributeError, TypeError)):
            result.allowed = False  # type: ignore[misc]

    def test_result_has_all_fields(self, enforcer: ResourceLimitsEnforcer) -> None:
        result = enforcer.evaluate_payload(10)
        assert hasattr(result, "allowed")
        assert hasattr(result, "dimension")
        assert hasattr(result, "measured")
        assert hasattr(result, "limit")
        assert hasattr(result, "reason")


# ---------------------------------------------------------------------------
# ResourceViolation exception
# ---------------------------------------------------------------------------

class TestResourceViolation:
    def test_violation_is_exception(self) -> None:
        result = ResourceCheckResult(
            allowed=False,
            dimension="payload",
            measured=2000.0,
            limit=1024.0,
            reason="exceeded",
        )
        exc = ResourceViolation(result)
        assert isinstance(exc, Exception)

    def test_violation_carries_result(self) -> None:
        result = ResourceCheckResult(
            allowed=False,
            dimension="memory",
            measured=200_000.0,
            limit=65_536.0,
            reason="memory exceeded",
        )
        exc = ResourceViolation(result)
        assert exc.result is result

    def test_violation_str_contains_dimension(self) -> None:
        result = ResourceCheckResult(
            allowed=False,
            dimension="execution_time",
            measured=60.0,
            limit=5.0,
            reason="time exceeded",
        )
        exc = ResourceViolation(result)
        assert "execution_time" in str(exc)
