"""
Tests for WQ-332 — Transaction Boundary & Partial Failure Handling.

Verifies:
  - Clean commit emits TransactionRecord with status=committed
  - Failure after no steps does not emit a PartialFailureRecord
  - Failure after completed steps emits PartialFailureRecord with correct fields
  - LIFO rollback is executed for completed steps with rollback_fn
  - Rollback failure sets rollback_status='failed' and status=partial_failure
  - Original exception propagates regardless of rollback outcome
  - Steps without rollback_fn are skipped during rollback
  - mark_step_complete records completion before failure occurs
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.transaction import (
    TransactionBoundary,
    TransactionRecord,
    TransactionStatus,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _Recorder:
    """Captures emitted TransactionRecord."""

    def __init__(self) -> None:
        self.records: list[TransactionRecord] = []

    def __call__(self, record: TransactionRecord) -> None:
        self.records.append(record)


# ---------------------------------------------------------------------------
# Clean commit
# ---------------------------------------------------------------------------


def test_clean_commit_emits_committed_record() -> None:
    rec = _Recorder()
    with TransactionBoundary("test_flow", emit_fn=rec) as tx:
        tx.register_step("step_a")
        tx.register_step("step_b")

    assert len(rec.records) == 1
    record = rec.records[0]
    assert record.status == TransactionStatus.committed
    assert record.flow_name == "test_flow"
    assert record.partial_failure is None
    assert len(record.steps) == 2
    assert all(s.completed_at is not None for s in record.steps)
    assert not any(s.failed for s in record.steps)


def test_clean_commit_no_steps() -> None:
    rec = _Recorder()
    with TransactionBoundary("empty_flow", emit_fn=rec):
        pass

    assert rec.records[0].status == TransactionStatus.committed
    assert rec.records[0].partial_failure is None


# ---------------------------------------------------------------------------
# Failure with no prior completed steps
# ---------------------------------------------------------------------------


def test_failure_before_any_step_no_partial_failure() -> None:
    rec = _Recorder()
    with pytest.raises(RuntimeError, match="boom"):
        with TransactionBoundary("fail_flow", emit_fn=rec) as tx:
            tx.register_step("step_a")
            raise RuntimeError("boom")

    record = rec.records[0]
    assert record.partial_failure is None
    # Status should not be 'committed'
    assert record.status != TransactionStatus.committed


# ---------------------------------------------------------------------------
# Partial failure detection
# ---------------------------------------------------------------------------


def test_partial_failure_detected_after_one_completed_step() -> None:
    rec = _Recorder()
    with pytest.raises(ValueError, match="midway"):
        with TransactionBoundary("critical_flow", emit_fn=rec) as tx:
            tx.register_step("step_a")
            tx.mark_step_complete("step_a")

            tx.register_step("step_b")
            raise ValueError("midway")

    record = rec.records[0]
    assert record.partial_failure is not None
    pf = record.partial_failure
    assert pf.flow_name == "critical_flow"
    assert pf.failed_step == "step_b"
    assert "step_a" in pf.completed_steps
    assert "ValueError" in pf.error
    assert "midway" in pf.error


# ---------------------------------------------------------------------------
# LIFO rollback
# ---------------------------------------------------------------------------


def test_lifo_rollback_order() -> None:
    call_order: list[str] = []

    def undo_a() -> None:
        call_order.append("undo_a")

    def undo_b() -> None:
        call_order.append("undo_b")

    with pytest.raises(RuntimeError):
        with TransactionBoundary("lifo_flow") as tx:
            tx.register_step("step_a", rollback_fn=undo_a)
            tx.mark_step_complete("step_a")

            tx.register_step("step_b", rollback_fn=undo_b)
            tx.mark_step_complete("step_b")

            tx.register_step("step_c")
            raise RuntimeError("fail at c")

    # step_b was completed after step_a, so undo_b should be called before undo_a
    assert call_order == ["undo_b", "undo_a"]


def test_steps_without_rollback_fn_skipped() -> None:
    call_order: list[str] = []

    def undo_a() -> None:
        call_order.append("undo_a")

    with pytest.raises(RuntimeError):
        with TransactionBoundary("no_rollback_flow") as tx:
            tx.register_step("step_a", rollback_fn=undo_a)
            tx.mark_step_complete("step_a")

            tx.register_step("step_no_rollback")  # no rollback_fn
            tx.mark_step_complete("step_no_rollback")

            tx.register_step("step_fail")
            raise RuntimeError("fail")

    # Only undo_a should be called; step_no_rollback has no rollback_fn
    assert call_order == ["undo_a"]


# ---------------------------------------------------------------------------
# Rollback failure
# ---------------------------------------------------------------------------


def test_rollback_failure_sets_partial_failure_status() -> None:
    rec = _Recorder()

    def bad_rollback() -> None:
        raise OSError("disk full")

    with pytest.raises(RuntimeError, match="original"):
        with TransactionBoundary("rb_fail_flow", emit_fn=rec) as tx:
            tx.register_step("step_a", rollback_fn=bad_rollback)
            tx.mark_step_complete("step_a")

            tx.register_step("step_b")
            raise RuntimeError("original")

    record = rec.records[0]
    assert record.status == TransactionStatus.partial_failure
    assert record.partial_failure is not None
    assert record.partial_failure.rollback_status == "failed"


# ---------------------------------------------------------------------------
# Original exception always propagates
# ---------------------------------------------------------------------------


def test_original_exception_propagates_after_rollback() -> None:
    def good_rollback() -> None:
        pass

    with pytest.raises(KeyError, match="missing"):
        with TransactionBoundary("prop_flow") as tx:
            tx.register_step("step_a", rollback_fn=good_rollback)
            tx.mark_step_complete("step_a")

            raise KeyError("missing")


# ---------------------------------------------------------------------------
# Transaction ID
# ---------------------------------------------------------------------------


def test_custom_transaction_id_preserved() -> None:
    rec = _Recorder()
    with TransactionBoundary("id_flow", transaction_id="txn-abc", emit_fn=rec):
        pass

    assert rec.records[0].transaction_id == "txn-abc"


def test_auto_transaction_id_generated() -> None:
    rec = _Recorder()
    with TransactionBoundary("auto_id_flow", emit_fn=rec):
        pass

    assert rec.records[0].transaction_id  # non-empty


# ---------------------------------------------------------------------------
# to_dict round-trip (schema)
# ---------------------------------------------------------------------------


def test_transaction_record_to_dict() -> None:
    rec = _Recorder()
    with TransactionBoundary("dict_flow", transaction_id="txn-001", emit_fn=rec) as tx:
        tx.register_step("step_x")

    d = rec.records[0].to_dict()
    assert d["transaction_id"] == "txn-001"
    assert d["flow_name"] == "dict_flow"
    assert d["status"] == "committed"
    assert d["partial_failure"] is None
    assert isinstance(d["steps"], list)


def test_partial_failure_record_to_dict() -> None:
    rec = _Recorder()
    with pytest.raises(RuntimeError):
        with TransactionBoundary("dict_pf_flow", transaction_id="txn-002", emit_fn=rec) as tx:
            tx.register_step("step_1")
            tx.mark_step_complete("step_1")
            tx.register_step("step_2")
            raise RuntimeError("bad")

    d = rec.records[0].to_dict()
    assert d["partial_failure"] is not None
    pf = d["partial_failure"]
    assert pf["transaction_id"] == "txn-002"
    assert pf["failed_step"] == "step_2"
    assert "step_1" in pf["completed_steps"]
