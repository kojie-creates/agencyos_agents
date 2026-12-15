"""
WQ-325 — Governance input gate.

admit() validates a GovernanceInput envelope and returns a plain dict copy of
its payload for downstream writers. All rejections raise
GovernanceIsolationViolation with a reason tag and optional detail.
"""

from __future__ import annotations

from typing import Literal

from .envelope import GovernanceInput
from .integrity import verify_hash


_REASONS = ("origin_rejected", "hash_mismatch", "malformed_envelope", "missing_actor")


class GovernanceIsolationViolation(Exception):
    """Raised when a GovernanceInput envelope fails admission."""

    def __init__(
        self,
        reason: Literal[
            "origin_rejected",
            "hash_mismatch",
            "malformed_envelope",
            "missing_actor",
        ],
        detail: str = "",
    ) -> None:
        if reason not in _REASONS:
            raise ValueError(f"unknown reason: {reason}")
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def admit(envelope: GovernanceInput, *, sod_enforcer=None) -> dict:
    """
    Validate a governance-input envelope and return a plain dict copy of payload.

    Rejections:
        malformed_envelope — missing required envelope fields
        missing_actor      — actor_id is empty
        origin_rejected    — origin != "governance" or SoD denial
        hash_mismatch      — payload hash does not match canonical hash

    Args:
        envelope:     The frozen GovernanceInput to admit.
        sod_enforcer: Optional object exposing authorize(actor_id=...). If it
                      returns False or raises, admission is rejected with
                      reason="origin_rejected".

    Returns:
        A mutable dict copy of envelope.payload for downstream consumption.
    """
    # 1. Structural validation
    if not isinstance(envelope, GovernanceInput):
        raise GovernanceIsolationViolation(
            "malformed_envelope", "envelope is not a GovernanceInput"
        )
    for field_name in ("payload", "origin", "actor_id", "submitted_at", "payload_hash", "nonce"):
        value = getattr(envelope, field_name, None)
        if value is None:
            raise GovernanceIsolationViolation(
                "malformed_envelope", f"missing field: {field_name}"
            )
    if envelope.payload is None or envelope.origin == "" or envelope.submitted_at == "" \
            or envelope.payload_hash == "" or envelope.nonce == "":
        raise GovernanceIsolationViolation(
            "malformed_envelope", "empty envelope field"
        )

    # 2. Actor presence
    if not envelope.actor_id or not str(envelope.actor_id).strip():
        raise GovernanceIsolationViolation("missing_actor", "actor_id is empty")

    # 3. Origin
    if envelope.origin != "governance":
        raise GovernanceIsolationViolation(
            "origin_rejected", f"origin={envelope.origin!r}"
        )

    # 4. Hash integrity
    if not verify_hash(envelope.payload, envelope.payload_hash):
        raise GovernanceIsolationViolation(
            "hash_mismatch", "canonical payload hash does not match envelope"
        )

    # 5. SoD delegation (optional)
    if sod_enforcer is not None:
        try:
            result = sod_enforcer.authorize(actor_id=envelope.actor_id)
        except Exception as exc:  # noqa: BLE001 — re-wrap any SoD failure
            raise GovernanceIsolationViolation(
                "origin_rejected", f"sod_denied: {exc}"
            ) from exc
        if result is False:
            raise GovernanceIsolationViolation(
                "origin_rejected", "sod_denied: authorize returned False"
            )

    # 6. Return plain dict copy of payload for the writer
    return dict(envelope.payload)
