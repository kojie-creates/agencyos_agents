"""LocalReceipt dataclass — minimal in-flight row shape.

WQ-UNI-3296. Mirrors a subset of the schema fields needed to write a row
into ``trust_receipts``. Distinct from
:class:`runtime.decision_artifact.trust_receipt.TrustReceipt` which models
the canonical action-level receipt; this dataclass models the persistent
local row that includes sequence + chain hash + status lifecycle fields.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class ReceiptDecision(str, Enum):
    """Six-state boundary contract decision."""

    allow = "allow"
    hold = "hold"
    deny = "deny"
    escalate = "escalate"
    cache_offline = "cache_offline"
    unknown = "unknown"


class ReceiptStatus(str, Enum):
    """Seven-state local receipt lifecycle (3272 §2)."""

    draft = "draft"
    local_provisional = "local_provisional"
    stale = "stale"
    voided = "voided"
    synced = "synced"
    rejected = "rejected"
    conflicted = "conflicted"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class LocalReceipt:
    """Minimal local receipt row.

    Sequence number, previous_receipt_hash, and receipt_hash are assigned
    by :class:`LocalReceiptStore` at insert time — callers leave them as
    defaults (``None``/``0``).
    """

    receipt_id: str
    layer_id: str
    action_hash: str
    action_type: str
    decision: ReceiptDecision
    policy_version: str
    policy_hash: str
    evaluator_id: str
    device_site_id: str
    evidence_origin: str = "system_observed"
    decision_reason: Optional[str] = None
    consent_hash: Optional[str] = None
    parent_receipt_id: Optional[str] = None
    status: ReceiptStatus = ReceiptStatus.local_provisional
    provisional: bool = True
    offline: bool = False
    unsynced: bool = True
    sync_deadline: Optional[str] = None
    user_override: bool = False
    timestamp: str = field(default_factory=_now_iso)

    def __post_init__(self) -> None:
        if not self.receipt_id:
            raise ValueError("receipt_id must be non-empty")
        if not self.layer_id:
            raise ValueError("layer_id must be non-empty")
        if not self.action_hash:
            raise ValueError("action_hash must be non-empty")
