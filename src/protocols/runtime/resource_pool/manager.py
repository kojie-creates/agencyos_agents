"""
TenantResourcePoolManager -- WQ-UNI-3178 (Item 7)
=================================================
Per-tenant resource isolation for OBEXGATE runtime.

Maintains per-tenant ThreadPoolExecutor instances with configurable
max_workers and per-tenant Postgres connection pools. Prevents a single
noisy tenant from exhausting the shared process's thread pool and
connection pool.

Design:
  - TenantResourcePoolManager(max_workers_per_tenant=4, max_connections_per_tenant=2)
  - get_executor(tenant_id) -> ThreadPoolExecutor: returns or creates a
    per-tenant thread pool. Lazily created on first use.
  - get_connection_pool(tenant_id) -> ConnectionPool: returns or creates
    a per-tenant psycopg connection pool.
  - shutdown(tenant_id): tear down pools for a specific tenant.
  - shutdown_all(): tear down all pools (application shutdown).
  - Thread pools are sized by min(max_workers_per_tenant, max_agents * 2)
    when a GovernanceScope is known.
  - All pools are registered in a dict with a module-level threading.RLock
    for safe concurrent access.

Thread safety: All public methods are thread-safe via self._lock (RLock).
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any, Dict, Optional

if TYPE_CHECKING:
    from psycopg_pool import ConnectionPool

logger = logging.getLogger(__name__)


class TenantResourcePoolManager:
    """
    Per-tenant resource pool manager.

    Maintains separate ThreadPoolExecutor and ConnectionPool instances
    per tenant to prevent noisy-neighbor exhaustion.

    Usage:
        pool_manager = TenantResourcePoolManager(
            max_workers_per_tenant=4,
            max_connections_per_tenant=2,
        )

        executor = pool_manager.get_executor(tenant_id="tenant-123")
        future = executor.submit(some_fn, arg1, arg2)

        conn_pool = pool_manager.get_connection_pool(tenant_id="tenant-123")

        # On shutdown
        pool_manager.shutdown(tenant_id="tenant-123")
        pool_manager.shutdown_all()
    """

    def __init__(
        self,
        max_workers_per_tenant: int = 4,
        max_connections_per_tenant: int = 2,
    ) -> None:
        """
        Parameters
        ----------
        max_workers_per_tenant:
            Default max workers for each per-tenant ThreadPoolExecutor.
            Actual size is min(this value, max_agents * 2) when
            GovernanceScope.max_agents is known.
        max_connections_per_tenant:
            Max connections for each per-tenant ConnectionPool.
        """
        self._max_workers = max_workers_per_tenant
        self._max_connections = max_connections_per_tenant
        # tenant_id -> {"executor": ThreadPoolExecutor, "conn_pool": ConnectionPool}
        self._pools: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    # Thread pool management
    # ------------------------------------------------------------------

    def get_executor(
        self,
        tenant_id: str,
        max_workers: Optional[int] = None,
    ) -> ThreadPoolExecutor:
        """
        Return (or create) a per-tenant ThreadPoolExecutor.

        Parameters
        ----------
        tenant_id:
            Tenant identity.
        max_workers:
            Optional override for max_workers. If not provided, uses
            self._max_workers.

        Returns
        -------
        ThreadPoolExecutor
            The per-tenant executor. Lazily created on first access.
        """
        with self._lock:
            if tenant_id not in self._pools:
                self._pools[tenant_id] = {}
            tenant_pools = self._pools[tenant_id]

            if "executor" not in tenant_pools or tenant_pools["executor"] is None:
                workers = max_workers or self._max_workers
                tenant_pools["executor"] = ThreadPoolExecutor(
                    max_workers=workers,
                    thread_name_prefix=f"tenant-{tenant_id[:8]}",
                )
                logger.debug(
                    "Created thread pool for tenant %s (max_workers=%d)",
                    tenant_id,
                    workers,
                )

            return tenant_pools["executor"]

    # ------------------------------------------------------------------
    # Connection pool management
    # ------------------------------------------------------------------

    def get_connection_pool(
        self,
        tenant_id: str,
        dsn: Optional[str] = None,
        max_size: Optional[int] = None,
    ) -> "ConnectionPool":
        """
        Return (or create) a per-tenant psycopg connection pool.

        Parameters
        ----------
        tenant_id:
            Tenant identity.
        dsn:
            Postgres connection string. Required on first creation;
            ignored on subsequent calls.
        max_size:
            Max pool size. Defaults to self._max_connections.

        Returns
        -------
        ConnectionPool
            The per-tenant connection pool. Lazily created on first access.

        Raises
        ------
        ValueError
            If dsn is not provided on first creation.
        """
        from psycopg_pool import ConnectionPool as PsycopgConnectionPool
        from psycopg.rows import dict_row

        with self._lock:
            if tenant_id not in self._pools:
                self._pools[tenant_id] = {}
            tenant_pools = self._pools[tenant_id]

            if "conn_pool" not in tenant_pools or tenant_pools["conn_pool"] is None:
                if dsn is None:
                    raise ValueError(
                        "dsn is required on first call to get_connection_pool() "
                        f"for tenant {tenant_id!r}"
                    )
                pool_size = max_size or self._max_connections
                tenant_pools["conn_pool"] = PsycopgConnectionPool(
                    conninfo=dsn,
                    min_size=1,
                    max_size=pool_size,
                    kwargs={"row_factory": dict_row, "autocommit": True},
                    open=True,
                )
                logger.debug(
                    "Created connection pool for tenant %s (max_size=%d)",
                    tenant_id,
                    pool_size,
                )

            return tenant_pools["conn_pool"]

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------

    def shutdown(self, tenant_id: str) -> None:
        """
        Tear down pools for a specific tenant.

        Called on tenant deprovisioning. Closes the thread pool and
        connection pool, then removes the tenant from the registry.

        Parameters
        ----------
        tenant_id:
            Tenant identity to shut down.
        """
        with self._lock:
            tenant_pools = self._pools.pop(tenant_id, None)
            if tenant_pools is None:
                return

            # Shutdown thread pool
            executor = tenant_pools.get("executor")
            if executor is not None:
                try:
                    executor.shutdown(wait=False)
                except Exception as exc:
                    logger.warning(
                        "Error shutting down thread pool for tenant %s: %s",
                        tenant_id,
                        exc,
                    )

            # Close connection pool
            conn_pool = tenant_pools.get("conn_pool")
            if conn_pool is not None:
                try:
                    conn_pool.close()
                except Exception as exc:
                    logger.warning(
                        "Error closing connection pool for tenant %s: %s",
                        tenant_id,
                        exc,
                    )

            logger.info("Shut down resource pools for tenant %s", tenant_id)

    def shutdown_all(self) -> None:
        """Tear down all pools (application shutdown)."""
        with self._lock:
            tenant_ids = list(self._pools.keys())
            for tenant_id in tenant_ids:
                self.shutdown(tenant_id)
            logger.info("All tenant resource pools shut down")

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def active_tenants(self) -> list[str]:
        """Return list of tenant IDs with active pools."""
        with self._lock:
            return list(self._pools.keys())

    def pool_stats(self) -> dict[str, dict[str, Any]]:
        """
        Return summary stats for all tenant pools.

        Returns
        -------
        dict[str, dict]
            Mapping of tenant_id -> stats dict.
        """
        with self._lock:
            stats: dict[str, dict[str, Any]] = {}
            for tenant_id, tenant_pools in self._pools.items():
                tstats: dict[str, Any] = {}
                executor = tenant_pools.get("executor")
                if executor is not None:
                    tstats["executor"] = {
                        "max_workers": executor._max_workers,  # type: ignore[attr-defined]
                    }
                conn_pool = tenant_pools.get("conn_pool")
                if conn_pool is not None:
                    tstats["conn_pool"] = {
                        "min_size": conn_pool.min_size,
                        "max_size": conn_pool.max_size,
                    }
                stats[tenant_id] = tstats
            return stats
