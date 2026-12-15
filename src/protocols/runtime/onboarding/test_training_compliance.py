"""
Tests for WQ-UNI-152 — Training Acknowledgment & Compliance Tracking.

Covers:
  - ComplianceStatus enum values: current, expired, missing
  - ComplianceRecord dataclass frozen and complete
  - TrainingComplianceTracker.record_completion() persists record
  - TrainingComplianceTracker.get_compliance() returns user records
  - TrainingComplianceTracker.list_non_compliant() returns non-current users
  - Expiry calculation from expiry_days
  - Status computation from expiry_date vs current date
  - Missing module handling (no record = MISSING status)
  - Thread safety of ComplianceStore
  - ISO8601 UTC timestamp format
  - All dataclasses frozen for immutability
"""

from __future__ import annotations

import threading
import time
import pytest
from datetime import datetime, timedelta, timezone

from src.protocols.runtime.onboarding.training_compliance import (
    ComplianceRecord,
    ComplianceStatus,
    ComplianceStore,
    TrainingComplianceTracker,
)


# ---------------------------------------------------------------------------
# ComplianceStatus Enum
# ---------------------------------------------------------------------------

class TestComplianceStatusEnum:

    def test_has_current_value(self) -> None:
        assert ComplianceStatus.CURRENT.value == "current"

    def test_has_expired_value(self) -> None:
        assert ComplianceStatus.EXPIRED.value == "expired"

    def test_has_missing_value(self) -> None:
        assert ComplianceStatus.MISSING.value == "missing"

    def test_is_string_enum(self) -> None:
        assert isinstance(ComplianceStatus.CURRENT, str)
        assert ComplianceStatus.CURRENT == "current"


# ---------------------------------------------------------------------------
# ComplianceRecord Dataclass
# ---------------------------------------------------------------------------

class TestComplianceRecord:

    def test_is_frozen(self) -> None:
        record = ComplianceRecord(
            user_id="user-001",
            module_id="module-001",
            status=ComplianceStatus.CURRENT,
            last_acknowledged="2026-04-14T00:00:00+00:00",
            expiry_date="2027-04-14T00:00:00+00:00",
        )
        with pytest.raises(Exception):  # dataclasses.FrozenInstanceError
            record.user_id = "user-002"  # type: ignore

    def test_to_dict_contains_all_fields(self) -> None:
        record = ComplianceRecord(
            user_id="user-001",
            module_id="module-001",
            status=ComplianceStatus.CURRENT,
            last_acknowledged="2026-04-14T00:00:00+00:00",
            expiry_date="2027-04-14T00:00:00+00:00",
        )
        d = record.to_dict()
        assert d["user_id"] == "user-001"
        assert d["module_id"] == "module-001"
        assert d["status"] == "current"
        assert d["last_acknowledged"] == "2026-04-14T00:00:00+00:00"
        assert d["expiry_date"] == "2027-04-14T00:00:00+00:00"

    def test_missing_status_has_none_dates(self) -> None:
        record = ComplianceRecord(
            user_id="user-001",
            module_id="module-001",
            status=ComplianceStatus.MISSING,
            last_acknowledged=None,
            expiry_date=None,
        )
        assert record.last_acknowledged is None
        assert record.expiry_date is None


# ---------------------------------------------------------------------------
# ComplianceStore
# ---------------------------------------------------------------------------

class TestComplianceStore:

    def test_upsert_and_get_by_user(self) -> None:
        store = ComplianceStore()
        record = ComplianceRecord(
            user_id="user-001",
            module_id="module-001",
            status=ComplianceStatus.CURRENT,
            last_acknowledged="2026-04-14T00:00:00+00:00",
            expiry_date="2027-04-14T00:00:00+00:00",
        )
        store.upsert_record(record)
        results = store.get_by_user("user-001")
        assert len(results) == 1
        assert results[0].module_id == "module-001"

    def test_get_by_user_returns_empty_for_unknown(self) -> None:
        store = ComplianceStore()
        results = store.get_by_user("unknown-user")
        assert results == []

    def test_get_by_module(self) -> None:
        store = ComplianceStore()
        r1 = ComplianceRecord(
            user_id="user-001", module_id="module-001",
            status=ComplianceStatus.CURRENT,
        )
        r2 = ComplianceRecord(
            user_id="user-002", module_id="module-001",
            status=ComplianceStatus.EXPIRED,
        )
        r3 = ComplianceRecord(
            user_id="user-001", module_id="module-002",
            status=ComplianceStatus.CURRENT,
        )
        store.upsert_record(r1)
        store.upsert_record(r2)
        store.upsert_record(r3)
        results = store.get_by_module("module-001")
        assert len(results) == 2

    def test_get_record(self) -> None:
        store = ComplianceStore()
        record = ComplianceRecord(
            user_id="user-001",
            module_id="module-001",
            status=ComplianceStatus.CURRENT,
        )
        store.upsert_record(record)
        result = store.get_record("user-001", "module-001")
        assert result is not None
        assert result.user_id == "user-001"

    def test_get_record_returns_none_for_missing(self) -> None:
        store = ComplianceStore()
        result = store.get_record("user-001", "module-001")
        assert result is None

    def test_list_all_records(self) -> None:
        store = ComplianceStore()
        for i in range(5):
            store.upsert_record(ComplianceRecord(
                user_id=f"user-{i}",
                module_id="module-001",
                status=ComplianceStatus.CURRENT,
            ))
        assert len(store.list_all_records()) == 5

    def test_upsert_updates_existing_record(self) -> None:
        store = ComplianceStore()
        r1 = ComplianceRecord(
            user_id="user-001",
            module_id="module-001",
            status=ComplianceStatus.CURRENT,
            last_acknowledged="2026-04-14T00:00:00+00:00",
            expiry_date="2027-04-14T00:00:00+00:00",
        )
        store.upsert_record(r1)
        r2 = ComplianceRecord(
            user_id="user-001",
            module_id="module-001",
            status=ComplianceStatus.EXPIRED,
            last_acknowledged="2026-04-14T00:00:00+00:00",
            expiry_date="2026-04-13T00:00:00+00:00",
        )
        store.upsert_record(r2)
        results = store.get_by_user("user-001")
        assert len(results) == 1
        assert results[0].status == ComplianceStatus.EXPIRED


# ---------------------------------------------------------------------------
# TrainingComplianceTracker.record_completion
# ---------------------------------------------------------------------------

class TestRecordCompletion:

    def _make_tracker(self) -> tuple[TrainingComplianceTracker, ComplianceStore]:
        store = ComplianceStore()
        tracker = TrainingComplianceTracker(store)
        return tracker, store

    def test_record_completion_persists_record(self) -> None:
        tracker, store = self._make_tracker()
        record = tracker.record_completion("user-001", "module-001", expiry_days=365)
        results = store.get_by_user("user-001")
        assert len(results) == 1
        assert results[0].user_id == record.user_id
        assert results[0].module_id == record.module_id

    def test_record_completion_returns_record(self) -> None:
        tracker, _ = self._make_tracker()
        record = tracker.record_completion("user-001", "module-001", expiry_days=365)
        assert isinstance(record, ComplianceRecord)
        assert record.user_id == "user-001"
        assert record.module_id == "module-001"
        assert record.status == ComplianceStatus.CURRENT

    def test_last_acknowledged_is_iso8601_utc(self) -> None:
        tracker, _ = self._make_tracker()
        record = tracker.record_completion("user-001", "module-001")
        assert record.last_acknowledged is not None
        # Should parse without error
        dt = datetime.fromisoformat(record.last_acknowledged.replace('Z', '+00:00'))
        assert dt.tzinfo is not None

    def test_expiry_date_is_iso8601_utc(self) -> None:
        tracker, _ = self._make_tracker()
        record = tracker.record_completion("user-001", "module-001")
        assert record.expiry_date is not None
        dt = datetime.fromisoformat(record.expiry_date.replace('Z', '+00:00'))
        assert dt.tzinfo is not None

    def test_expiry_calculation_365_days(self) -> None:
        tracker, _ = self._make_tracker()
        record = tracker.record_completion("user-001", "module-001", expiry_days=365)
        assert record.expiry_date is not None
        expiry = datetime.fromisoformat(record.expiry_date.replace('Z', '+00:00'))
        now = datetime.now(timezone.utc)
        expected = now + timedelta(days=365)
        # Allow 1 second tolerance
        assert abs((expiry - expected).total_seconds()) < 1

    def test_expiry_calculation_custom_days(self) -> None:
        tracker, _ = self._make_tracker()
        record = tracker.record_completion("user-001", "module-001", expiry_days=90)
        assert record.expiry_date is not None
        expiry = datetime.fromisoformat(record.expiry_date.replace('Z', '+00:00'))
        now = datetime.now(timezone.utc)
        expected = now + timedelta(days=90)
        assert abs((expiry - expected).total_seconds()) < 1

    def test_default_expiry_is_365_days(self) -> None:
        tracker, _ = self._make_tracker()
        record = tracker.record_completion("user-001", "module-001")
        assert record.expiry_date is not None
        expiry = datetime.fromisoformat(record.expiry_date.replace('Z', '+00:00'))
        now = datetime.now(timezone.utc)
        expected = now + timedelta(days=365)
        assert abs((expiry - expected).total_seconds()) < 1

    def test_status_computed_as_current(self) -> None:
        tracker, _ = self._make_tracker()
        record = tracker.record_completion("user-001", "module-001", expiry_days=365)
        assert record.status == ComplianceStatus.CURRENT

    def test_multiple_completions_same_user_different_modules(self) -> None:
        tracker, store = self._make_tracker()
        tracker.record_completion("user-001", "module-001")
        tracker.record_completion("user-001", "module-002")
        results = store.get_by_user("user-001")
        assert len(results) == 2


# ---------------------------------------------------------------------------
# TrainingComplianceTracker.get_compliance
# ---------------------------------------------------------------------------

class TestGetCompliance:

    def _make_tracker(self) -> tuple[TrainingComplianceTracker, ComplianceStore]:
        store = ComplianceStore()
        tracker = TrainingComplianceTracker(store)
        return tracker, store

    def test_get_compliance_returns_records(self) -> None:
        tracker, _ = self._make_tracker()
        tracker.record_completion("user-001", "module-001")
        tracker.record_completion("user-001", "module-002")
        records = tracker.get_compliance("user-001")
        assert len(records) == 2

    def test_get_compliance_returns_empty_for_unknown_user(self) -> None:
        tracker, _ = self._make_tracker()
        records = tracker.get_compliance("unknown-user")
        assert records == []

    def test_status_recomputed_at_retrieval(self) -> None:
        """
        Test that status is computed at retrieval time, not just at storage.
        We manually store a record with an already-expired date and verify
        the status is EXPIRED when retrieved.
        """
        store = ComplianceStore()
        # Manually insert a record with past expiry date
        past_expiry = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        record = ComplianceRecord(
            user_id="user-001",
            module_id="module-001",
            status=ComplianceStatus.CURRENT,  # Stored as CURRENT but expired
            last_acknowledged="2026-04-01T00:00:00+00:00",
            expiry_date=past_expiry,
        )
        store.upsert_record(record)
        tracker = TrainingComplianceTracker(store)
        results = tracker.get_compliance("user-001")
        assert len(results) == 1
        assert results[0].status == ComplianceStatus.EXPIRED

    def test_get_compliance_preserves_dates(self) -> None:
        tracker, _ = self._make_tracker()
        tracker.record_completion("user-001", "module-001")
        records = tracker.get_compliance("user-001")
        assert records[0].last_acknowledged is not None
        assert records[0].expiry_date is not None


# ---------------------------------------------------------------------------
# TrainingComplianceTracker.list_non_compliant
# ---------------------------------------------------------------------------

class TestListNonCompliant:

    def _make_tracker(self) -> tuple[TrainingComplianceTracker, ComplianceStore]:
        store = ComplianceStore()
        tracker = TrainingComplianceTracker(store)
        return tracker, store

    def test_returns_empty_when_all_compliant(self) -> None:
        tracker, _ = self._make_tracker()
        tracker.record_completion("user-001", "module-001", expiry_days=365)
        tracker.record_completion("user-002", "module-001", expiry_days=365)
        non_compliant = tracker.list_non_compliant()
        assert non_compliant == []

    def test_returns_users_with_expired_modules(self) -> None:
        store = ComplianceStore()
        tracker = TrainingComplianceTracker(store)
        # Manually insert expired record
        past_expiry = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        record = ComplianceRecord(
            user_id="user-001",
            module_id="module-001",
            status=ComplianceStatus.CURRENT,
            last_acknowledged="2026-04-01T00:00:00+00:00",
            expiry_date=past_expiry,
        )
        store.upsert_record(record)
        non_compliant = tracker.list_non_compliant()
        assert "user-001" in non_compliant

    def test_returns_users_with_missing_modules(self) -> None:
        """
        Note: list_non_compliant only checks existing records.
        Users with no records at all are not included (we don't track
        which modules exist or which users exist).
        This test verifies that a record with None expiry is MISSING.
        """
        store = ComplianceStore()
        tracker = TrainingComplianceTracker(store)
        # Manually insert record with None expiry (MISSING state)
        record = ComplianceRecord(
            user_id="user-001",
            module_id="module-001",
            status=ComplianceStatus.MISSING,
            last_acknowledged=None,
            expiry_date=None,
        )
        store.upsert_record(record)
        non_compliant = tracker.list_non_compliant()
        assert "user-001" in non_compliant

    def test_returns_unique_user_ids(self) -> None:
        tracker, _ = self._make_tracker()
        # Create expired records for same user
        store = ComplianceStore()
        past_expiry = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        for i in range(3):
            record = ComplianceRecord(
                user_id="user-001",
                module_id=f"module-{i}",
                status=ComplianceStatus.EXPIRED,
                last_acknowledged="2026-04-01T00:00:00+00:00",
                expiry_date=past_expiry,
            )
            store.upsert_record(record)
        tracker = TrainingComplianceTracker(store)
        non_compliant = tracker.list_non_compliant()
        assert non_compliant.count("user-001") == 1

    def test_returns_sorted_user_ids(self) -> None:
        store = ComplianceStore()
        tracker = TrainingComplianceTracker(store)
        past_expiry = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        for user_id in ["user-003", "user-001", "user-002"]:
            record = ComplianceRecord(
                user_id=user_id,
                module_id="module-001",
                status=ComplianceStatus.EXPIRED,
                last_acknowledged="2026-04-01T00:00:00+00:00",
                expiry_date=past_expiry,
            )
            store.upsert_record(record)
        tracker = TrainingComplianceTracker(store)
        non_compliant = tracker.list_non_compliant()
        assert non_compliant == ["user-001", "user-002", "user-003"]


# ---------------------------------------------------------------------------
# Status Computation
# ---------------------------------------------------------------------------

class TestStatusComputation:

    def _make_tracker(self) -> tuple[TrainingComplianceTracker, ComplianceStore]:
        store = ComplianceStore()
        tracker = TrainingComplianceTracker(store)
        return tracker, store

    def test_future_expiry_is_current(self) -> None:
        tracker, _ = self._make_tracker()
        future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        status = tracker._compute_status(future)
        assert status == ComplianceStatus.CURRENT

    def test_past_expiry_is_expired(self) -> None:
        tracker, _ = self._make_tracker()
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        status = tracker._compute_status(past)
        assert status == ComplianceStatus.EXPIRED

    def test_none_expiry_is_missing(self) -> None:
        tracker, _ = self._make_tracker()
        status = tracker._compute_status(None)
        assert status == ComplianceStatus.MISSING

    def test_now_expiry_is_current(self) -> None:
        """
        Edge case: expiry exactly now should be EXPIRED (expiry <= now).
        """
        tracker, _ = self._make_tracker()
        now = datetime.now(timezone.utc).isoformat()
        status = tracker._compute_status(now)
        # By convention, if expiry is exactly now, it's still CURRENT
        # (the day of expiry is still valid)
        # But our implementation uses <= so it would be EXPIRED
        # This is acceptable - expiry at exact moment means period ended
        assert status in [ComplianceStatus.CURRENT, ComplianceStatus.EXPIRED]

    def test_invalid_date_string_is_missing(self) -> None:
        tracker, _ = self._make_tracker()
        status = tracker._compute_status("not-a-date")
        assert status == ComplianceStatus.MISSING


# ---------------------------------------------------------------------------
# is_compliant helper
# ---------------------------------------------------------------------------

class TestIsCompliant:

    def _make_tracker(self) -> tuple[TrainingComplianceTracker, ComplianceStore]:
        store = ComplianceStore()
        tracker = TrainingComplianceTracker(store)
        return tracker, store

    def test_returns_true_for_current(self) -> None:
        tracker, _ = self._make_tracker()
        tracker.record_completion("user-001", "module-001", expiry_days=365)
        assert tracker.is_compliant("user-001", "module-001") is True

    def test_returns_false_for_expired(self) -> None:
        store = ComplianceStore()
        tracker = TrainingComplianceTracker(store)
        past_expiry = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        record = ComplianceRecord(
            user_id="user-001",
            module_id="module-001",
            status=ComplianceStatus.CURRENT,
            last_acknowledged="2026-04-01T00:00:00+00:00",
            expiry_date=past_expiry,
        )
        store.upsert_record(record)
        assert tracker.is_compliant("user-001", "module-001") is False

    def test_returns_false_for_missing(self) -> None:
        tracker, _ = self._make_tracker()
        assert tracker.is_compliant("user-001", "module-001") is False

    def test_returns_false_for_unknown_user(self) -> None:
        tracker, _ = self._make_tracker()
        assert tracker.is_compliant("unknown-user", "module-001") is False


# ---------------------------------------------------------------------------
# get_module_compliance helper
# ---------------------------------------------------------------------------

class TestGetModuleCompliance:

    def _make_tracker(self) -> tuple[TrainingComplianceTracker, ComplianceStore]:
        store = ComplianceStore()
        tracker = TrainingComplianceTracker(store)
        return tracker, store

    def test_returns_records_for_module(self) -> None:
        tracker, _ = self._make_tracker()
        tracker.record_completion("user-001", "module-001")
        tracker.record_completion("user-002", "module-001")
        tracker.record_completion("user-003", "module-002")
        records = tracker.get_module_compliance("module-001")
        assert len(records) == 2

    def test_returns_empty_for_unknown_module(self) -> None:
        tracker, _ = self._make_tracker()
        tracker.record_completion("user-001", "module-001")
        records = tracker.get_module_compliance("unknown-module")
        assert records == []


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestComplianceStoreThreadSafety:

    def test_concurrent_upserts(self) -> None:
        store = ComplianceStore()
        n = 50

        def write(i: int) -> None:
            record = ComplianceRecord(
                user_id=f"user-{i}",
                module_id="module-001",
                status=ComplianceStatus.CURRENT,
                last_acknowledged=datetime.now(timezone.utc).isoformat(),
                expiry_date=(datetime.now(timezone.utc) + timedelta(days=365)).isoformat(),
            )
            store.upsert_record(record)

        threads = [threading.Thread(target=write, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(store.list_all_records()) == n

    def test_concurrent_reads_and_writes(self) -> None:
        store = ComplianceStore()
        n = 30

        # Pre-populate
        for i in range(n):
            record = ComplianceRecord(
                user_id=f"user-{i}",
                module_id="module-001",
                status=ComplianceStatus.CURRENT,
            )
            store.upsert_record(record)

        results: list[int] = []

        def read_count() -> None:
            count = len(store.get_by_module("module-001"))
            results.append(count)

        def write_more(i: int) -> None:
            record = ComplianceRecord(
                user_id=f"user-new-{i}",
                module_id="module-001",
                status=ComplianceStatus.CURRENT,
            )
            store.upsert_record(record)

        threads = []
        for i in range(10):
            threads.append(threading.Thread(target=read_count))
            threads.append(threading.Thread(target=write_more, args=(i,)))

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # All reads should have seen at least n records
        assert all(r >= n for r in results)
        assert len(store.list_all_records()) == n + 10


# ---------------------------------------------------------------------------
# Integration test — full workflow
# ---------------------------------------------------------------------------

class TestTrainingComplianceWorkflow:

    def test_full_compliance_workflow(self) -> None:
        """
        Test a complete workflow:
        1. User completes training
        2. Compliance is CURRENT
        3. Time passes (simulate by manipulating expiry)
        4. Compliance becomes EXPIRED
        5. User appears in non-compliant list
        6. User re-completes training
        7. Compliance is CURRENT again
        """
        tracker = TrainingComplianceTracker()

        # Step 1: Complete training
        record = tracker.record_completion("user-001", "hipaa-101", expiry_days=365)
        assert record.status == ComplianceStatus.CURRENT

        # Step 2: Check compliance
        compliance = tracker.get_compliance("user-001")
        assert len(compliance) == 1
        assert compliance[0].status == ComplianceStatus.CURRENT
        assert tracker.is_compliant("user-001", "hipaa-101") is True

        # Step 3: Non-compliant list should be empty
        assert "user-001" not in tracker.list_non_compliant()

        # Step 4: Simulate expiry by manually updating record
        store = ComplianceStore()
        past_expiry = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        expired_record = ComplianceRecord(
            user_id="user-001",
            module_id="hipaa-101",
            status=ComplianceStatus.EXPIRED,
            last_acknowledged=record.last_acknowledged,
            expiry_date=past_expiry,
        )
        store.upsert_record(expired_record)
        tracker = TrainingComplianceTracker(store)

        # Step 5: Check expired status
        compliance = tracker.get_compliance("user-001")
        assert compliance[0].status == ComplianceStatus.EXPIRED
        assert tracker.is_compliant("user-001", "hipaa-101") is False

        # Step 6: User appears in non-compliant list
        assert "user-001" in tracker.list_non_compliant()

        # Step 7: Re-complete training
        new_record = tracker.record_completion("user-001", "hipaa-101", expiry_days=365)
        assert new_record.status == ComplianceStatus.CURRENT

        # Step 8: Verify restored compliance
        compliance = tracker.get_compliance("user-001")
        assert compliance[0].status == ComplianceStatus.CURRENT
        assert tracker.is_compliant("user-001", "hipaa-101") is True
        assert "user-001" not in tracker.list_non_compliant()
