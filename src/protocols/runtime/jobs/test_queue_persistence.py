"""
Tests for JobQueue PG persistence -- WQ-UNI-3178 (Item 4g)
===========================================================
Unit tests for the Postgres-backed job persistence path.

Tests cover:
  - enqueue() writes job to PG via _persist_job() when db_backend is set
  - enqueue() does NOT write to PG when db_backend is None
  - __init__ rehydrates PENDING jobs from PG on restart
  - _persist_job() uses correct INSERT ... ON CONFLICT DO UPDATE
  - Successful job execution updates PG status to SUCCEEDED
  - Failed job execution updates PG status on each attempt
  - _rehydrate() handles empty PG gracefully
  - _rehydrate() handles PG failure gracefully
"""

from __future__ import annotations

from unittest.mock import MagicMock, call, patch

import pytest

from src.protocols.runtime.jobs.queue import JobQueue
from src.protocols.runtime.jobs.schema import Job, JobResult, JobStatus


def _succeed_fn(*args, **kwargs):
    """A function that always succeeds."""
    return "ok"


def _fail_fn(*args, **kwargs):
    """A function that always raises."""
    raise RuntimeError("simulated failure")


@pytest.fixture
def mock_db():
    """Return a MagicMock Backend."""
    db = MagicMock()
    db.execute_raw.return_value = []  # No pending jobs on rehydrate
    return db


class TestJobQueuePersistence:
    """Tests for JobQueue PG persistence path."""

    def test_enqueue_persists_to_pg(self, mock_db):
        """enqueue() calls _persist_job() when db_backend is set."""
        queue = JobQueue(db_backend=mock_db)

        with patch.object(queue, '_persist_job') as mock_persist:
            job = queue.enqueue("test_task", _succeed_fn)

            mock_persist.assert_called_once_with(job)

    def test_enqueue_no_db_does_not_persist(self):
        """enqueue() does NOT persist when db_backend is None."""
        queue = JobQueue(db_backend=None)

        with patch.object(queue, '_persist_job') as mock_persist:
            queue.enqueue("test_task", _succeed_fn)

            mock_persist.assert_not_called()

    def test_persist_job_inserts_correct_sql(self, mock_db):
        """_persist_job() issues INSERT ... ON CONFLICT DO UPDATE."""
        queue = JobQueue(db_backend=mock_db)
        job = queue.enqueue("test_task", _succeed_fn, args=("a",), kwargs={"x": 1})

        # execute_raw is called once for rehydrate + once for persist = 2 calls
        # Check the LAST call (the persist)
        args, kwargs = mock_db.execute_raw.call_args
        sql = args[0]
        params = args[1] if len(args) > 1 else []

        assert "INSERT INTO job_queue" in sql
        assert "ON CONFLICT" in sql
        assert job.job_id in params
        assert "pending" in params  # status

    def test_persist_job_does_not_raise_on_db_error(self, mock_db):
        """_persist_job() logs warning but does not raise on DB error."""
        mock_db.execute_raw.side_effect = RuntimeError("DB connection lost")
        queue = JobQueue(db_backend=mock_db)

        # Should not raise — persistence is non-fatal
        queue.enqueue("test_task", _succeed_fn)

    def test_successful_run_updates_pg_status(self, mock_db):
        """_execute() updates PG status to SUCCEEDED on success."""
        queue = JobQueue(db_backend=mock_db, sleep_fn=lambda x: None)
        job = queue.enqueue("success_task", _succeed_fn)

        # Reset the mock call count from enqueue
        mock_db.execute_raw.reset_mock()

        result = queue.run_next()

        assert result.status == JobStatus.SUCCEEDED
        # Should have persisted the SUCCEEDED status
        assert mock_db.execute_raw.called
        last_call_args = mock_db.execute_raw.call_args
        params = last_call_args[0][1] if len(last_call_args[0]) > 1 else []
        assert "succeeded" in str(params) or "SUCCEEDED" in str(params)

    def test_failed_run_updates_pg_status_per_attempt(self, mock_db):
        """_execute() updates PG status on each failed attempt."""
        queue = JobQueue(db_backend=mock_db, sleep_fn=lambda x: None)
        job = queue.enqueue("fail_task", _fail_fn, max_attempts=2, base_delay_s=0.01)

        # Reset the mock call count from enqueue
        mock_db.execute_raw.reset_mock()

        result = queue.run_next()

        assert result.status == JobStatus.FAILED
        # Should have persisted after each attempt (2 failures + final FAILED = 2 or 3 calls)
        assert mock_db.execute_raw.call_count >= 2


class TestJobQueueRehydrate:
    """Tests for _rehydrate() from PG."""

    def test_rehydrate_loads_pending_jobs(self, mock_db):
        """__init__ rehydrates PENDING jobs from PG."""
        mock_db.execute_raw.return_value = [
            {
                "job_id": "rehydrated-001",
                "task_name": "recovered_task",
                "status": "pending",
                "max_attempts": 3,
                "base_delay_s": 1.0,
                "created_at": "2026-05-01T00:00:00Z",
                "last_attempt_at": None,
                "error": None,
                "attempt": 0,
            },
            {
                "job_id": "rehydrated-002",
                "task_name": "another_task",
                "status": "pending",
                "max_attempts": 5,
                "base_delay_s": 2.0,
                "created_at": "2026-05-01T00:00:00Z",
                "last_attempt_at": None,
                "error": None,
                "attempt": 0,
            },
        ]

        queue = JobQueue(db_backend=mock_db)

        assert queue.pending_count() == 2
        assert queue.get("rehydrated-001") is not None
        assert queue.get("rehydrated-002") is not None

    def test_rehydrate_empty_db(self, mock_db):
        """__init__ handles empty PG gracefully."""
        mock_db.execute_raw.return_value = []

        queue = JobQueue(db_backend=mock_db)

        assert queue.pending_count() == 0

    def test_rehydrate_handles_db_error(self, mock_db):
        """__init__ handles PG failure gracefully during rehydrate."""
        mock_db.execute_raw.side_effect = RuntimeError("PG unreachable")

        # Should not raise — rehydrate failure is non-fatal
        queue = JobQueue(db_backend=mock_db)

        assert queue.pending_count() == 0

    def test_rehydrate_only_pending(self, mock_db):
        """_rehydrate() queries only PENDING jobs."""
        mock_db.execute_raw.return_value = []

        JobQueue(db_backend=mock_db)

        # Verify the SQL filters for 'pending' status
        args, _ = mock_db.execute_raw.call_args
        sql = args[0]
        assert "pending" in sql

    def test_no_db_no_rehydrate(self):
        """__init__ skips _rehydrate() when db_backend is None."""
        with patch.object(JobQueue, '_rehydrate') as mock_rehydrate:
            queue = JobQueue(db_backend=None)
            mock_rehydrate.assert_not_called()
