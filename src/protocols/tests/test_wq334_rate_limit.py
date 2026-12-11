"""
Tests for WQ-334: Rate Limiting & Abuse Protection.

Covers:
  - Per-key allowed / throttled / blocked outcomes
  - Per-IP allowed / throttled / blocked outcomes
  - Burst pattern detection
  - Key+IP combined dimension reporting
  - RateLimitViolation raised by check()
  - RateLimitLog record, violations, and burst_events
  - WindowConfig validation guards
  - reset() clears state correctly
"""

import time
import pytest

from src.protocols.runtime.rate_limit import (
    RateLimiter,
    RateLimitDecision,
    RateLimitLog,
    RateLimitOutcome,
    RateLimitViolation,
    WindowConfig,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_key_only_limiter(
    max_requests: int = 5,
    burst_threshold: int = 4,
    block_threshold: int = 8,
    window_seconds: float = 60.0,
) -> RateLimiter:
    return RateLimiter(
        key_config=WindowConfig(
            window_seconds=window_seconds,
            max_requests=max_requests,
            burst_threshold=burst_threshold,
            block_threshold=block_threshold,
        )
    )


def make_key_ip_limiter(
    key_max: int = 5,
    ip_max: int = 10,
) -> RateLimiter:
    return RateLimiter(
        key_config=WindowConfig(
            window_seconds=60.0,
            max_requests=key_max,
            burst_threshold=key_max - 1,
            block_threshold=key_max + 3,
        ),
        ip_config=WindowConfig(
            window_seconds=60.0,
            max_requests=ip_max,
            burst_threshold=ip_max - 2,
            block_threshold=ip_max + 5,
        ),
    )


# ---------------------------------------------------------------------------
# WindowConfig validation
# ---------------------------------------------------------------------------

class TestWindowConfigValidation:
    def test_negative_window_raises(self):
        with pytest.raises(ValueError, match="window_seconds"):
            WindowConfig(window_seconds=-1.0, max_requests=10, burst_threshold=8, block_threshold=12)

    def test_zero_window_raises(self):
        with pytest.raises(ValueError, match="window_seconds"):
            WindowConfig(window_seconds=0.0, max_requests=10, burst_threshold=8, block_threshold=12)

    def test_max_requests_zero_raises(self):
        with pytest.raises(ValueError, match="max_requests"):
            WindowConfig(window_seconds=60.0, max_requests=0, burst_threshold=0, block_threshold=1)

    def test_burst_threshold_exceeds_max_raises(self):
        with pytest.raises(ValueError, match="burst_threshold"):
            WindowConfig(window_seconds=60.0, max_requests=5, burst_threshold=6, block_threshold=8)

    def test_block_threshold_below_max_raises(self):
        with pytest.raises(ValueError, match="block_threshold"):
            WindowConfig(window_seconds=60.0, max_requests=5, burst_threshold=4, block_threshold=4)

    def test_valid_config_creates_successfully(self):
        cfg = WindowConfig(window_seconds=60.0, max_requests=10, burst_threshold=8, block_threshold=15)
        assert cfg.max_requests == 10


# ---------------------------------------------------------------------------
# Per-key enforcement
# ---------------------------------------------------------------------------

class TestPerKeyEnforcement:
    def test_under_limit_is_allowed(self):
        limiter = make_key_only_limiter()
        for _ in range(5):
            d = limiter.evaluate("key-A")
        assert d.outcome == RateLimitOutcome.ALLOWED

    def test_over_max_is_throttled(self):
        limiter = make_key_only_limiter(max_requests=3, burst_threshold=3, block_threshold=10)
        for _ in range(4):
            d = limiter.evaluate("key-B")
        assert d.outcome == RateLimitOutcome.THROTTLED

    def test_over_block_threshold_is_blocked(self):
        limiter = make_key_only_limiter(max_requests=3, burst_threshold=2, block_threshold=5)
        for _ in range(6):
            d = limiter.evaluate("key-C")
        assert d.outcome == RateLimitOutcome.BLOCKED

    def test_different_keys_are_independent(self):
        limiter = make_key_only_limiter(max_requests=2, burst_threshold=2, block_threshold=5)
        for _ in range(3):
            limiter.evaluate("key-X")
        d = limiter.evaluate("key-Y")
        assert d.outcome == RateLimitOutcome.ALLOWED

    def test_decision_carries_correct_count(self):
        limiter = make_key_only_limiter(max_requests=10, burst_threshold=8, block_threshold=15)
        for i in range(3):
            d = limiter.evaluate("key-D")
        assert d.count == 3

    def test_decision_carries_correct_limit(self):
        limiter = make_key_only_limiter(max_requests=7, burst_threshold=5, block_threshold=10)
        d = limiter.evaluate("key-E")
        assert d.limit == 7

    def test_dimension_is_key(self):
        limiter = make_key_only_limiter()
        d = limiter.evaluate("key-F")
        assert d.dimension == "key"

    def test_caller_ip_is_none_when_ip_config_absent(self):
        limiter = make_key_only_limiter()
        d = limiter.evaluate("key-G", caller_ip="1.2.3.4")
        assert d.caller_ip is None


# ---------------------------------------------------------------------------
# Burst detection
# ---------------------------------------------------------------------------

class TestBurstDetection:
    def test_burst_detected_at_threshold(self):
        # burst_threshold=3, so 3rd request triggers burst
        limiter = make_key_only_limiter(
            max_requests=5, burst_threshold=3, block_threshold=8
        )
        d = None
        for _ in range(3):
            d = limiter.evaluate("burst-key")
        assert d.burst_detected is True

    def test_no_burst_below_threshold(self):
        limiter = make_key_only_limiter(
            max_requests=5, burst_threshold=4, block_threshold=8
        )
        d = None
        for _ in range(3):
            d = limiter.evaluate("no-burst-key")
        assert d.burst_detected is False

    def test_burst_note_in_reason(self):
        limiter = make_key_only_limiter(
            max_requests=5, burst_threshold=2, block_threshold=8
        )
        for _ in range(2):
            d = limiter.evaluate("burst-reason-key")
        assert "burst pattern detected" in d.reason


# ---------------------------------------------------------------------------
# Per-IP enforcement
# ---------------------------------------------------------------------------

class TestPerIPEnforcement:
    def test_ip_throttled_when_key_allowed(self):
        # key_max=100 so key stays allowed; ip_max=3 triggers throttle
        limiter = RateLimiter(
            key_config=WindowConfig(
                window_seconds=60.0, max_requests=100,
                burst_threshold=80, block_threshold=150
            ),
            ip_config=WindowConfig(
                window_seconds=60.0, max_requests=3,
                burst_threshold=3, block_threshold=10
            ),
        )
        for _ in range(4):
            d = limiter.evaluate("key-Z", caller_ip="10.0.0.1")
        assert d.outcome == RateLimitOutcome.THROTTLED
        assert d.dimension == "ip"

    def test_ip_none_skipped_when_ip_config_present(self):
        limiter = make_key_ip_limiter()
        # No IP provided; should still evaluate key only
        d = limiter.evaluate("key-noip", caller_ip=None)
        assert d.outcome == RateLimitOutcome.ALLOWED

    def test_caller_ip_recorded_when_ip_config_present(self):
        limiter = make_key_ip_limiter()
        d = limiter.evaluate("key-ip-rec", caller_ip="192.168.1.1")
        assert d.caller_ip == "192.168.1.1"


# ---------------------------------------------------------------------------
# Combined key+ip dimension
# ---------------------------------------------------------------------------

class TestCombinedDimension:
    def test_combined_dimension_when_both_exceeded(self):
        limiter = RateLimiter(
            key_config=WindowConfig(
                window_seconds=60.0, max_requests=2,
                burst_threshold=2, block_threshold=10
            ),
            ip_config=WindowConfig(
                window_seconds=60.0, max_requests=2,
                burst_threshold=2, block_threshold=10
            ),
        )
        for _ in range(3):
            d = limiter.evaluate("combo-key", caller_ip="1.1.1.1")
        assert d.dimension == "key+ip"


# ---------------------------------------------------------------------------
# check() raises RateLimitViolation
# ---------------------------------------------------------------------------

class TestCheckRaises:
    def test_check_allowed_returns_decision(self):
        limiter = make_key_only_limiter()
        d = limiter.check("safe-key")
        assert isinstance(d, RateLimitDecision)
        assert d.outcome == RateLimitOutcome.ALLOWED

    def test_check_throttled_raises(self):
        limiter = make_key_only_limiter(max_requests=2, burst_threshold=2, block_threshold=10)
        for _ in range(2):
            limiter.check("throttle-key")
        with pytest.raises(RateLimitViolation) as exc_info:
            limiter.check("throttle-key")
        assert exc_info.value.decision.outcome == RateLimitOutcome.THROTTLED

    def test_check_blocked_raises(self):
        limiter = make_key_only_limiter(max_requests=2, burst_threshold=2, block_threshold=3)
        for _ in range(3):
            try:
                limiter.check("block-key")
            except RateLimitViolation:
                pass
        with pytest.raises(RateLimitViolation) as exc_info:
            limiter.check("block-key")
        assert exc_info.value.decision.outcome == RateLimitOutcome.BLOCKED

    def test_violation_carries_decision(self):
        limiter = make_key_only_limiter(max_requests=1, burst_threshold=1, block_threshold=5)
        limiter.check("one-key")
        with pytest.raises(RateLimitViolation) as exc_info:
            limiter.check("one-key")
        assert exc_info.value.decision.caller_key == "one-key"


# ---------------------------------------------------------------------------
# reset()
# ---------------------------------------------------------------------------

class TestReset:
    def test_reset_all_clears_counts(self):
        limiter = make_key_only_limiter(max_requests=2, burst_threshold=2, block_threshold=5)
        for _ in range(3):
            limiter.evaluate("reset-key")
        limiter.reset()
        d = limiter.evaluate("reset-key")
        assert d.outcome == RateLimitOutcome.ALLOWED
        assert d.count == 1

    def test_reset_specific_key_clears_only_that_key(self):
        limiter = make_key_only_limiter(max_requests=2, burst_threshold=2, block_threshold=5)
        for _ in range(3):
            limiter.evaluate("key-to-reset")
        for _ in range(3):
            limiter.evaluate("key-to-keep")
        limiter.reset(caller_key="key-to-reset")
        d_reset = limiter.evaluate("key-to-reset")
        d_keep = limiter.evaluate("key-to-keep")
        assert d_reset.outcome == RateLimitOutcome.ALLOWED
        assert d_keep.outcome != RateLimitOutcome.ALLOWED


# ---------------------------------------------------------------------------
# RateLimitLog
# ---------------------------------------------------------------------------

class TestRateLimitLog:
    def _make_decision(self, outcome=RateLimitOutcome.ALLOWED, burst=False, key="k") -> RateLimitDecision:
        return RateLimitDecision(
            caller_key=key,
            caller_ip=None,
            outcome=outcome,
            dimension="key",
            count=1,
            limit=10,
            window_seconds=60.0,
            burst_detected=burst,
            timestamp="2026-01-01T00:00:00+00:00",
            reason="test",
        )

    def test_record_and_retrieve(self):
        log = RateLimitLog()
        d = self._make_decision()
        log.record(d)
        assert len(log.records()) == 1

    def test_violations_returns_non_allowed(self):
        log = RateLimitLog()
        log.record(self._make_decision(RateLimitOutcome.ALLOWED))
        log.record(self._make_decision(RateLimitOutcome.THROTTLED))
        log.record(self._make_decision(RateLimitOutcome.BLOCKED))
        viols = log.violations()
        assert len(viols) == 2
        assert all(v.outcome != RateLimitOutcome.ALLOWED for v in viols)

    def test_violations_filtered_by_key(self):
        log = RateLimitLog()
        log.record(self._make_decision(RateLimitOutcome.THROTTLED, key="key-A"))
        log.record(self._make_decision(RateLimitOutcome.THROTTLED, key="key-B"))
        viols = log.violations(caller_key="key-A")
        assert len(viols) == 1
        assert viols[0].caller_key == "key-A"

    def test_burst_events(self):
        log = RateLimitLog()
        log.record(self._make_decision(burst=False))
        log.record(self._make_decision(burst=True))
        bursts = log.burst_events()
        assert len(bursts) == 1
        assert bursts[0].burst_detected is True

    def test_fifo_eviction_at_max(self):
        log = RateLimitLog(max_records=3)
        for i in range(5):
            log.record(self._make_decision(key=f"key-{i}"))
        records = log.records()
        assert len(records) == 3
        # Oldest (key-0, key-1) should have been evicted
        keys = [r.caller_key for r in records]
        assert "key-0" not in keys
        assert "key-4" in keys

    def test_clear_removes_all(self):
        log = RateLimitLog()
        log.record(self._make_decision())
        log.clear()
        assert log.records() == []

    def test_max_records_zero_raises(self):
        with pytest.raises(ValueError, match="max_records"):
            RateLimitLog(max_records=0)
