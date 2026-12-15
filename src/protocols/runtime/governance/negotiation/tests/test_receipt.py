"""Tests for negotiation receipt (WQ-UNI-3383).

Receipt invariants, tenant-scoped queries, and append-only semantics
per design section 5.
"""

import pytest
from uuid import UUID, uuid4
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.governance.negotiation.receipt import (
    NegotiationReceipt,
    query_negotiations,
    _record_receipt,
    _receipts,
)
from src.protocols.runtime.governance.negotiation.protocol import (
    Layer,
    NegotiationOutcome,
    ImpasseReason,
    NegotiationSession,
    SessionState,
    MessageKind,
    Proposal,
    initiate_negotiation,
    respond_to_proposal,
    _sessions,
)
from src.protocols.runtime.governance.negotiation.terms import (
    NegotiationTerms,
    RuleStrength,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TENANT_A = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
TENANT_B = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
EU = "EU"
US_CA = "US-CA"


def _clear():
    _sessions.clear()
    _receipts.clear()


def _make_receipt(**overrides) -> NegotiationReceipt:
    now = datetime.now(timezone.utc)
    defaults = dict(
        receipt_id=uuid4(),
        negotiation_id=uuid4(),
        tenant_id=TENANT_A,
        initiator_layer=Layer.LOCAL,
        initiator_jurisdiction=EU,
        responder_layer=Layer.LAN,
        responder_jurisdiction=EU,
        action_class="read",
        action_id="act-r-001",
        outcome=NegotiationOutcome.AGREED,
        impasse_reason=None,
        terms_proposed={"rule_strength": "warn"},
        terms_agreed={"rule_strength": "gate"},
        round_count=2,
        message_count=3,
        duration_ms=1500,
        escalation_session_id=None,
        created_at=now,
        recorded_at=now,
    )
    defaults.update(overrides)
    return NegotiationReceipt(**defaults)


# ---------------------------------------------------------------------------
# Receipt invariants (§5.2)
# ---------------------------------------------------------------------------

class TestReceiptInvariants:
    def test_agreed_requires_terms_agreed(self):
        with pytest.raises(ValueError):
            NegotiationReceipt(
                receipt_id=uuid4(),
                negotiation_id=uuid4(),
                tenant_id=TENANT_A,
                initiator_layer=Layer.LOCAL,
                initiator_jurisdiction=EU,
                responder_layer=Layer.LAN,
                responder_jurisdiction=EU,
                action_class="read",
                action_id="act-001",
                outcome=NegotiationOutcome.AGREED,
                terms_agreed=None,
            )

    def test_impasse_requires_impasse_reason(self):
        with pytest.raises(ValueError):
            NegotiationReceipt(
                receipt_id=uuid4(),
                negotiation_id=uuid4(),
                tenant_id=TENANT_A,
                initiator_layer=Layer.LOCAL,
                initiator_jurisdiction=EU,
                responder_layer=Layer.LAN,
                responder_jurisdiction=EU,
                action_class="read",
                action_id="act-001",
                outcome=NegotiationOutcome.IMPASSE,
                impasse_reason=None,
            )

    def test_non_agreed_must_not_have_terms_agreed(self):
        for outcome in (NegotiationOutcome.IMPASSE, NegotiationOutcome.TIMED_OUT,
                        NegotiationOutcome.ESCALATED, NegotiationOutcome.WITHDRAWN):
            with pytest.raises(ValueError):
                NegotiationReceipt(
                    receipt_id=uuid4(),
                    negotiation_id=uuid4(),
                    tenant_id=TENANT_A,
                    initiator_layer=Layer.LOCAL,
                    initiator_jurisdiction=EU,
                    responder_layer=Layer.LAN,
                    responder_jurisdiction=EU,
                    action_class="read",
                    action_id="act-001",
                    outcome=outcome,
                    impasse_reason=ImpasseReason.AUTHORITY_GAP if outcome == NegotiationOutcome.IMPASSE else None,
                    terms_agreed={"rule_strength": "gate"},
                )

    def test_non_impasse_must_not_have_impasse_reason(self):
        for outcome in (NegotiationOutcome.AGREED, NegotiationOutcome.TIMED_OUT,
                        NegotiationOutcome.ESCALATED, NegotiationOutcome.WITHDRAWN):
            with pytest.raises(ValueError):
                NegotiationReceipt(
                    receipt_id=uuid4(),
                    negotiation_id=uuid4(),
                    tenant_id=TENANT_A,
                    initiator_layer=Layer.LOCAL,
                    initiator_jurisdiction=EU,
                    responder_layer=Layer.LAN,
                    responder_jurisdiction=EU,
                    action_class="read",
                    action_id="act-001",
                    outcome=outcome,
                    impasse_reason=ImpasseReason.AUTHORITY_GAP,
                    terms_agreed={"rule_strength": "gate"} if outcome == NegotiationOutcome.AGREED else None,
                )


# ---------------------------------------------------------------------------
# Tenant-scoped queries (§5.3)
# ---------------------------------------------------------------------------

class TestTenantScoping:
    def test_only_matching_tenant_returned(self):
        _clear()
        r1 = _make_receipt(tenant_id=TENANT_A, negotiation_id=uuid4(), receipt_id=uuid4())
        r2 = _make_receipt(tenant_id=TENANT_B, negotiation_id=uuid4(), receipt_id=uuid4())

        _receipts[r1.receipt_id] = r1
        _receipts[r2.receipt_id] = r2

        results = query_negotiations(tenant_id=TENANT_A)
        assert len(results) == 1
        assert results[0].tenant_id == TENANT_A

    def test_cross_tenant_returns_empty(self):
        _clear()
        r1 = _make_receipt(tenant_id=TENANT_A, negotiation_id=uuid4(), receipt_id=uuid4())
        _receipts[r1.receipt_id] = r1

        results = query_negotiations(tenant_id=TENANT_B)
        assert results == []


# ---------------------------------------------------------------------------
# Filter combinations
# ---------------------------------------------------------------------------

class TestQueryFilters:
    def test_filter_by_initiator_layer(self):
        _clear()
        r1 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(),
                           initiator_layer=Layer.LOCAL)
        r2 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(),
                           initiator_layer=Layer.LAN)
        _receipts[r1.receipt_id] = r1
        _receipts[r2.receipt_id] = r2

        results = query_negotiations(tenant_id=TENANT_A, initiator_layer=Layer.LOCAL)
        assert len(results) == 1
        assert results[0].initiator_layer == Layer.LOCAL

    def test_filter_by_outcome(self):
        _clear()
        r1 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(),
                           outcome=NegotiationOutcome.AGREED, terms_agreed={"x": "y"})
        r2 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(),
                           outcome=NegotiationOutcome.IMPASSE,
                           impasse_reason=ImpasseReason.TIMEOUT,
                           terms_agreed=None)
        _receipts[r1.receipt_id] = r1
        _receipts[r2.receipt_id] = r2

        results = query_negotiations(tenant_id=TENANT_A, outcome=NegotiationOutcome.IMPASSE)
        assert len(results) == 1
        assert results[0].outcome == NegotiationOutcome.IMPASSE

    def test_filter_by_action_class(self):
        _clear()
        r1 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(), action_class="read")
        r2 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(), action_class="write")
        _receipts[r1.receipt_id] = r1
        _receipts[r2.receipt_id] = r2

        results = query_negotiations(tenant_id=TENANT_A, action_class="write")
        assert len(results) == 1
        assert results[0].action_class == "write"

    def test_filter_by_jurisdiction_pair(self):
        _clear()
        r1 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(),
                           initiator_jurisdiction=EU, responder_jurisdiction=EU)
        r2 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(),
                           initiator_jurisdiction=US_CA, responder_jurisdiction=EU)
        _receipts[r1.receipt_id] = r1
        _receipts[r2.receipt_id] = r2

        results = query_negotiations(tenant_id=TENANT_A, jurisdiction_pair=(US_CA, EU))
        assert len(results) == 1
        assert results[0].initiator_jurisdiction == US_CA

    def test_filter_by_time_range(self):
        _clear()
        now = datetime.now(timezone.utc)
        r1 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(),
                           created_at=now - timedelta(hours=1))
        r2 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(),
                           created_at=now + timedelta(hours=1))
        _receipts[r1.receipt_id] = r1
        _receipts[r2.receipt_id] = r2

        results = query_negotiations(tenant_id=TENANT_A, time_to=now)
        assert len(results) == 1
        assert results[0].created_at == r1.created_at

    def test_filter_by_has_escalation(self):
        _clear()
        r1 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(), escalation_session_id=None)
        r2 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(), escalation_session_id=uuid4())
        _receipts[r1.receipt_id] = r1
        _receipts[r2.receipt_id] = r2

        results = query_negotiations(tenant_id=TENANT_A, has_escalation=True)
        assert len(results) == 1
        assert results[0].escalation_session_id is not None


# ---------------------------------------------------------------------------
# _record_receipt integration
# ---------------------------------------------------------------------------

class TestRecordReceipt:
    def test_record_on_agreed(self):
        _clear()
        session = initiate_negotiation(
            tenant_id=TENANT_A,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-rec-agreed",
            action_class="read",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.ACCEPTANCE,
        )
        assert session.state == SessionState.AGREED

        receipt = _record_receipt(
            session,
            outcome=NegotiationOutcome.AGREED,
            terms_agreed={"rule_strength": "gate"},
        )
        assert receipt.outcome == NegotiationOutcome.AGREED
        assert receipt.terms_agreed == {"rule_strength": "gate"}
        assert receipt.impasse_reason is None

    def test_record_on_impasse(self):
        _clear()
        session = initiate_negotiation(
            tenant_id=TENANT_A,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-rec-impasse",
            action_class="write",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.REJECTION,
            reason_code=ImpasseReason.AUTHORITY_GAP,
        )
        assert session.state == SessionState.IMPASSE

        receipt = _record_receipt(
            session,
            outcome=NegotiationOutcome.IMPASSE,
            impasse_reason=ImpasseReason.AUTHORITY_GAP,
        )
        assert receipt.outcome == NegotiationOutcome.IMPASSE
        assert receipt.impasse_reason == ImpasseReason.AUTHORITY_GAP
        assert receipt.terms_agreed is None


# ---------------------------------------------------------------------------
# Append-only check
# ---------------------------------------------------------------------------

class TestAppendOnly:
    def test_receipt_is_frozen(self):
        """NegotiationReceipt is a frozen dataclass — mutation is rejected at
        the Python level."""
        receipt = _make_receipt()
        with pytest.raises(Exception):
            receipt.outcome = NegotiationOutcome.IMPASSE  # type: ignore[misc]

    def test_receipts_dict_can_only_grow(self):
        """The store supports insert but the frozen dataclass blocks in-place
        mutation."""
        _clear()
        receipt = _make_receipt()
        _receipts[receipt.receipt_id] = receipt
        assert len(_receipts) == 1

        # Add another
        r2 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4())
        _receipts[r2.receipt_id] = r2
        assert len(_receipts) == 2


class TestReceiptToDict:
    def test_agreed_receipt_to_dict(self):
        receipt = _make_receipt(outcome=NegotiationOutcome.AGREED, terms_agreed={"x": "y"})
        d = receipt.to_dict()
        assert d["outcome"] == "agreed"
        assert d["terms_agreed"] == {"x": "y"}
        assert d["impasse_reason"] is None

    def test_impasse_receipt_to_dict(self):
        receipt = _make_receipt(
            outcome=NegotiationOutcome.IMPASSE,
            impasse_reason=ImpasseReason.TIMEOUT,
            terms_agreed=None,
        )
        d = receipt.to_dict()
        assert d["outcome"] == "impasse"
        assert d["impasse_reason"] == "timeout"
        assert d["terms_agreed"] is None


class TestQueryResponderLayerMismatch:
    def test_responder_layer_filter_no_match(self):
        _clear()
        r1 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(),
                           responder_layer=Layer.LAN)
        _receipts[r1.receipt_id] = r1
        results = query_negotiations(tenant_id=TENANT_A, responder_layer=Layer.ENTERPRISE)
        assert results == []


class TestQueryTimeFromExcludes:
    def test_time_from_excludes_older(self):
        _clear()
        now = datetime.now(timezone.utc)
        r1 = _make_receipt(receipt_id=uuid4(), negotiation_id=uuid4(),
                           created_at=now - timedelta(hours=2))
        _receipts[r1.receipt_id] = r1
        results = query_negotiations(tenant_id=TENANT_A, time_from=now - timedelta(hours=1))
        assert results == []
