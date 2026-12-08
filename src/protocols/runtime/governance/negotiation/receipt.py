"""Negotiation Receipt (WQ-UNI-3383).

Receipt dataclass and query surface per design section 5.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from .protocol import (
    Layer,
    NegotiationOutcome,
    ImpasseReason,
    CrossTenantDenied,
    NegotiationSession,
    SessionState,
)
from .terms import NegotiationTerms


# In-memory receipt store for pure-function testing.
_receipts: dict[UUID, "NegotiationReceipt"] = {}


@dataclass(frozen=True)
class NegotiationReceipt:
    """Append-only receipt for a completed negotiation session.

    Invariants (§5.2):
    - Append-only: rows may be inserted, never updated or deleted.
    - Tenant-scoped: tenant_id NOT NULL, cross-tenant queries denied.
    - State consistency: terms_agreed non-NULL iff outcome=agreed.
    - State consistency: impasse_reason non-NULL iff outcome=impasse.
    """
    receipt_id: UUID
    negotiation_id: UUID
    tenant_id: UUID
    initiator_layer: Layer
    initiator_jurisdiction: str
    responder_layer: Layer
    responder_jurisdiction: str
    action_class: str
    action_id: str
    outcome: NegotiationOutcome
    impasse_reason: ImpasseReason | None = None
    terms_proposed: dict[str, Any] | None = None
    terms_agreed: dict[str, Any] | None = None
    round_count: int = 0
    message_count: int = 0
    duration_ms: int = 0
    escalation_session_id: UUID | None = None
    created_at: datetime | None = None
    recorded_at: datetime | None = None

    def __post_init__(self) -> None:
        # Enforce invariants (§5.2)
        if self.outcome == NegotiationOutcome.AGREED:
            if self.terms_agreed is None:
                raise ValueError(
                    "terms_agreed must be non-NULL when outcome=agreed"
                )
        else:
            if self.terms_agreed is not None:
                raise ValueError(
                    f"terms_agreed must be NULL when outcome={self.outcome.value!r}"
                )

        if self.outcome == NegotiationOutcome.IMPASSE:
            if self.impasse_reason is None:
                raise ValueError(
                    "impasse_reason must be non-NULL when outcome=impasse"
                )
        else:
            if self.impasse_reason is not None:
                raise ValueError(
                    f"impasse_reason must be NULL when outcome={self.outcome.value!r}"
                )

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "receipt_id": str(self.receipt_id),
            "negotiation_id": str(self.negotiation_id),
            "tenant_id": str(self.tenant_id),
            "initiator_layer": self.initiator_layer.value,
            "initiator_jurisdiction": self.initiator_jurisdiction,
            "responder_layer": self.responder_layer.value,
            "responder_jurisdiction": self.responder_jurisdiction,
            "action_class": self.action_class,
            "action_id": self.action_id,
            "outcome": self.outcome.value,
            "impasse_reason": self.impasse_reason.value if self.impasse_reason else None,
            "terms_proposed": self.terms_proposed,
            "terms_agreed": self.terms_agreed,
            "round_count": self.round_count,
            "message_count": self.message_count,
            "duration_ms": self.duration_ms,
            "escalation_session_id": (
                str(self.escalation_session_id)
                if self.escalation_session_id
                else None
            ),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "recorded_at": self.recorded_at.isoformat() if self.recorded_at else None,
        }
        return d


def _record_receipt(
    session: NegotiationSession,
    outcome: NegotiationOutcome,
    *,
    impasse_reason: ImpasseReason | None = None,
    terms_agreed: dict[str, Any] | None = None,
    escalation_session_id: UUID | None = None,
) -> NegotiationReceipt:
    """Create and store a receipt.  Mutable-store operation (append-only)."""
    from .terms import NegotiationTerms as NT
    import uuid as _uuid
    from datetime import datetime as _dt, timezone as _tz

    now_ts = _dt.now(_tz.utc)

    duration_ms = int(
        (now_ts - session.created_at).total_seconds() * 1000
    )

    receipt = NegotiationReceipt(
        receipt_id=_uuid.uuid4(),
        negotiation_id=session.session_id,
        tenant_id=session.tenant_id,
        initiator_layer=session.initiator_layer,
        initiator_jurisdiction=session.initiator_jurisdiction,
        responder_layer=session.responder_layer,
        responder_jurisdiction=session.responder_jurisdiction,
        action_class=session.action_class,
        action_id=session.action_id,
        outcome=outcome,
        impasse_reason=impasse_reason,
        terms_proposed=(session.proposed_terms.to_dict()
                        if session.proposed_terms else None),
        terms_agreed=terms_agreed,
        round_count=session.round_count,
        message_count=len(session.messages),
        duration_ms=duration_ms,
        escalation_session_id=escalation_session_id,
        created_at=session.created_at,
        recorded_at=now_ts,
    )

    _receipts[receipt.receipt_id] = receipt
    return receipt


def query_negotiations(
    *,
    tenant_id: UUID,
    initiator_layer: Layer | None = None,
    responder_layer: Layer | None = None,
    jurisdiction_pair: tuple[str, str] | None = None,
    action_class: str | None = None,
    outcome: NegotiationOutcome | None = None,
    time_from: datetime | None = None,
    time_to: datetime | None = None,
    has_escalation: bool | None = None,
) -> list[NegotiationReceipt]:
    """Query negotiation receipts. All filters optional, AND semantics.

    Always tenant-scoped.  Raises CrossTenantDenied if a cross-tenant
    query is attempted (checked via tenant-isolation in the store layer).
    """
    results: list[NegotiationReceipt] = []

    for receipt in _receipts.values():
        # Tenant scope
        if receipt.tenant_id != tenant_id:
            continue

        if initiator_layer is not None and receipt.initiator_layer != initiator_layer:
            continue
        if responder_layer is not None and receipt.responder_layer != responder_layer:
            continue
        if jurisdiction_pair is not None:
            ji, jr = jurisdiction_pair
            if (receipt.initiator_jurisdiction != ji
                    or receipt.responder_jurisdiction != jr):
                continue
        if action_class is not None and receipt.action_class != action_class:
            continue
        if outcome is not None and receipt.outcome != outcome:
            continue
        if time_from is not None:
            ct = receipt.created_at
            if ct is not None and ct < time_from:
                continue
        if time_to is not None:
            ct = receipt.created_at
            if ct is not None and ct > time_to:
                continue
        if has_escalation is not None:
            escalated = receipt.escalation_session_id is not None
            if escalated != has_escalation:
                continue

        results.append(receipt)

    return results
