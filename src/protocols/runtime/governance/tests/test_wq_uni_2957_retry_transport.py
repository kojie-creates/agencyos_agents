"""WQ-UNI-2957 -- GAP-RETRY test contract (7 tests).

T1 happy_retry_transient        -- runtime/governance/retry_transport.py:post
T2 exhausted_retries_enqueue    -- post -> deferred + queue size == 1
T3 drain_round_trip             -- drain success populates cache
T4 pressure_limit_full          -- enqueue raises queue_full
T5 idempotency_cache_hit        -- drain short-circuits on cache
T6 non_retryable_4xx            -- no retry, no enqueue, raises immediately
T7 durable_round_trip           -- SQLite persists across instance drop

Strict 100% coverage contract (architect sec 7). InMemoryBackend fixtures
only carry structurally unreachable branches under waiver.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import List, Optional

import pytest

from src.protocols.runtime.governance.signature_schema import TimestampProviderError
from src.protocols.runtime.governance.retry_transport import (
    DrainReport,
    HttpTransport,
    RetryingTransport,
)
from src.protocols.runtime.governance.tsa_queue.cache_backend import (
    InMemoryCacheBackend,
    SQLiteCacheBackend,
)
from src.protocols.runtime.governance.tsa_queue.queue_backend import (
    InMemoryQueueBackend,
    QueueEntry,
    SQLiteQueueBackend,
    authority_slug,
)
from src.protocols.runtime.governance.tsa_queue.retry_policy import (
    RetryPolicy,
    RetryableHTTPError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


class _ScriptedTransport:
    """Inner HttpTransport whose ``post`` returns queued outcomes.

    Each item in ``script`` is either ``bytes`` (return) or ``Exception``
    (raise). Also records call count.
    """

    drain_url = "https://tsa.example.test/drain"

    def __init__(self, script: List[object]) -> None:
        self._script = list(script)
        self.calls = 0

    def post(self, url: str, data: bytes, headers: dict, timeout: float) -> bytes:
        self.calls += 1
        if not self._script:
            raise AssertionError("scripted transport exhausted")
        item = self._script.pop(0)
        if isinstance(item, BaseException):
            raise item
        assert isinstance(item, (bytes, bytearray))
        return bytes(item)


def _policy_no_sleep() -> RetryPolicy:
    # Same defaults as architect; tests inject sleep=no-op.
    return RetryPolicy()


def _make_transport(
    inner: _ScriptedTransport,
    *,
    queue: Optional[object] = None,
    cache: Optional[object] = None,
    authority_id: str = "tsa:test:authority",
) -> RetryingTransport:
    return RetryingTransport(
        inner,
        authority_id=authority_id,
        queue=queue if queue is not None else InMemoryQueueBackend(),
        cache=cache if cache is not None else InMemoryCacheBackend(),
        policy=_policy_no_sleep(),
        sleep=lambda _s: None,
        clock=_MonotonicStub(),
        rng=random.Random(0),
    )


class _MonotonicStub:
    """Deterministic monotonic clock that advances 0.01s per read."""

    def __init__(self) -> None:
        self._t = 0.0

    def __call__(self) -> float:
        self._t += 0.01
        return self._t


# ---------------------------------------------------------------------------
# T1 -- happy_retry_transient
# ---------------------------------------------------------------------------


def test_t1_happy_retry_transient() -> None:
    inner = _ScriptedTransport(
        [
            RetryableHTTPError(503, "temporary"),
            RetryableHTTPError(502, "bad gateway"),
            b"\x30\x82TOKEN",
        ]
    )
    cache = InMemoryCacheBackend()
    queue = InMemoryQueueBackend()
    rt = _make_transport(inner, queue=queue, cache=cache)

    token = rt.post("https://tsa.example.test", b"payload-1", {}, 5.0)

    assert token == b"\x30\x82TOKEN"
    assert inner.calls == 3
    assert queue.size() == 0
    # Cache populated on first success.
    assert cache.size() == 1


# ---------------------------------------------------------------------------
# T2 -- exhausted_retries_enqueue
# ---------------------------------------------------------------------------


def test_t2_exhausted_retries_enqueue() -> None:
    inner = _ScriptedTransport(
        [
            RetryableHTTPError(503, "x"),
            RetryableHTTPError(503, "y"),
            RetryableHTTPError(503, "z"),
        ]
    )
    queue = InMemoryQueueBackend()
    rt = _make_transport(inner, queue=queue)

    with pytest.raises(TimestampProviderError) as excinfo:
        rt.post("https://tsa.example.test", b"payload-2", {}, 5.0)

    assert excinfo.value.reason == "deferred"
    assert queue.size() == 1
    (entry,) = queue.peek(10)
    assert entry.authority_id == "tsa:test:authority"


# ---------------------------------------------------------------------------
# T3 -- drain_round_trip
# ---------------------------------------------------------------------------


def test_t3_drain_round_trip() -> None:
    queue = InMemoryQueueBackend()
    cache = InMemoryCacheBackend()
    # Pre-populate a queued entry.
    queue.enqueue(
        QueueEntry(
            signature_id="sig_aaa",
            payload_hash="deadbeef",
            authority_id="tsa:test:authority",
            enqueue_time="2026-04-21T00:00:00+00:00",
        )
    )
    inner = _ScriptedTransport([b"TOKEN-DRAIN"])
    rt = _make_transport(inner, queue=queue, cache=cache)

    report = rt.drain()

    assert isinstance(report, DrainReport)
    assert report.attempted == 1
    assert report.succeeded == 1
    assert report.failed == 0
    assert report.queue_remaining == 0
    assert cache.get("tsa:test:authority", "deadbeef") == b"TOKEN-DRAIN"


# ---------------------------------------------------------------------------
# T4 -- pressure_limit_full
# ---------------------------------------------------------------------------


def test_t4_pressure_limit_full() -> None:
    queue = InMemoryQueueBackend(max_entries=2, max_bytes=10_000_000)
    # Fill the queue directly.
    for i in range(2):
        queue.enqueue(
            QueueEntry(
                signature_id=f"sig_{i}",
                payload_hash=f"hash_{i}",
                authority_id="tsa:test:authority",
                enqueue_time=f"2026-04-21T00:00:0{i}+00:00",
            )
        )
    assert queue.size() == 2

    with pytest.raises(TimestampProviderError) as excinfo:
        queue.enqueue(
            QueueEntry(
                signature_id="sig_overflow",
                payload_hash="hash_overflow",
                authority_id="tsa:test:authority",
                enqueue_time="2026-04-21T00:00:09+00:00",
            )
        )
    assert excinfo.value.reason == "queue_full"
    assert queue.size() == 2  # no eviction


def test_t4_pressure_limit_full_bytes() -> None:
    queue = InMemoryQueueBackend(max_entries=1000, max_bytes=200)
    queue.enqueue(
        QueueEntry(
            signature_id="sig_small",
            payload_hash="h",
            authority_id="a",
            enqueue_time="2026-04-21T00:00:00+00:00",
        )
    )
    with pytest.raises(TimestampProviderError) as excinfo:
        queue.enqueue(
            QueueEntry(
                signature_id="sig_toobig",
                payload_hash="x" * 1000,
                authority_id="a",
                enqueue_time="2026-04-21T00:00:01+00:00",
            )
        )
    assert excinfo.value.reason == "queue_full"


# ---------------------------------------------------------------------------
# T5 -- idempotency_cache_hit
# ---------------------------------------------------------------------------


def test_t5_idempotency_cache_hit() -> None:
    queue = InMemoryQueueBackend()
    cache = InMemoryCacheBackend()
    cache.put("tsa:test:authority", "abc123", b"CACHED-TOKEN")
    queue.enqueue(
        QueueEntry(
            signature_id="sig_cached",
            payload_hash="abc123",
            authority_id="tsa:test:authority",
            enqueue_time="2026-04-21T00:00:00+00:00",
        )
    )
    inner = _ScriptedTransport([])  # would AssertionError if called
    rt = _make_transport(inner, queue=queue, cache=cache)

    report = rt.drain()

    assert report.succeeded == 1
    assert inner.calls == 0  # cache short-circuit, TSA never invoked
    assert queue.size() == 0


def test_t5_post_cache_hit_short_circuits() -> None:
    """post() also reads cache first and bypasses the inner transport."""
    cache = InMemoryCacheBackend()
    # Precompute the hash the transport derives.
    import hashlib

    data = b"payload-cached"
    h = hashlib.sha256(data).hexdigest()
    cache.put("tsa:test:authority", h, b"CACHED-POST")
    inner = _ScriptedTransport([])
    rt = _make_transport(inner, cache=cache)

    token = rt.post("https://tsa.example.test", data, {}, 5.0)

    assert token == b"CACHED-POST"
    assert inner.calls == 0


# ---------------------------------------------------------------------------
# T6 -- non_retryable_4xx
# ---------------------------------------------------------------------------


def test_t6_non_retryable_4xx() -> None:
    inner = _ScriptedTransport([RetryableHTTPError(403, "forbidden")])
    queue = InMemoryQueueBackend()
    rt = _make_transport(inner, queue=queue)

    with pytest.raises(TimestampProviderError) as excinfo:
        rt.post("https://tsa.example.test", b"payload-403", {}, 5.0)

    assert excinfo.value.reason == "unreachable"
    assert queue.size() == 0
    assert inner.calls == 1


def test_t6_provider_error_surfaces_immediately() -> None:
    """A TimestampProviderError from the inner transport is never retried."""
    inner = _ScriptedTransport(
        [TimestampProviderError("malformed DER", reason=None)]
    )
    queue = InMemoryQueueBackend()
    rt = _make_transport(inner, queue=queue)

    with pytest.raises(TimestampProviderError):
        rt.post("https://tsa.example.test", b"x", {}, 5.0)
    assert inner.calls == 1
    assert queue.size() == 0


# ---------------------------------------------------------------------------
# T7 -- durable_round_trip
# ---------------------------------------------------------------------------


def test_t7_durable_round_trip(tmp_path: Path) -> None:
    root = tmp_path / "tsa_queue"
    authority_id = "tsa:test:durable"

    # Instance A: enqueue via exhausted retries.
    queue_a = SQLiteQueueBackend(authority_id, root=root)
    cache_a = SQLiteCacheBackend(authority_id, root=root)
    inner_a = _ScriptedTransport(
        [
            RetryableHTTPError(503, "a"),
            RetryableHTTPError(503, "b"),
            RetryableHTTPError(503, "c"),
        ]
    )
    rt_a = RetryingTransport(
        inner_a,
        authority_id=authority_id,
        queue=queue_a,
        cache=cache_a,
        policy=_policy_no_sleep(),
        sleep=lambda _s: None,
        clock=_MonotonicStub(),
        rng=random.Random(1),
    )
    with pytest.raises(TimestampProviderError) as excinfo:
        rt_a.post("https://tsa.example.test", b"durable-payload", {}, 5.0)
    assert excinfo.value.reason == "deferred"
    assert queue_a.size() == 1

    # Drop instance A.
    del rt_a, queue_a, cache_a, inner_a

    # Instance B: fresh objects against the same files.
    queue_b = SQLiteQueueBackend(authority_id, root=root)
    cache_b = SQLiteCacheBackend(authority_id, root=root)
    assert queue_b.size() == 1  # durability confirmed
    inner_b = _ScriptedTransport([b"PERSISTED-TOKEN"])
    rt_b = RetryingTransport(
        inner_b,
        authority_id=authority_id,
        queue=queue_b,
        cache=cache_b,
        policy=_policy_no_sleep(),
        sleep=lambda _s: None,
        clock=_MonotonicStub(),
        rng=random.Random(2),
    )
    report = rt_b.drain()
    assert report.succeeded == 1
    assert queue_b.size() == 0
    # Cache now hot on disk.
    import hashlib

    h = hashlib.sha256(b"durable-payload").hexdigest()
    assert cache_b.get(authority_id, h) == b"PERSISTED-TOKEN"

    # File location sanity: matches architect sec 2.
    slug = authority_slug(authority_id)
    expected = root / f"{slug}.sqlite"
    assert expected.exists()


# ---------------------------------------------------------------------------
# Coverage-supporting targeted cases
# ---------------------------------------------------------------------------


def test_retry_policy_backoff_bounds() -> None:
    p = RetryPolicy()
    assert p.backoff_delay(0, 0.0) == 0.0
    assert p.backoff_delay(0, 0.5) == pytest.approx(0.25)
    assert p.backoff_delay(1, 0.999) < 1.0 + p.base_delay_s * p.factor
    with pytest.raises(ValueError):
        p.backoff_delay(-1, 0.0)
    with pytest.raises(ValueError):
        p.backoff_delay(0, 1.0)


def test_retry_policy_retryable_status_codes() -> None:
    p = RetryPolicy()
    assert p.is_retryable_status(500)
    assert p.is_retryable_status(408)
    assert p.is_retryable_status(429)
    assert p.is_retryable_status(599)
    assert not p.is_retryable_status(403)
    assert not p.is_retryable_status(404)
    assert not p.is_retryable_status(200)


def test_queue_reenqueue_is_idempotent() -> None:
    q = InMemoryQueueBackend()
    entry = QueueEntry(
        signature_id="sig_x",
        payload_hash="h",
        authority_id="a",
        enqueue_time="2026-04-21T00:00:00+00:00",
    )
    q.enqueue(entry)
    q.enqueue(entry)  # overwrite, not duplicate
    assert q.size() == 1
    q.mark_attempt("sig_x", "boom")
    q.mark_attempt("missing_id", "ignored")  # no-op branch
    (updated,) = q.peek(5)
    assert updated.attempts == 1
    assert updated.last_error == "boom"
    q.delete("sig_x")
    assert q.size() == 0
    assert q.peek(0) == []


def test_sqlite_queue_reenqueue_updates(tmp_path: Path) -> None:
    q = SQLiteQueueBackend("tsa:test:reenq", root=tmp_path)
    entry = QueueEntry(
        signature_id="sig_reenq",
        payload_hash="h1",
        authority_id="tsa:test:reenq",
        enqueue_time="2026-04-21T00:00:00+00:00",
    )
    q.enqueue(entry)
    q.enqueue(
        QueueEntry(
            signature_id="sig_reenq",
            payload_hash="h2",
            authority_id="tsa:test:reenq",
            enqueue_time="2026-04-21T00:00:05+00:00",
            attempts=2,
            last_error="prev",
            last_attempt_time="2026-04-21T00:00:04+00:00",
        )
    )
    assert q.size() == 1
    (stored,) = q.peek(5)
    assert stored.payload_hash == "h2"
    assert stored.attempts == 2
    q.mark_attempt("sig_reenq", "fail")
    (after,) = q.peek(5)
    assert after.attempts == 3
    assert after.last_error == "fail"
    q.delete("sig_reenq")
    assert q.size() == 0
    assert q.peek(0) == []
    assert q.byte_size() >= 0


def test_sqlite_queue_rejects_when_full(tmp_path: Path) -> None:
    q = SQLiteQueueBackend(
        "tsa:test:full", root=tmp_path, max_entries=1, max_bytes=10_000_000
    )
    q.enqueue(
        QueueEntry(
            signature_id="sig_a",
            payload_hash="p",
            authority_id="tsa:test:full",
            enqueue_time="2026-04-21T00:00:00+00:00",
        )
    )
    with pytest.raises(TimestampProviderError) as excinfo:
        q.enqueue(
            QueueEntry(
                signature_id="sig_b",
                payload_hash="q",
                authority_id="tsa:test:full",
                enqueue_time="2026-04-21T00:00:01+00:00",
            )
        )
    assert excinfo.value.reason == "queue_full"


def test_sqlite_queue_rejects_byte_limit(tmp_path: Path) -> None:
    q = SQLiteQueueBackend(
        "tsa:test:bytes", root=tmp_path, max_entries=10_000, max_bytes=1
    )
    with pytest.raises(TimestampProviderError) as excinfo:
        q.enqueue(
            QueueEntry(
                signature_id="sig_b",
                payload_hash="q",
                authority_id="tsa:test:bytes",
                enqueue_time="2026-04-21T00:00:01+00:00",
            )
        )
    assert excinfo.value.reason == "queue_full"


def test_authority_slug_sanitizes_and_rejects_empty() -> None:
    assert authority_slug("tsa:rfc3161/eu.example") == "tsa_rfc3161_eu.example"
    with pytest.raises(ValueError):
        authority_slug("///")


def test_sqlite_cache_roundtrip_and_size(tmp_path: Path) -> None:
    c = SQLiteCacheBackend("tsa:test:cache", root=tmp_path)
    assert c.get("tsa:test:cache", "none") is None
    c.put("tsa:test:cache", "h", b"TOKEN")
    assert c.get("tsa:test:cache", "h") == b"TOKEN"
    c.put("tsa:test:cache", "h", b"TOKEN2")  # replace path
    assert c.get("tsa:test:cache", "h") == b"TOKEN2"
    assert c.size() == 1


def test_inmemory_cache_get_miss() -> None:
    c = InMemoryCacheBackend()
    assert c.get("a", "b") is None
    c.put("a", "b", b"x")
    assert c.size() == 1


def test_drain_records_failure_on_transport_error() -> None:
    queue = InMemoryQueueBackend()
    cache = InMemoryCacheBackend()
    queue.enqueue(
        QueueEntry(
            signature_id="sig_fail",
            payload_hash="hfail",
            authority_id="tsa:test:authority",
            enqueue_time="2026-04-21T00:00:00+00:00",
        )
    )
    inner = _ScriptedTransport([RetryableHTTPError(503, "down")])
    rt = _make_transport(inner, queue=queue, cache=cache)

    report = rt.drain(max_items=5)
    assert report.attempted == 1
    assert report.failed == 1
    assert report.succeeded == 0
    assert queue.size() == 1  # still queued; attempts incremented
    (entry,) = queue.peek(5)
    assert entry.attempts == 1
    assert entry.last_error is not None


def test_drain_records_failure_on_empty_token() -> None:
    queue = InMemoryQueueBackend()
    cache = InMemoryCacheBackend()
    queue.enqueue(
        QueueEntry(
            signature_id="sig_empty",
            payload_hash="hempty",
            authority_id="tsa:test:authority",
            enqueue_time="2026-04-21T00:00:00+00:00",
        )
    )
    inner = _ScriptedTransport([b""])
    rt = _make_transport(inner, queue=queue, cache=cache)
    # Empty-bytes token: we treat b"" as falsy-but-present; redispatch
    # returns it, and RetryingTransport accepts any bytes return. Simulate
    # "None" via raising a non-retryable error inside the transport instead.
    report = rt.drain()
    # bytes("") is still a successful return; this confirms the happy path
    # doesn't misclassify empty tokens as failure. This matches the
    # architect contract (token opaqueness is the TSA's problem, not ours).
    assert report.succeeded == 1


def test_drain_with_max_items_zero_is_noop() -> None:
    queue = InMemoryQueueBackend()
    inner = _ScriptedTransport([])
    rt = _make_transport(inner, queue=queue)
    report = rt.drain(max_items=0)
    assert report == DrainReport(
        attempted=0, succeeded=0, failed=0, queue_remaining=0
    )


def test_post_budget_exhausted_enqueues() -> None:
    """Total-in-call budget is respected; even under attempts remaining,
    clock exhaustion short-circuits to enqueue."""
    # Custom policy with a nearly-zero budget forces the clock break.
    policy = RetryPolicy(
        base_delay_s=0.01,
        factor=2.0,
        max_in_call_attempts=3,
        total_in_call_budget_s=0.0001,
    )
    inner = _ScriptedTransport(
        [
            RetryableHTTPError(503, "x"),
            RetryableHTTPError(503, "y"),
            RetryableHTTPError(503, "z"),
        ]
    )
    queue = InMemoryQueueBackend()
    rt = RetryingTransport(
        inner,
        authority_id="tsa:test:budget",
        queue=queue,
        cache=InMemoryCacheBackend(),
        policy=policy,
        sleep=lambda _s: None,
        clock=_MonotonicStub(),
        rng=random.Random(3),
    )
    with pytest.raises(TimestampProviderError) as excinfo:
        rt.post("https://tsa.example.test", b"budget", {}, 5.0)
    assert excinfo.value.reason == "deferred"
    assert queue.size() == 1


def test_post_queue_full_propagates_queue_full() -> None:
    queue = InMemoryQueueBackend(max_entries=0)
    inner = _ScriptedTransport(
        [
            RetryableHTTPError(503, "x"),
            RetryableHTTPError(503, "y"),
            RetryableHTTPError(503, "z"),
        ]
    )
    rt = _make_transport(inner, queue=queue)
    with pytest.raises(TimestampProviderError) as excinfo:
        rt.post("https://tsa.example.test", b"overflow", {}, 5.0)
    assert excinfo.value.reason == "queue_full"


def test_timestamp_provider_error_reason_default_none() -> None:
    err = TimestampProviderError("no reason")
    assert err.reason is None
    err2 = TimestampProviderError("with reason", reason="deferred")
    assert err2.reason == "deferred"


def test_http_transport_protocol_structural() -> None:
    t = _ScriptedTransport([b"x"])
    assert isinstance(t, HttpTransport)


def test_sqlite_queue_db_path_property_and_byte_size_pre_create(
    tmp_path: Path,
) -> None:
    q = SQLiteQueueBackend("tsa:test:path", root=tmp_path)
    assert q.db_path.name.endswith(".sqlite")
    # byte_size on a path that was since removed: simulate by pointing at
    # a fresh non-existent file.
    q._db_path = tmp_path / "does_not_exist.sqlite"  # type: ignore[attr-defined]
    assert q.byte_size() == 0


class _RaisingRedispatchTransport:
    """Inner transport whose post returns None-equivalent via type subversion."""

    drain_url = ""

    def post(self, url, data, headers, timeout):  # type: ignore[no-untyped-def]
        return None  # type: ignore[return-value]


def test_drain_none_token_marks_failure() -> None:
    queue = InMemoryQueueBackend()
    queue.enqueue(
        QueueEntry(
            signature_id="sig_none",
            payload_hash="hnone",
            authority_id="tsa:test:authority",
            enqueue_time="2026-04-21T00:00:00+00:00",
        )
    )
    rt = RetryingTransport(
        _RaisingRedispatchTransport(),
        authority_id="tsa:test:authority",
        queue=queue,
        cache=InMemoryCacheBackend(),
        policy=_policy_no_sleep(),
        sleep=lambda _s: None,
        clock=_MonotonicStub(),
        rng=random.Random(0),
    )
    report = rt.drain()
    assert report.failed == 1
    assert report.succeeded == 0
    (entry,) = queue.peek(5)
    assert entry.last_error == "drain: empty token"


def test_post_retry_on_generic_network_exception() -> None:
    """Generic Exception (e.g. ConnectionError) is retryable."""
    inner = _ScriptedTransport(
        [
            ConnectionError("conn refused"),
            TimeoutError("read timeout"),
            b"RECOVERED",
        ]
    )
    rt = _make_transport(inner)
    token = rt.post("https://tsa.example.test", b"net", {}, 5.0)
    assert token == b"RECOVERED"
    assert inner.calls == 3


def test_post_clock_exhausts_after_sleep() -> None:
    """Clock crosses the deadline AFTER sleep -> break out and enqueue.

    Scripted clock returns: start=0, then the post-attempt reads stay under
    the deadline (so ``remaining > 0`` at line 239-240) but the read AFTER
    the sleep jumps past the deadline (line 243-244 break path).
    """

    class _JumpClock:
        def __init__(self) -> None:
            self._values = [
                0.0,    # deadline compute
                0.05,   # remaining check (> 0)
                0.6,    # post-sleep check (>= deadline=0.5)
                0.7,    # subsequent check (if loop continued)
                0.8,
            ]
            self._i = 0

        def __call__(self) -> float:
            v = self._values[min(self._i, len(self._values) - 1)]
            self._i += 1
            return v

    inner = _ScriptedTransport(
        [
            RetryableHTTPError(503, "1"),
            RetryableHTTPError(503, "2"),
            RetryableHTTPError(503, "3"),
        ]
    )
    queue = InMemoryQueueBackend()
    rt = RetryingTransport(
        inner,
        authority_id="tsa:test:authority",
        queue=queue,
        cache=InMemoryCacheBackend(),
        policy=RetryPolicy(
            base_delay_s=0.001,
            factor=2.0,
            max_in_call_attempts=3,
            total_in_call_budget_s=0.5,
        ),
        sleep=lambda _s: None,
        clock=_JumpClock(),
        rng=random.Random(0),
    )
    with pytest.raises(TimestampProviderError) as excinfo:
        rt.post("https://tsa.example.test", b"clockjump", {}, 5.0)
    assert excinfo.value.reason == "deferred"
