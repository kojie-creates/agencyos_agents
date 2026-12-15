"""
Resource Pool -- WQ-UNI-3178 (Item 7)
=====================================
Per-tenant resource isolation for OBEXGATE runtime.

Provides TenantResourcePoolManager for managing per-tenant thread pools
and connection pools, preventing noisy-neighbor exhaustion.

Exports:
    TenantResourcePoolManager -- per-tenant thread/connection pool manager
"""

from src.protocols.runtime.resource_pool.manager import TenantResourcePoolManager

__all__ = ["TenantResourcePoolManager"]
