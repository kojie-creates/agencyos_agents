"""
WQ-325 — Governance input envelope.

GovernanceInput is a frozen dataclass carrying an immutable payload view plus
provenance fields required by the input gate (origin, actor_id, submitted_at,
payload_hash, nonce).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Literal, Mapping

from .integrity import compute_hash


Origin = Literal["governance", "governed_system"]


@dataclass(frozen=True)
class GovernanceInput:
    """Immutable governance-input envelope. Constructed via make_envelope()."""

    payload: Mapping[str, object]   # MappingProxyType (read-only view)
    origin: Origin
    actor_id: str
    submitted_at: str               # ISO8601 UTC
    payload_hash: str               # SHA-256 hex of canonical payload
    nonce: str                      # unique per submission


def make_envelope(
    payload: dict,
    origin: Origin,
    actor_id: str,
    nonce: str | None = None,
) -> GovernanceInput:
    """
    Build a frozen envelope.

    Copies payload into a read-only MappingProxyType view. Computes the
    canonical SHA-256 hash. Generates a UUID4 nonce if one is not supplied.
    submitted_at is the current UTC ISO8601 timestamp.
    """
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")

    payload_copy = dict(payload)
    frozen_payload = MappingProxyType(payload_copy)
    payload_hash = compute_hash(payload_copy)
    submitted_at = datetime.now(timezone.utc).isoformat()
    envelope_nonce = nonce if nonce is not None else str(uuid.uuid4())

    return GovernanceInput(
        payload=frozen_payload,
        origin=origin,
        actor_id=actor_id,
        submitted_at=submitted_at,
        payload_hash=payload_hash,
        nonce=envelope_nonce,
    )
