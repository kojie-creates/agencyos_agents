"""
Tests for TenantResourcePoolManager -- WQ-UNI-3178 (Item 4f)
=============================================================
Unit tests for per-tenant resource pool isolation.

Tests cover:
  - get_executor() creates per-tenant ThreadPoolExecutor on first call
  - get_executor() returns same executor for same tenant
  - Different tenants get different executors (isolation)
  - get_connection_pool() raises ValueError without dsn on first call
  - shutdown() tears down pools for a specific tenant
  - shutdown_all() tears down all pools
  - active_tenants() returns correct tenant list
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.resource_pool.manager import TenantResourcePoolManager


@pytest.fixture
def pool_manager():
    """Return a fresh TenantResourcePoolManager with default settings."""
    return TenantResourcePoolManager(
        max_workers_per_tenant=4,
        max_connections_per_tenant=2,
    )


class TestTenantResourcePoolExecutor:
    """Tests for get_executor()."""

    def test_get_executor_creates_on_first_call(self, pool_manager):
        """get_executor() creates a new ThreadPoolExecutor for the tenant."""
        executor = pool_manager.get_executor(tenant_id="tenant-new")
        assert isinstance(executor, ThreadPoolExecutor)
        assert executor._max_workers == 4

    def test_get_executor_returns_same_instance(self, pool_manager):
        """get_executor() returns the same executor for repeated calls."""
        e1 = pool_manager.get_executor(tenant_id="tenant-same")
        e2 = pool_manager.get_executor(tenant_id="tenant-same")
        assert e1 is e2

    def test_get_executor_different_tenants_different_pools(self, pool_manager):
        """get_executor() returns different executors for different tenants."""
        e_a = pool_manager.get_executor(tenant_id="tenant-a")
        e_b = pool_manager.get_executor(tenant_id="tenant-b")
        assert e_a is not e_b

    def test_get_executor_custom_max_workers(self, pool_manager):
        """get_executor() accepts max_workers override."""
        executor = pool_manager.get_executor(tenant_id="t-custom", max_workers=8)
        assert executor._max_workers == 8

    def test_get_executor_thread_safety(self, pool_manager):
        """get_executor() is thread-safe under concurrent access."""
        errors = []

        def get_and_check(tid: str):
            try:
                ex = pool_manager.get_executor(tenant_id=tid)
                assert isinstance(ex, ThreadPoolExecutor)
            except Exception as e:
                errors.append(e)

        threads = [
            threading.Thread(target=get_and_check, args=(f"tenant-{i}",))
            for i in range(10)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert len(pool_manager.active_tenants()) == 10


class TestTenantResourcePoolConnection:
    """Tests for get_connection_pool()."""

    def test_get_connection_pool_raises_without_dsn(self, pool_manager):
        """get_connection_pool() raises ValueError without dsn on first call."""
        with pytest.raises(ValueError, match="dsn is required"):
            pool_manager.get_connection_pool(tenant_id="t-nodsn")

    def test_get_connection_pool_creates_with_dsn(self, pool_manager):
        """get_connection_pool() creates a pool when dsn is provided."""
        with patch("psycopg_pool.ConnectionPool") as mock_pool_cls:
            mock_pool = MagicMock()
            mock_pool_cls.return_value = mock_pool

            pool = pool_manager.get_connection_pool(
                tenant_id="t-dsn",
                dsn="postgresql://user:pass@localhost/db",
            )
            assert pool is mock_pool

    def test_get_connection_pool_returns_same_instance(self, pool_manager):
        """get_connection_pool() returns the same pool for repeated calls."""
        with patch("psycopg_pool.ConnectionPool") as mock_pool_cls:
            mock_pool_cls.return_value = MagicMock()

            p1 = pool_manager.get_connection_pool(
                tenant_id="t-repeat",
                dsn="postgresql://user:pass@localhost/db",
            )
            p2 = pool_manager.get_connection_pool(
                tenant_id="t-repeat",
                dsn="postgresql://user:pass@localhost/db",
            )
            assert p1 is p2
            # PsycopgConnectionPool should only be called once
            assert mock_pool_cls.call_count == 1


class TestTenantResourcePoolShutdown:
    """Tests for shutdown and shutdown_all."""

    def test_shutdown_removes_tenant(self, pool_manager):
        """shutdown() removes the tenant from active pools."""
        pool_manager.get_executor(tenant_id="t-shutdown")
        assert "t-shutdown" in pool_manager.active_tenants()

        pool_manager.shutdown(tenant_id="t-shutdown")
        assert "t-shutdown" not in pool_manager.active_tenants()

    def test_shutdown_unknown_tenant_is_noop(self, pool_manager):
        """shutdown() does nothing for an unknown tenant."""
        # Should not raise
        pool_manager.shutdown(tenant_id="nonexistent")

    def test_shutdown_all_clears_all(self, pool_manager):
        """shutdown_all() removes all tenants."""
        pool_manager.get_executor(tenant_id="t-a")
        pool_manager.get_executor(tenant_id="t-b")
        pool_manager.get_executor(tenant_id="t-c")
        assert len(pool_manager.active_tenants()) == 3

        pool_manager.shutdown_all()
        assert len(pool_manager.active_tenants()) == 0

    def test_shutdown_closes_executor(self, pool_manager):
        """shutdown() calls executor.shutdown()."""
        pool_manager.get_executor(tenant_id="t-exec")
        with patch.object(pool_manager._pools["t-exec"]["executor"], "shutdown") as mock_shutdown:
            pool_manager.shutdown(tenant_id="t-exec")
            mock_shutdown.assert_called_once_with(wait=False)


class TestTenantResourcePoolIntrospection:
    """Tests for active_tenants and pool_stats."""

    def test_active_tenants_initial(self, pool_manager):
        """active_tenants() is empty initially."""
        assert pool_manager.active_tenants() == []

    def test_active_tenants_after_creation(self, pool_manager):
        """active_tenants() lists created tenants."""
        pool_manager.get_executor(tenant_id="t-active")
        assert "t-active" in pool_manager.active_tenants()

    def test_pool_stats_returns_executor_info(self, pool_manager):
        """pool_stats() includes executor max_workers."""
        pool_manager.get_executor(tenant_id="t-stats", max_workers=6)
        stats = pool_manager.pool_stats()
        assert "t-stats" in stats
        assert stats["t-stats"]["executor"]["max_workers"] == 6

    def test_default_constructor_values(self):
        """TenantResourcePoolManager uses sensible defaults."""
        pm = TenantResourcePoolManager()
        assert pm._max_workers == 4
        assert pm._max_connections == 2
