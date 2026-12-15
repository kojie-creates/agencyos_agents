"""Decision-receipt -> PatternSignature derive-on-read link (WQ-LEARN-04).

Strategy (B) DERIVE-ON-READ: a pure, deterministic resolver that computes a
:class:`PatternSignature` from EXISTING ``LocalReceipt`` fields at read time.
It stores nothing, adds nothing to ``_CANONICAL_FIELDS``, and never touches the
hash chain — the signature is a deterministic projection of data the chain
already protects, so receipt hashes and ``verify_chain`` are unaffected.

LEARN-02 (generalization engine) groups decisions by
``resolve_signature(...).dimension_key``. This module only provides the
receipt -> signature resolver it calls. See
``team/handoffs/WQ-LEARN-04_architect_design.md`` (REQ-LEARN-04-001..011).
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional, Union

from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
    ReceiptStatus,
)
from src.protocols.runtime.governance.infrastructure.pattern_signature import (
    PatternKind,
    PatternSignature,
    compute_dimension_key,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore


def classify_kind(receipt: LocalReceipt) -> PatternKind:
    """Priority-ordered, total classifier (design §2.1, REQ-LEARN-04-002).

    First predicate that holds wins, in this fixed evaluation order:
    ``model_derived_only_evidence`` -> ``consent_gap`` -> ``override_frequency``
    -> ``stale_lan_receipt`` -> ``policy_pack_hold`` -> ``adapter_evidence_gap``
    (total fallthrough). Never raises, never returns None, never returns
    ``rule_drift`` (that stays with ``reflection_gate.observe_drift``).
    """
    if receipt.evidence_origin == "model_derived":
        return PatternKind.model_derived_only_evidence
    if receipt.consent_hash is None:
        return PatternKind.consent_gap
    if receipt.user_override is True:
        return PatternKind.override_frequency
    if receipt.status == ReceiptStatus.stale:
        return PatternKind.stale_lan_receipt
    if receipt.decision == ReceiptDecision.hold:
        return PatternKind.policy_pack_hold
    return PatternKind.adapter_evidence_gap


def _derive(receipt: LocalReceipt) -> PatternSignature:
    """Pure derivation from a typed ``LocalReceipt`` (no I/O)."""
    kind = classify_kind(receipt)

    # REQ-LEARN-04-003 — dimensions EXACTLY per design §2.2.
    dimensions = {
        "kind": kind.value,
        "action_type": receipt.action_type,
        "decision": receipt.decision.value,
        "evidence_origin": receipt.evidence_origin,
        "policy_version": receipt.policy_version,
    }
    dimension_key = compute_dimension_key(dimensions)

    # REQ-LEARN-04-004 — labels EXACTLY per design §2.3. PII-screened by
    # PatternSignature.__post_init__; never includes decision_reason/consent_hash.
    dimension_labels = (
        receipt.action_type,
        receipt.decision.value,
        receipt.evidence_origin,
    )

    return PatternSignature(
        kind=kind,
        dimension_key=dimension_key,
        dimension_labels=dimension_labels,
        # REQ-LEARN-04-005 — mirror reflection_gate precedent.
        source_ref=f"decision_receipt:{receipt.receipt_id}",
    )


def _receipt_from_row(row: dict) -> LocalReceipt:
    """Reconstruct the typed fields a LocalReceipt needs to be re-derived.

    ``store.get_receipt`` returns a raw row dict; rebuild the typed
    ``decision``/``status`` enums and coerce the integer ``user_override`` /
    ``provisional`` / ``offline`` flags back to bool. Only fields the
    derivation reads (plus required-non-empty constructor fields) matter.
    """
    return LocalReceipt(
        receipt_id=row["receipt_id"],
        layer_id=row["layer_id"],
        action_hash=row["action_hash"],
        action_type=row["action_type"],
        decision=ReceiptDecision(row["decision"]),
        policy_version=row["policy_version"],
        policy_hash=row["policy_hash"],
        evaluator_id=row["evaluator_id"],
        device_site_id=row["device_site_id"],
        evidence_origin=row["evidence_origin"],
        decision_reason=row.get("decision_reason"),
        consent_hash=row.get("consent_hash"),
        parent_receipt_id=row.get("parent_receipt_id"),
        status=ReceiptStatus(row["status"]),
        provisional=bool(row["provisional"]),
        offline=bool(row["offline"]),
        unsynced=bool(row["unsynced"]),
        sync_deadline=row.get("sync_deadline"),
        user_override=bool(row["user_override"]),
        timestamp=row["timestamp"],
    )


def resolve_signature(
    receipt_or_id: Union[LocalReceipt, str],
    *,
    store: Optional["LocalReceiptStore"] = None,
) -> Optional[PatternSignature]:
    """Derive the PatternSignature for a decision receipt (DERIVE-ON-READ).

    - If given a ``LocalReceipt``: derive directly (no I/O).
    - If given a ``receipt_id`` str: requires ``store``; loads via
      ``store.get_receipt(receipt_id)``, reconstructs the typed fields, derives.

    Returns ``None`` when:
      * ``receipt_or_id`` is a str but the receipt is not found in ``store``
        (``store.get_receipt`` returns None), OR
      * ``store`` is None while a str id was passed (cannot resolve).

    Always returns a PatternSignature for a present, well-formed receipt — the
    classifier has a total fallthrough (``adapter_evidence_gap``), so a valid
    receipt never yields None on classification grounds (REQ-LEARN-04-006/009).
    """
    if isinstance(receipt_or_id, LocalReceipt):
        return _derive(receipt_or_id)

    if store is None:
        return None
    row = store.get_receipt(receipt_or_id)
    if row is None:
        return None
    return _derive(_receipt_from_row(row))
