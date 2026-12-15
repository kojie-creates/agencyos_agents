"""Outcome-feedback channel — `verdict_followup` (WQ-LEARN-01).

Self-learning loop item 1/3. Records a human reviewer's hindsight judgment
("this decision was right / wrong / indeterminate") about one prior
*decision* trust receipt, bound by the EXACT decision ``receipt_id``.

Per the architect design (``team/handoffs/WQ-LEARN-01_architect_design.md``,
REQ-LEARN-01-001..011) this channel:

- writes the label as a NEW append-only row in the existing
  ``trust_receipts`` table via
  :meth:`LocalReceiptStore.write_receipt` — NO new table / store / column
  (REQ-001);
- binds via ``parent_receipt_id = <exact decision receipt_id>``; no fuzzy
  match (REQ-002);
- sets ``action_type = "verdict_followup"`` and an ``action_hash`` over the
  canonical verdict payload (§2), hashed with the same ``sort_keys`` /
  ``separators`` discipline as
  :func:`runtime.governance.resilience.learning_receipt.compute_payload_hash`;
  payload ``binds_receipt_id`` MUST equal ``parent_receipt_id`` (REQ-003);
- accepts ``followup_verdict in {right, wrong, indeterminate}`` and
  ``source = "human_review"`` for v1 (``incident_signal`` / ``time_decay``
  reserved, schema-valid, NOT implemented) (REQ-004, REQ-010);
- rejects self-grading: ``reviewer_id`` may not equal the parent decision's
  ``evaluator_id`` (mirrors ``approve_proposal``'s ``AuthorityConflictError``)
  (REQ-005);
- rejects a label bound to a non-existent parent receipt (REQ-006);
- NEVER invokes the reflection gate — a label is not a governed action
  (REQ-007);
- inherits append-only immutability (born ``local_provisional``); a
  correction is a NEW appended label (REQ-008);
- exposes a deterministic read API :func:`followups_for` ordered by
  ``sequence_number``, with no aggregation / scoring (REQ-009);
- participates in the same hash chain, so ``verify_chain()`` still passes
  (REQ-011).
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
)
from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore

# Re-use the decision loop's witness-invariant error type so author-separation
# violations surface identically across the learning surfaces (REQ-005).
from src.protocols.runtime.governance.resilience.learning_receipt import AuthorityConflictError

ACTION_TYPE = "verdict_followup"
SCHEMA_VERSION = "1"


class FollowupVerdict(str, Enum):
    """REQ-004 — the three allowed hindsight judgments."""

    right = "right"
    wrong = "wrong"
    indeterminate = "indeterminate"


class FollowupSource(str, Enum):
    """REQ-004 / REQ-010 — label provenance enum.

    ``human_review`` is the only value implemented in v1. ``incident_signal``
    (D1) and ``time_decay`` (D2) are reserved so a future ticket can append to
    the SAME channel without a new primitive — they are schema-valid but not
    produced by any code path here.
    """

    human_review = "human_review"
    incident_signal = "incident_signal"  # reserved (D1) — not implemented
    time_decay = "time_decay"  # reserved (D2) — not implemented


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_verdict_payload(
    *,
    binds_receipt_id: str,
    source: FollowupSource,
    followup_verdict: FollowupVerdict,
    reviewer_id: str,
    original_evaluator_id: str,
    rationale: str,
    labeled_at: str,
) -> dict:
    """Canonical §2 verdict payload (the object that gets hashed)."""
    return {
        "schema_version": SCHEMA_VERSION,
        "binds_receipt_id": binds_receipt_id,
        "source": source.value,
        "followup_verdict": followup_verdict.value,
        "reviewer_id": reviewer_id,
        "original_evaluator_id": original_evaluator_id,
        "rationale": rationale,
        "labeled_at": labeled_at,
    }


def compute_action_hash(payload: dict) -> str:
    """sha256 over canonical-JSON payload (REQ-003).

    Matches ``learning_receipt.compute_payload_hash`` canonicalization:
    ``json.dumps(..., sort_keys=True, separators=(",", ":"))``.
    """
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record_verdict_followup(
    store: LocalReceiptStore,
    *,
    decision_receipt_id: str,
    reviewer_id: str,
    followup_verdict: FollowupVerdict,
    rationale: str,
    layer_id: str,
    policy_version: str,
    policy_hash: str,
    device_site_id: str,
    source: FollowupSource = FollowupSource.human_review,
    receipt_id: Optional[str] = None,
    labeled_at: Optional[str] = None,
) -> tuple[LocalReceipt, int, str]:
    """Append a ``verdict_followup`` label row and return it.

    Returns ``(receipt, sequence_number, receipt_hash)``.

    Enforces (in order):

    - REQ-006: ``decision_receipt_id`` MUST already exist in ``store``.
    - REQ-005: ``reviewer_id`` MUST differ from the parent decision's
      ``evaluator_id`` — else :class:`AuthorityConflictError`.
    - REQ-002/003: ``parent_receipt_id`` is set to the exact
      ``decision_receipt_id`` and the payload ``binds_receipt_id`` equals it.

    The label is written through :meth:`LocalReceiptStore.write_receipt`
    (REQ-001) so it joins the same hash chain (REQ-011) and is born
    ``local_provisional`` → immediately append-only (REQ-008). The reflection
    gate is never invoked (REQ-007) — this function only constructs a row and
    calls ``write_receipt``.
    """
    if not rationale:
        raise ValueError("rationale must be non-empty")
    if not isinstance(followup_verdict, FollowupVerdict):
        raise TypeError("followup_verdict must be a FollowupVerdict")
    if not isinstance(source, FollowupSource):
        raise TypeError("source must be a FollowupSource")

    # REQ-006 — parent must exist; exact id only, no fuzzy match (REQ-002).
    parent = store.get_receipt(decision_receipt_id)
    if parent is None:
        raise ValueError(
            f"cannot bind verdict_followup: parent receipt "
            f"{decision_receipt_id!r} does not exist"
        )
    original_evaluator_id = parent["evaluator_id"]

    # REQ-005 — a decision-maker may not grade their own decision.
    if reviewer_id == original_evaluator_id:
        raise AuthorityConflictError(
            "reviewer_id must differ from the parent decision's evaluator_id "
            "(a decision-maker cannot grade their own decision)"
        )

    labeled_at = labeled_at or _utc_now_iso()
    payload = build_verdict_payload(
        binds_receipt_id=decision_receipt_id,
        source=source,
        followup_verdict=followup_verdict,
        reviewer_id=reviewer_id,
        original_evaluator_id=original_evaluator_id,
        rationale=rationale,
        labeled_at=labeled_at,
    )

    # REQ-003 — defensive: payload binding MUST equal the parent id.
    if payload["binds_receipt_id"] != decision_receipt_id:
        raise ValueError(
            "payload binds_receipt_id must equal parent_receipt_id"
        )

    action_hash = compute_action_hash(payload)

    receipt = LocalReceipt(
        receipt_id=receipt_id or str(uuid.uuid4()),
        layer_id=layer_id,
        action_hash=action_hash,
        action_type=ACTION_TYPE,
        decision=ReceiptDecision.unknown,  # §2 — label, not a boundary decision
        policy_version=policy_version,
        policy_hash=policy_hash,
        evaluator_id=reviewer_id,  # author of the label
        device_site_id=device_site_id,
        evidence_origin="human_attested",  # §2 — provenance = a human
        decision_reason=json.dumps(payload, sort_keys=True, separators=(",", ":")),
        parent_receipt_id=decision_receipt_id,  # REQ-002 — exact binding
    )

    sequence_number, receipt_hash = store.write_receipt(receipt)
    return receipt, sequence_number, receipt_hash


def followups_for(
    store: LocalReceiptStore, decision_receipt_id: str
) -> list[dict]:
    """REQ-009 — deterministic read of all labels bound to a decision.

    Returns every ``verdict_followup`` row whose ``parent_receipt_id`` equals
    ``decision_receipt_id`` exactly, ordered ascending by ``sequence_number``.
    No aggregation, no scoring, no latest-wins collapse — the caller decides
    (latest-by-sequence is authoritative per REQ-008, i.e. the last element).
    """
    cur = store._conn.execute(
        "SELECT * FROM trust_receipts "
        "WHERE parent_receipt_id = ? AND action_type = ? "
        "ORDER BY sequence_number",
        (decision_receipt_id, ACTION_TYPE),
    )
    return [dict(r) for r in cur.fetchall()]
