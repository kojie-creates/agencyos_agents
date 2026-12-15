"""Tests for runtime.discovery.scanners.cloud.rate_limit (WQ-UNI-3210)."""

from __future__ import annotations

import pytest

from src.protocols.runtime.discovery.scanners.cloud.rate_limit import (
    DEFAULTS,
    TokenBucket,
    default_bucket,
)


class _FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, t: float) -> None:
        self.slept.append(t)
        self.now += t


def test_defaults_are_locked():
    assert DEFAULTS == {"aws": (5.0, 10), "gcp": (10.0, 20), "azure": (5.0, 10)}


def test_default_bucket_per_cloud():
    b = default_bucket("aws")
    assert isinstance(b, TokenBucket)
    assert b.tokens == 10.0


def test_default_bucket_unknown_raises():
    with pytest.raises(ValueError):
        default_bucket("alibaba")


def test_invalid_rate_raises():
    with pytest.raises(ValueError):
        TokenBucket(0, 1)


def test_invalid_burst_raises():
    with pytest.raises(ValueError):
        TokenBucket(1, 0)


def test_acquire_consumes_token_without_sleep():
    fake = _FakeClock()
    b = TokenBucket(5.0, 2, clock=fake.time, sleep=fake.sleep)
    b.acquire()
    b.acquire()
    assert fake.slept == []
    assert b.tokens < 1.0


def test_acquire_sleeps_when_empty():
    fake = _FakeClock()
    b = TokenBucket(2.0, 1, clock=fake.time, sleep=fake.sleep)
    b.acquire()  # consume initial token
    b.acquire()  # must sleep
    assert fake.slept, "expected at least one sleep when bucket was empty"
    # Wait time approx 1/rate = 0.5s
    assert fake.slept[0] == pytest.approx(0.5, abs=0.01)


def test_refill_clamps_to_burst():
    fake = _FakeClock()
    b = TokenBucket(10.0, 5, clock=fake.time, sleep=fake.sleep)
    b.acquire()  # tokens drop
    fake.now += 1000.0  # huge gap
    b.acquire()
    # Even after huge gap, tokens should never exceed burst
    assert b.tokens <= 5.0
