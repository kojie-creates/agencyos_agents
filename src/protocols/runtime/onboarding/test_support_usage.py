"""
Tests for WQ-UNI-153 — Support Usage Tracking & Threshold Enforcement.

Covers:
  - SupportUsageRecord dataclass frozen and complete
  - UsageThresholdResult dataclass frozen and complete
  - SupportUsageTracker.record() persists record to store
  - SupportUsageTracker.check_threshold() returns correct result
  - SupportUsageTracker.check_threshold() detects exceeded threshold
  - SupportUsageTracker.get_usage() returns usage history
  - Tier-based thresholds enforced correctly
  - Thresholds are per (user_id, request_type) pair
  - All timestamps are ISO8601 UTC
  - SupportUsageStore lookup methods
  - to_dict() methods are complete
"""

from __future__ import annotations

import dataclasses
import pytest

from src.protocols.runtime.onboarding.support_usage import (
    SupportUsageRecord,
    UsageThresholdResult,
    SupportUsageStore,
    SupportUsageTracker,
    DEFAULT_THRESHOLDS,
)
from src.protocols.runtime.onboarding.tier_access import AccessTier


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_store_and_tracker() -> tuple[SupportUsageStore, SupportUsageTracker]:
    """Create a fresh store and tracker."""
    store = SupportUsageStore()
    tracker = SupportUsageTracker(store)
    return store, tracker


# ---------------------------------------------------------------------------
# Dataclass frozen tests
# ---------------------------------------------------------------------------

class TestDataclassFrozen:

    def test_support_usage_record_is_frozen(self) -> None:
        # Verify frozen by attempting mutation
        record = SupportUsageRecord(
            user_id="user-001",
            request_type="chat",
            used_at="2026-04-14T10:00:00+00:00",
            tier=AccessTier.FREE,
        )
        # Frozen dataclasses raise AttributeError on assignment
        with pytest.raises((AttributeError, dataclasses.FrozenInstanceError)):
            record.user_id = "user-002"  # type: ignore

    def test_usage_threshold_result_is_frozen(self) -> None:
        result = UsageThresholdResult(
            user_id="user-001",
            request_type="chat",
            usage_count=5,
            threshold=10,
            exceeded=False,
        )
        with pytest.raises((AttributeError, dataclasses.FrozenInstanceError)):
            result.user_id = "user-002"  # type: ignore


# ---------------------------------------------------------------------------
# SupportUsageRecord
# ---------------------------------------------------------------------------

class TestSupportUsageRecord:

    def test_record_creation(self) -> None:
        record = SupportUsageRecord(
            user_id="user-001",
            request_type="chat",
            used_at="2026-04-14T10:00:00+00:00",
            tier=AccessTier.FREE,
        )
        assert record.user_id == "user-001"
        assert record.request_type == "chat"
        assert record.used_at == "2026-04-14T10:00:00+00:00"
        assert record.tier == AccessTier.FREE

    def test_to_dict_contains_all_fields(self) -> None:
        record = SupportUsageRecord(
            user_id="user-001",
            request_type="email",
            used_at="2026-04-14T12:30:00+00:00",
            tier=AccessTier.STANDARD,
        )
        d = record.to_dict()
        assert d["user_id"] == "user-001"
        assert d["request_type"] == "email"
        assert d["used_at"] == "2026-04-14T12:30:00+00:00"
        assert d["tier"] == "standard"

    def test_tier_serializes_as_string(self) -> None:
        record = SupportUsageRecord(
            user_id="user-001",
            request_type="phone",
            used_at="2026-04-14T14:00:00+00:00",
            tier=AccessTier.PROFESSIONAL,
        )
        d = record.to_dict()
        assert d["tier"] == "professional"
        assert isinstance(d["tier"], str)


# ---------------------------------------------------------------------------
# UsageThresholdResult
# ---------------------------------------------------------------------------

class TestUsageThresholdResult:

    def test_result_creation(self) -> None:
        result = UsageThresholdResult(
            user_id="user-001",
            request_type="chat",
            usage_count=5,
            threshold=10,
            exceeded=False,
        )
        assert result.user_id == "user-001"
        assert result.request_type == "chat"
        assert result.usage_count == 5
        assert result.threshold == 10
        assert result.exceeded is False

    def test_exceeded_true_when_at_threshold(self) -> None:
        result = UsageThresholdResult(
            user_id="user-001",
            request_type="chat",
            usage_count=10,
            threshold=10,
            exceeded=True,
        )
        assert result.exceeded is True

    def test_to_dict_contains_all_fields(self) -> None:
        result = UsageThresholdResult(
            user_id="user-001",
            request_type="email",
            usage_count=50,
            threshold=100,
            exceeded=False,
        )
        d = result.to_dict()
        assert d["user_id"] == "user-001"
        assert d["request_type"] == "email"
        assert d["usage_count"] == 50
        assert d["threshold"] == 100
        assert d["exceeded"] is False


# ---------------------------------------------------------------------------
# SupportUsageTracker.record
# ---------------------------------------------------------------------------

class TestSupportUsageTrackerRecord:

    def test_record_persists_to_store(self) -> None:
        store, tracker = _make_store_and_tracker()
        record = tracker.record(
            user_id="user-001",
            request_type="chat",
            tier=AccessTier.FREE,
        )
        records = store.get_usage_by_user("user-001")
        assert len(records) == 1
        assert records[0].user_id == "user-001"
        assert records[0].request_type == "chat"
        assert records[0].tier == AccessTier.FREE

    def test_record_returns_support_usage_record(self) -> None:
        _, tracker = _make_store_and_tracker()
        record = tracker.record(
            user_id="user-001",
            request_type="email",
            tier=AccessTier.STANDARD,
        )
        assert isinstance(record, SupportUsageRecord)

    def test_record_has_iso8601_utc_timestamp(self) -> None:
        _, tracker = _make_store_and_tracker()
        record = tracker.record(
            user_id="user-001",
            request_type="chat",
            tier=AccessTier.FREE,
        )
        # Should be parseable as ISO8601
        from datetime import datetime
        dt = datetime.fromisoformat(record.used_at)
        assert dt.tzinfo is not None

    def test_multiple_records_accumulate(self) -> None:
        store, tracker = _make_store_and_tracker()
        tracker.record("user-001", "chat", AccessTier.FREE)
        tracker.record("user-001", "chat", AccessTier.FREE)
        tracker.record("user-001", "chat", AccessTier.FREE)
        records = store.get_usage_by_user_and_type("user-001", "chat")
        assert len(records) == 3

    def test_records_are_independent_per_user(self) -> None:
        store, tracker = _make_store_and_tracker()
        tracker.record("user-001", "chat", AccessTier.FREE)
        tracker.record("user-002", "chat", AccessTier.STANDARD)
        user1_records = store.get_usage_by_user("user-001")
        user2_records = store.get_usage_by_user("user-002")
        assert len(user1_records) == 1
        assert len(user2_records) == 1
        assert user1_records[0].tier == AccessTier.FREE
        assert user2_records[0].tier == AccessTier.STANDARD


# ---------------------------------------------------------------------------
# SupportUsageTracker.check_threshold
# ---------------------------------------------------------------------------

class TestSupportUsageTrackerCheckThreshold:

    def test_returns_threshold_result(self) -> None:
        _, tracker = _make_store_and_tracker()
        result = tracker.check_threshold("user-001", "chat")
        assert isinstance(result, UsageThresholdResult)

    def test_usage_count_zero_for_new_user(self) -> None:
        _, tracker = _make_store_and_tracker()
        result = tracker.check_threshold("user-001", "chat")
        assert result.usage_count == 0

    def test_usage_count_increases_with_records(self) -> None:
        _, tracker = _make_store_and_tracker()
        tracker.record("user-001", "chat", AccessTier.FREE)
        tracker.record("user-001", "chat", AccessTier.FREE)
        result = tracker.check_threshold("user-001", "chat")
        assert result.usage_count == 2

    def test_threshold_based_on_tier(self) -> None:
        store, tracker = _make_store_and_tracker()
        # FREE tier = 10 requests/day
        tracker.record("user-001", "chat", AccessTier.FREE)
        result = tracker.check_threshold("user-001", "chat")
        assert result.threshold == 10

        # Add more records to change effective tier
        for _ in range(9):
            tracker.record("user-002", "chat", AccessTier.STANDARD)
        result = tracker.check_threshold("user-002", "chat")
        assert result.threshold == 100

    def test_exceeded_false_when_under_threshold(self) -> None:
        _, tracker = _make_store_and_tracker()
        for _ in range(5):
            tracker.record("user-001", "chat", AccessTier.FREE)
        result = tracker.check_threshold("user-001", "chat")
        assert result.exceeded is False

    def test_exceeded_true_when_at_threshold(self) -> None:
        _, tracker = _make_store_and_tracker()
        # FREE tier = 10 requests/day
        for _ in range(10):
            tracker.record("user-001", "chat", AccessTier.FREE)
        result = tracker.check_threshold("user-001", "chat")
        assert result.exceeded is True

    def test_exceeded_true_when_over_threshold(self) -> None:
        _, tracker = _make_store_and_tracker()
        for _ in range(15):
            tracker.record("user-001", "chat", AccessTier.FREE)
        result = tracker.check_threshold("user-001", "chat")
        assert result.exceeded is True

    def test_per_user_request_type_pair(self) -> None:
        _, tracker = _make_store_and_tracker()
        # User makes 10 chat requests (at threshold)
        for _ in range(10):
            tracker.record("user-001", "chat", AccessTier.FREE)
        # User makes 5 email requests (under threshold)
        for _ in range(5):
            tracker.record("user-001", "email", AccessTier.FREE)

        chat_result = tracker.check_threshold("user-001", "chat")
        email_result = tracker.check_threshold("user-001", "email")

        assert chat_result.exceeded is True
        assert chat_result.usage_count == 10
        assert email_result.exceeded is False
        assert email_result.usage_count == 5


# ---------------------------------------------------------------------------
# SupportUsageTracker.get_usage
# ---------------------------------------------------------------------------

class TestSupportUsageTrackerGetUsage:

    def test_returns_list_of_records(self) -> None:
        _, tracker = _make_store_and_tracker()
        tracker.record("user-001", "chat", AccessTier.FREE)
        tracker.record("user-001", "chat", AccessTier.FREE)
        usage = tracker.get_usage("user-001")
        assert isinstance(usage, list)
        assert all(isinstance(r, SupportUsageRecord) for r in usage)

    def test_returns_all_records_for_user(self) -> None:
        _, tracker = _make_store_and_tracker()
        tracker.record("user-001", "chat", AccessTier.FREE)
        tracker.record("user-001", "email", AccessTier.FREE)
        tracker.record("user-001", "phone", AccessTier.FREE)
        usage = tracker.get_usage("user-001")
        assert len(usage) == 3

    def test_returns_empty_for_unknown_user(self) -> None:
        _, tracker = _make_store_and_tracker()
        usage = tracker.get_usage("unknown-user")
        assert usage == []


# ---------------------------------------------------------------------------
# Tier-based thresholds
# ---------------------------------------------------------------------------

class TestTierBasedThresholds:

    def test_free_tier_threshold_is_10(self) -> None:
        _, tracker = _make_store_and_tracker()
        for _ in range(10):
            tracker.record("user-001", "chat", AccessTier.FREE)
        result = tracker.check_threshold("user-001", "chat")
        assert result.threshold == 10

    def test_standard_tier_threshold_is_100(self) -> None:
        _, tracker = _make_store_and_tracker()
        for _ in range(50):
            tracker.record("user-001", "chat", AccessTier.STANDARD)
        result = tracker.check_threshold("user-001", "chat")
        assert result.threshold == 100

    def test_professional_tier_threshold_is_1000(self) -> None:
        _, tracker = _make_store_and_tracker()
        for _ in range(100):
            tracker.record("user-001", "chat", AccessTier.PROFESSIONAL)
        result = tracker.check_threshold("user-001", "chat")
        assert result.threshold == 1000

    def test_enterprise_tier_threshold_is_10000(self) -> None:
        _, tracker = _make_store_and_tracker()
        for _ in range(500):
            tracker.record("user-001", "chat", AccessTier.ENTERPRISE)
        result = tracker.check_threshold("user-001", "chat")
        assert result.threshold == 10000

    def test_default_thresholds_match_constants(self) -> None:
        _, tracker = _make_store_and_tracker()
        # Verify DEFAULT_THRESHOLDS dict has expected values
        assert DEFAULT_THRESHOLDS[AccessTier.FREE] == 10
        assert DEFAULT_THRESHOLDS[AccessTier.STANDARD] == 100
        assert DEFAULT_THRESHOLDS[AccessTier.PROFESSIONAL] == 1000
        assert DEFAULT_THRESHOLDS[AccessTier.ENTERPRISE] == 10000

    def test_custom_thresholds_can_be_overridden(self) -> None:
        store = SupportUsageStore()
        custom_thresholds = {
            AccessTier.FREE: 5,
            AccessTier.STANDARD: 50,
            AccessTier.PROFESSIONAL: 500,
            AccessTier.ENTERPRISE: 5000,
        }
        tracker = SupportUsageTracker(store, thresholds=custom_thresholds)
        for _ in range(5):
            tracker.record("user-001", "chat", AccessTier.FREE)
        result = tracker.check_threshold("user-001", "chat")
        assert result.threshold == 5


# ---------------------------------------------------------------------------
# SupportUsageStore
# ---------------------------------------------------------------------------

class TestSupportUsageStore:

    def test_record_usage_persists(self) -> None:
        store = SupportUsageStore()
        record = SupportUsageRecord(
            user_id="user-001",
            request_type="chat",
            used_at="2026-04-14T10:00:00+00:00",
            tier=AccessTier.FREE,
        )
        store.record_usage(record)
        records = store.get_usage_by_user("user-001")
        assert len(records) == 1
        assert records[0] == record

    def test_get_usage_by_user_and_type(self) -> None:
        store = SupportUsageStore()
        record1 = SupportUsageRecord(
            user_id="user-001",
            request_type="chat",
            used_at="2026-04-14T10:00:00+00:00",
            tier=AccessTier.FREE,
        )
        record2 = SupportUsageRecord(
            user_id="user-001",
            request_type="email",
            used_at="2026-04-14T11:00:00+00:00",
            tier=AccessTier.FREE,
        )
        store.record_usage(record1)
        store.record_usage(record2)
        chat_records = store.get_usage_by_user_and_type("user-001", "chat")
        assert len(chat_records) == 1
        assert chat_records[0].request_type == "chat"

    def test_get_usage_today(self) -> None:
        store = SupportUsageStore()
        from datetime import datetime, timezone
        today = datetime.now(timezone.utc).isoformat()
        yesterday = "2020-01-01T10:00:00+00:00"

        record1 = SupportUsageRecord(
            user_id="user-001",
            request_type="chat",
            used_at=today,
            tier=AccessTier.FREE,
        )
        record2 = SupportUsageRecord(
            user_id="user-001",
            request_type="chat",
            used_at=yesterday,
            tier=AccessTier.FREE,
        )
        store.record_usage(record1)
        store.record_usage(record2)

        today_records = store.get_usage_today("user-001", "chat")
        assert len(today_records) == 1
        assert today_records[0].used_at == today

    def test_list_all_records(self) -> None:
        store = SupportUsageStore()
        store.record_usage(SupportUsageRecord(
            user_id="user-001", request_type="chat",
            used_at="2026-04-14T10:00:00+00:00", tier=AccessTier.FREE,
        ))
        store.record_usage(SupportUsageRecord(
            user_id="user-002", request_type="email",
            used_at="2026-04-14T11:00:00+00:00", tier=AccessTier.STANDARD,
        ))
        all_records = store.list_all_records()
        assert len(all_records) == 2


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestSupportUsageStoreThreadSafety:

    def test_concurrent_writes(self) -> None:
        import threading
        import uuid

        store = SupportUsageStore()
        n = 50

        def write(i: int) -> None:
            record = SupportUsageRecord(
                user_id=f"user-{i}",
                request_type="chat",
                used_at="2026-04-14T10:00:00+00:00",
                tier=AccessTier.FREE,
            )
            store.record_usage(record)

        threads = [threading.Thread(target=write, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(store.list_all_records()) == n
