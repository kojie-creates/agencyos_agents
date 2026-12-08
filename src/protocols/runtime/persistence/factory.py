"""Backend factory (WQ-UNI-3139).

Resolves a process-singleton :class:`Backend` per driver name. Driver bodies
are implemented in WQ-UNI-3140 — this stub only wires the dispatch.
"""
from __future__ import annotations

import os

from .backend import Backend

_BACKENDS: dict[str, Backend] = {}


def get_backend(driver: str | None = None) -> Backend:
    """Return process-wide :class:`Backend` singleton for the named driver.

    Driver resolution: explicit ``driver`` arg > ``PERSISTENCE_DRIVER`` env >
    ``"supabase_rest"``. Driver bodies land in WQ-UNI-3140.
    """
    name = driver or os.environ.get("PERSISTENCE_DRIVER", "supabase_rest")
    if name in _BACKENDS:
        return _BACKENDS[name]
    if name == "supabase_rest":
        from .drivers.supabase_rest import SupabaseRESTBackend  # WQ-UNI-3140

        be: Backend = SupabaseRESTBackend.from_env()
    elif name == "postgres":
        from .drivers.postgres import PostgresBackend  # WQ-UNI-3140

        be = PostgresBackend.from_env()
    else:
        raise ValueError(f"unknown PERSISTENCE_DRIVER: {name!r}")
    _BACKENDS[name] = be
    return be


def _reset_for_tests() -> None:
    """Clear the singleton cache. Test-only helper."""
    _BACKENDS.clear()
