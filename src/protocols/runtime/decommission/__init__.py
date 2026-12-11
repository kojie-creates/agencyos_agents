"""
runtime/decommission/ — WQ-UNI-3089 Sunset Ceremony Protocol.

Composes existing primitives into atomic sunset ceremony for agent decommission.
Prevents zombie agents with active credentials.

Public API:
    decommission_agent(agent_id, org_id) -> CeremonyRecord
"""

from __future__ import annotations

from src.protocols.runtime.decommission.ceremony_record import CeremonyRecord, CeremonyStatus
from src.protocols.runtime.decommission.ceremony_store import CeremonyStore
from src.protocols.runtime.decommission.orchestrator import execute_ceremony

DEFAULT_STORE: CeremonyStore | None = None


def decommission_agent(
    agent_id: str,
    org_id: str,
    store: CeremonyStore | None = None,
    project_root: str | None = None,
) -> CeremonyRecord:
    """Execute full sunset ceremony for agent_id. Returns final record."""
    global DEFAULT_STORE
    ceremony_store = store or DEFAULT_STORE or CeremonyStore()
    if DEFAULT_STORE is None:
        DEFAULT_STORE = ceremony_store
    return execute_ceremony(agent_id, org_id, ceremony_store, project_root)


def get_ceremony(ceremony_id: str) -> CeremonyRecord | None:
    """Retrieve ceremony record by ID."""
    store = DEFAULT_STORE or CeremonyStore()
    return store.get(ceremony_id)


def list_ceremonies(agent_id: str) -> list[CeremonyRecord]:
    """List all ceremonies for an agent."""
    store = DEFAULT_STORE or CeremonyStore()
    return store.list_by_agent(agent_id)


__all__ = [
    "CeremonyRecord",
    "CeremonyStatus",
    "decommission_agent",
    "get_ceremony",
    "list_ceremonies",
]
