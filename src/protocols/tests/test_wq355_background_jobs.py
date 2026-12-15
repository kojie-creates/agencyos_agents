"""
WQ-355 — Background Job Processing & Retry Guarantees

QA validation: ensures async tasks are not lost or silently failed,
retry-with-backoff is bounded, and job status is always queryable.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.jobs import JobQueue, Job, JobStatus, JobResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _noop_sleep(seconds: float) -> None:
    """No-op sleep for tests — suppress real delays."""


def _succeed() -> str:
    return "ok"


def _always_fail() -> None:
    raise RuntimeError("intentional failure")


_fail_count = 0


def _fail_twice_then_succeed() -> str:
    global _fail_count
    _fail_count += 1
    if _fail_count <= 2:
        raise ValueError(f"transient error #{_fail_count}")
    return "recovered"


# ---------------------------------------------------------------------------
# Job enqueue — status starts as PENDING
# ---------------------------------------------------------------------------


def test_enqueue_sets_pending_status():
    queue = JobQueue(sleep_fn=_noop_sleep)
    job = queue.enqueue("test", _succeed)
    assert job.status == JobStatus.PENDING


def test_enqueue_registers_job():
    queue = JobQueue(sleep_fn=_noop_sleep)
    job = queue.enqueue("test", _succeed)
    assert queue.get(job.job_id) is job


def test_enqueue_increments_pending_count():
    queue = JobQueue(sleep_fn=_noop_sleep)
    queue.enqueue("a", _succeed)
    queue.enqueue("b", _succeed)
    assert queue.pending_count() == 2


# ---------------------------------------------------------------------------
# Successful execution
# ---------------------------------------------------------------------------


def test_run_next_succeeds():
    queue = JobQueue(sleep_fn=_noop_sleep)
    queue.enqueue("task", _succeed)
    result = queue.run_next()
    assert result is not None
    assert result.status == JobStatus.SUCCEEDED
    assert result.value == "ok"
    assert result.error is None


def test_job_status_updated_to_succeeded():
    queue = JobQueue(sleep_fn=_noop_sleep)
    job = queue.enqueue("task", _succeed)
    queue.run_next()
    assert job.status == JobStatus.SUCCEEDED


def test_run_next_returns_none_on_empty_queue():
    queue = JobQueue(sleep_fn=_noop_sleep)
    assert queue.run_next() is None


# ---------------------------------------------------------------------------
# Failure and retry with backoff
# ---------------------------------------------------------------------------


def test_permanent_failure_sets_failed_status():
    queue = JobQueue(sleep_fn=_noop_sleep)
    job = queue.enqueue("fail", _always_fail, max_attempts=3)
    result = queue.run_next()
    assert result.status == JobStatus.FAILED
    assert job.status == JobStatus.FAILED


def test_failed_job_error_is_not_none():
    """Guarantee: failures are never silently swallowed."""
    queue = JobQueue(sleep_fn=_noop_sleep)
    job = queue.enqueue("fail", _always_fail, max_attempts=2)
    result = queue.run_next()
    assert result.error is not None
    assert "RuntimeError" in result.error
    assert job.error is not None


def test_retry_exhausts_all_attempts():
    queue = JobQueue(sleep_fn=_noop_sleep)
    job = queue.enqueue("fail", _always_fail, max_attempts=3)
    result = queue.run_next()
    assert result.attempt == 3
    assert job.attempt == 3


def test_transient_failure_then_success():
    global _fail_count
    _fail_count = 0
    queue = JobQueue(sleep_fn=_noop_sleep)
    job = queue.enqueue("retry_task", _fail_twice_then_succeed, max_attempts=4)
    result = queue.run_next()
    assert result.status == JobStatus.SUCCEEDED
    assert result.value == "recovered"
    assert job.status == JobStatus.SUCCEEDED


def test_backoff_sleep_called_between_retries():
    """Verify sleep is called (attempt-1) times for a job with max_attempts=3."""
    sleep_calls: list[float] = []

    def recording_sleep(seconds: float) -> None:
        sleep_calls.append(seconds)

    queue = JobQueue(sleep_fn=recording_sleep)
    queue.enqueue("fail", _always_fail, max_attempts=3, base_delay_s=2.0)
    queue.run_next()
    # 3 attempts -> sleep after attempt 1 (2s) and attempt 2 (4s); not after last
    assert len(sleep_calls) == 2
    assert sleep_calls[0] == 2.0   # base * 2^0
    assert sleep_calls[1] == 4.0   # base * 2^1


# ---------------------------------------------------------------------------
# Job status query
# ---------------------------------------------------------------------------


def test_list_by_status_pending():
    queue = JobQueue(sleep_fn=_noop_sleep)
    j1 = queue.enqueue("a", _succeed)
    j2 = queue.enqueue("b", _succeed)
    pending = queue.list_by_status(JobStatus.PENDING)
    assert j1 in pending
    assert j2 in pending


def test_list_by_status_after_run():
    queue = JobQueue(sleep_fn=_noop_sleep)
    j_ok = queue.enqueue("ok", _succeed)
    j_fail = queue.enqueue("fail", _always_fail, max_attempts=1)
    queue.run_all()
    assert queue.list_by_status(JobStatus.SUCCEEDED) == [j_ok]
    assert queue.list_by_status(JobStatus.FAILED) == [j_fail]
    assert queue.list_by_status(JobStatus.PENDING) == []


def test_all_jobs_serializable():
    queue = JobQueue(sleep_fn=_noop_sleep)
    queue.enqueue("t", _succeed)
    queue.run_all()
    rows = queue.all_jobs()
    assert len(rows) == 1
    row = rows[0]
    assert "job_id" in row
    assert "status" in row
    assert "attempt" in row
    assert row["status"] == "succeeded"


# ---------------------------------------------------------------------------
# run_all
# ---------------------------------------------------------------------------


def test_run_all_clears_queue():
    queue = JobQueue(sleep_fn=_noop_sleep)
    for _ in range(5):
        queue.enqueue("t", _succeed)
    results = queue.run_all()
    assert len(results) == 5
    assert queue.pending_count() == 0


def test_run_all_mixed_outcomes():
    queue = JobQueue(sleep_fn=_noop_sleep)
    queue.enqueue("ok1", _succeed)
    queue.enqueue("fail1", _always_fail, max_attempts=1)
    queue.enqueue("ok2", _succeed)
    results = queue.run_all()
    statuses = [r.status for r in results]
    assert statuses == [JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.SUCCEEDED]


# ---------------------------------------------------------------------------
# Job to_dict
# ---------------------------------------------------------------------------


def test_job_to_dict_fields():
    queue = JobQueue(sleep_fn=_noop_sleep)
    job = queue.enqueue("my_task", _succeed, max_attempts=5)
    d = job.to_dict()
    assert d["task_name"] == "my_task"
    assert d["status"] == "pending"
    assert d["max_attempts"] == 5
    assert d["attempt"] == 0
    assert d["last_attempt_at"] is None
    assert d["error"] is None
