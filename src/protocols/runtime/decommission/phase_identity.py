"""
runtime/decommission/phase_identity.py — WQ-UNI-3089 Phase 5.

Decommission agent identity: revoke identity bindings in IdentityStore.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.decommission.ceremony_record import PhaseName, PhaseResult
from src.protocols.runtime.governance.identity_schema import (
    BindingType,
    IdentityBindingRecord,
    IdentityType,
    TrustLevel,
    VerificationState,
)
from src.protocols.runtime.governance.identity_store import get_identity_store


def decommission_identity(
    agent_id: str,
    org_id: str,
) -> PhaseResult:
    """Revoke all identity bindings for agent_id in IdentityStore."""
    store_statuses: dict[str, str] = {}
    try:
        store = get_identity_store()
        record = IdentityBindingRecord(
            binding_id=f"sunset-{uuid.uuid4().hex[:16]}",
            identity_id=agent_id,
            identity_type=IdentityType.SERVICE,
            trust_level=TrustLevel.LOA_SUBSTANTIAL,
            verification_state=VerificationState.REVOKED,
            binding_type=BindingType.ACCESS_BINDING,
            action_or_decision={
                "action": "agent_decommission",
                "org_id": org_id,
                "ceremony_phase": "identity",
            },
            verified_at=datetime.now(timezone.utc).isoformat(),
            verified_by="sunset_ceremony",
            trace_id=f"sunset-{agent_id}",
        )
        store.append(record)
        store_statuses["identity_store"] = "revoked"
        return PhaseResult(
            phase=PhaseName.IDENTITY,
            success=True,
            details=f"identity bindings revoked for {agent_id}",
            store_statuses=store_statuses,
        )
    except Exception as exc:
        store_statuses["identity_store"] = f"failed: {exc}"
        return PhaseResult(
            phase=PhaseName.IDENTITY,
            success=False,
            details=f"identity decommission failed: {exc}",
            store_statuses=store_statuses,
        )
