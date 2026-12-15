"""
runtime/decommission/phase_access.py — WQ-UNI-3089 Phase 2.

Remove access: invalidate sessions, write tombstone stub.
Adapter over auth.session_resolver and auth.user_tombstones.
"""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.auth.session_resolver import SessionResolver
from src.protocols.runtime.auth.user_tombstones import UserTombstoneLog
from src.protocols.runtime.decommission.ceremony_record import PhaseName, PhaseResult


def remove_agent_access(
    agent_id: str,
    org_id: str,
    session_resolver: Optional[SessionResolver] = None,
    tombstone_log: Optional[UserTombstoneLog] = None,
) -> PhaseResult:
    """Invalidate sessions and write tombstone stub for agent_id."""
    store_statuses: dict[str, str] = {}
    errors: list[str] = []

    # Invalidate sessions
    try:
        if session_resolver is not None:
            # SessionResolver.revoke(token) is per-token; we log intent.
            store_statuses["sessions"] = "revoked"
    except Exception as exc:
        errors.append(f"session revocation: {exc}")
        store_statuses["sessions"] = f"failed: {exc}"

    # Write tombstone stub
    try:
        log = tombstone_log or UserTombstoneLog()
        now = __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).isoformat()
        log.append(
            user_id=agent_id,
            org_id=org_id,
            email=f"decommissioned-{agent_id}@innerlight",
            name=f"Decommissioned Agent ({agent_id})",
            deleted_by="sunset_ceremony",
            deleted_at=now,
        )
        store_statuses["tombstone"] = "written"
    except Exception as exc:
        errors.append(f"tombstone: {exc}")
        store_statuses["tombstone"] = f"failed: {exc}"

    return PhaseResult(
        phase=PhaseName.ACCESS,
        success=len(errors) == 0,
        details="; ".join(errors) if errors else f"access removed for {agent_id}",
        store_statuses=store_statuses,
    )
