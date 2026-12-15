"""TrustReceipt -> LocalReceipt adapter + local persistence hook (WQ-UNI-3406).

Wires the canonical action-pipeline TrustReceipt (constructed via
``build_tca_receipt``) into the local SQLite + JSONL substrate built by
WQ-UNI-3296. This module is the single integration point between the
canonical decision_artifact surface and the local persistence surface.

Design: WQ-UNI-3406 architect design (REQ-3406-001..015).

Boundaries (per ticket scope):
- TrustReceipt and LocalReceipt dataclasses are NOT modified here.
- receipt_archival is NOT modified or replaced.
- LocalReceiptStore status transition audit-journal (WQ-UNI-3404) is NOT
  implemented here.
"""
from __future__ import annotations

from typing import Optional

from src.protocols.runtime.decision_artifact.storage.jsonl_bridge import JsonlSyncBridge
from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
    ReceiptStatus,
)
from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore
from src.protocols.runtime.decision_artifact.trust_receipt import BoundaryState, TrustReceipt


__all__ = [
    "LocalPersistenceError",
    "boundary_state_to_decision",
    "trust_receipt_to_local",
    "persist_trust_receipt_local",
]


class LocalPersistenceError(RuntimeError):
    """Raised when local persistence (sqlite or jsonl) fails.

    Carries the ``(sequence_number, receipt_hash)`` from the sqlite write
    when the failure happened *after* sqlite succeeded but before/while the
    jsonl bridge ran, so callers can reconcile.
    """

    def __init__(
        self,
        message: str,
        *,
        sequence_number: Optional[int] = None,
        receipt_hash: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.sequence_number = sequence_number
        self.receipt_hash = receipt_hash


# REQ-3406-005: explicit total mapping. Raise on any unknown value.
_BOUNDARY_TO_DECISION: dict[BoundaryState, ReceiptDecision] = {
    BoundaryState.observe: ReceiptDecision.allow,
    BoundaryState.approve: ReceiptDecision.allow,
    BoundaryState.hold: ReceiptDecision.hold,
    BoundaryState.block: ReceiptDecision.deny,
    BoundaryState.deny: ReceiptDecision.deny,
    BoundaryState.escalate: ReceiptDecision.escalate,
    BoundaryState.override: ReceiptDecision.allow,
}


def boundary_state_to_decision(state: BoundaryState) -> ReceiptDecision:
    """Total mapping BoundaryState -> ReceiptDecision (REQ-3406-005)."""
    try:
        return _BOUNDARY_TO_DECISION[state]
    except KeyError as exc:
        raise ValueError(f"unmapped BoundaryState: {state!r}") from exc


def trust_receipt_to_local(
    receipt: TrustReceipt,
    *,
    layer_id: str,
    evaluator_id: str,
    device_site_id: str,
    policy_hash: Optional[str] = None,
) -> LocalReceipt:
    """Adapt a TrustReceipt into a LocalReceipt (REQ-3406-001..009)."""
    if not layer_id:
        raise ValueError("layer_id must be non-empty")
    if not evaluator_id:
        raise ValueError("evaluator_id must be non-empty")
    if not device_site_id:
        raise ValueError("device_site_id must be non-empty")

    decision = boundary_state_to_decision(receipt.boundary_state)
    policy_version = receipt.policy_pack_version or "unspecified"
    resolved_policy_hash = (
        policy_hash
        if policy_hash is not None
        else (receipt.policy_pack_id or "unspecified")
    )

    return LocalReceipt(
        receipt_id=receipt.receipt_id,
        layer_id=layer_id,
        action_hash=receipt.artifact_content_hash,
        action_type=receipt.action_type,
        decision=decision,
        policy_version=policy_version,
        policy_hash=resolved_policy_hash,
        evaluator_id=evaluator_id,
        device_site_id=device_site_id,
        evidence_origin="system_observed",
        decision_reason=receipt.reason_code,
        consent_hash=receipt.consent_record_hash,
        status=ReceiptStatus.local_provisional,
        provisional=True,
        offline=False,
        unsynced=True,
        timestamp=receipt.generated_at,
    )


def persist_trust_receipt_local(
    receipt: TrustReceipt,
    *,
    local_store: LocalReceiptStore,
    jsonl_bridge: Optional[JsonlSyncBridge] = None,
    layer_id: str,
    evaluator_id: str,
    device_site_id: str,
    policy_hash: Optional[str] = None,
) -> tuple[int, str]:
    """Persist ``receipt`` to local sqlite + (optional) jsonl bridge.

    Returns ``(sequence_number, receipt_hash)`` from the sqlite write.
    Failures raise :class:`LocalPersistenceError`; nothing is swallowed.

    REQ-3406-010..012.
    """
    local = trust_receipt_to_local(
        receipt,
        layer_id=layer_id,
        evaluator_id=evaluator_id,
        device_site_id=device_site_id,
        policy_hash=policy_hash,
    )

    try:
        sequence_number, receipt_hash = local_store.write_receipt(local)
    except Exception as exc:  # noqa: BLE001 — surfaced via LocalPersistenceError
        raise LocalPersistenceError(
            f"sqlite write_receipt failed for {receipt.receipt_id!r}: {exc}"
        ) from exc

    if jsonl_bridge is not None:
        try:
            jsonl_bridge.append_receipt(receipt.for_export())
        except Exception as exc:  # noqa: BLE001
            raise LocalPersistenceError(
                f"jsonl append_receipt failed for {receipt.receipt_id!r} "
                f"(sqlite already committed at sequence_number={sequence_number}, "
                f"receipt_hash={receipt_hash!r}): {exc}",
                sequence_number=sequence_number,
                receipt_hash=receipt_hash,
            ) from exc

    return sequence_number, receipt_hash
