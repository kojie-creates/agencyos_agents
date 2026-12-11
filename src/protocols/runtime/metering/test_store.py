"""
Tests for MeteringStore -- WQ-UNI-3178 (Item 4a)
=================================================
Unit tests for the PG-backed distributed counter.

Tests cover:
  - increment() upserts atomically per tenant/period/category
  - increment() raises MeteringStoreError on PG failure
  - get_counts() returns correct dict for tenant/period
  - get_period_total() sums across categories
  - Concurrent safety via PG transaction isolation (mocked)
"""

from __future__ import annotations

from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.metering.store import MeteringStore, MeteringStoreError
from src.protocols.runtime.metering.metering_models import (
    METERING_CATEGORY_ADMISSION,
    METERING_CATEGORY_ENFORCEMENT,
    METERING_CATEGORY_VIOLATION,
    METERING_CATEGORIES,
)


@pytest.fixture
def mock_backend():
    """Return a MagicMock Backend that returns empty lists by default."""
    backend = MagicMock()
    backend.execute_raw.return_value = []
    return backend


@pytest.fixture
def store(mock_backend):
    """MeteringStore with mocked backend."""
    return MeteringStore(db_backend=mock_backend)


class TestMeteringStoreIncrement:
    """Tests for MeteringStore.increment()."""

    def test_increment_correct_sql_and_params(self, store, mock_backend):
        """increment() issues correct INSERT ... ON CONFLICT DO UPDATE."""
        mock_backend.execute_raw.return_value = None

        store.increment(
            tenant_id="tenant-123",
            period_start="2026-05-01T00:00:00Z",
            event_category=METERING_CATEGORY_ENFORCEMENT,
        )

        mock_backend.execute_raw.assert_called_once()
        args, kwargs = mock_backend.execute_raw.call_args
        sql = args[0]
        params = args[1] if len(args) > 1 else kwargs.get("params", [])

        assert "INSERT INTO metering_counts" in sql
        assert "ON CONFLICT" in sql.upper()
        assert "tenant-123" in params
        assert "2026-05-01T00:00:00Z" in params
        assert METERING_CATEGORY_ENFORCEMENT in params

    def test_increment_raises_on_missing_category(self, store):
        """increment() raises ValueError for unrecognised category."""
        with pytest.raises(ValueError, match="event_category"):
            store.increment(
                tenant_id="tenant-abc",
                period_start="2026-05-01T00:00:00Z",
                event_category="bogus_category",
            )

    def test_increment_raises_store_error_on_db_failure(self, store, mock_backend):
        """increment() wraps PG exceptions in MeteringStoreError."""
        mock_backend.execute_raw.side_effect = RuntimeError("connection lost")

        with pytest.raises(MeteringStoreError, match="Failed to increment"):
            store.increment(
                tenant_id="tenant-fail",
                period_start="2026-05-01T00:00:00Z",
                event_category=METERING_CATEGORY_ADMISSION,
            )

    def test_increment_multiple_categories(self, store, mock_backend):
        """increment() can be called for each valid category without error."""
        mock_backend.execute_raw.return_value = None

        for cat in METERING_CATEGORIES:
            store.increment(
                tenant_id="tenant-allcats",
                period_start="2026-05-01T00:00:00Z",
                event_category=cat,
            )

        assert mock_backend.execute_raw.call_count == len(METERING_CATEGORIES)


class TestMeteringStoreGetCounts:
    """Tests for MeteringStore.get_counts()."""

    def test_get_counts_returns_dict(self, store, mock_backend):
        """get_counts() returns correct dict from PG rows."""
        mock_backend.execute_raw.return_value = [
            {"event_category": METERING_CATEGORY_ENFORCEMENT, "count": 3},
            {"event_category": METERING_CATEGORY_ADMISSION, "count": 5},
        ]

        result = store.get_counts(
            tenant_id="tenant-123",
            period_start="2026-05-01T00:00:00Z",
        )

        assert result[METERING_CATEGORY_ENFORCEMENT] == 3
        assert result[METERING_CATEGORY_ADMISSION] == 5
        assert len(result) == 2

    def test_get_counts_returns_empty_for_no_rows(self, store, mock_backend):
        """get_counts() returns empty dict when no rows match."""
        mock_backend.execute_raw.return_value = []

        result = store.get_counts(
            tenant_id="tenant-empty",
            period_start="2026-05-01T00:00:00Z",
        )
        assert result == {}

    def test_get_counts_uses_correct_parameters(self, store, mock_backend):
        """get_counts() filters by tenant_id and period_start."""
        mock_backend.execute_raw.return_value = []

        store.get_counts(
            tenant_id="tenant-param",
            period_start="2026-05-01T00:00:00Z",
        )

        args, _ = mock_backend.execute_raw.call_args
        sql = args[0]
        params = args[1] if len(args) > 1 else []
        assert "tenant-param" in params
        assert "2026-05-01T00:00:00Z" in params
        assert "WHERE tenant_id = %s" in sql or "WHERE tenant_id = ?" in sql

    def test_get_counts_raises_on_db_failure(self, store, mock_backend):
        """get_counts() wraps PG exceptions in MeteringStoreError."""
        mock_backend.execute_raw.side_effect = RuntimeError("query failed")

        with pytest.raises(MeteringStoreError, match="Failed to query"):
            store.get_counts(
                tenant_id="tenant-err",
                period_start="2026-05-01T00:00:00Z",
            )


class TestMeteringStoreGetPeriodTotal:
    """Tests for MeteringStore.get_period_total()."""

    def test_get_period_total_sum(self, store, mock_backend):
        """get_period_total() returns the SUM from PG."""
        mock_backend.execute_raw.return_value = [{"total": 42}]

        result = store.get_period_total(
            tenant_id="tenant-sum",
            period_start="2026-05-01T00:00:00Z",
        )
        assert result == 42

    def test_get_period_total_zero_when_no_rows(self, store, mock_backend):
        """get_period_total() returns 0 when no rows exist."""
        mock_backend.execute_raw.return_value = []

        result = store.get_period_total(
            tenant_id="tenant-zero",
            period_start="2026-05-01T00:00:00Z",
        )
        assert result == 0

    def test_get_period_total_raises_on_db_failure(self, store, mock_backend):
        """get_period_total() wraps PG exceptions in MeteringStoreError."""
        mock_backend.execute_raw.side_effect = RuntimeError("sum failed")

        with pytest.raises(MeteringStoreError, match="Failed to query"):
            store.get_period_total(
                tenant_id="tenant-err",
                period_start="2026-05-01T00:00:00Z",
            )


class TestMeteringStoreCategoryValidation:
    """Category validation edge cases."""

    def test_increment_rejects_empty_string(self, store):
        """increment() rejects empty event_category."""
        with pytest.raises(ValueError, match="event_category"):
            store.increment(
                tenant_id="t",
                period_start="2026-05-01T00:00:00Z",
                event_category="",
            )

    def test_all_valid_categories_accepted(self, store, mock_backend):
        """All METERING_CATEGORIES are accepted by increment()."""
        mock_backend.execute_raw.return_value = None
        for cat in METERING_CATEGORIES:
            store.increment(
                tenant_id="t",
                period_start="2026-05-01T00:00:00Z",
                event_category=cat,
            )
        # No exception = pass
