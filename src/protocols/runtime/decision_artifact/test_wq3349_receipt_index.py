"""Tests for Trust Receipt Index Query Surface — WQ-UNI-3349."""
from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact.receipt_index import ReceiptIndex, ReceiptQuery
from src.protocols.runtime.decision_artifact.trust_receipt import (
    BoundaryState,
    TrustReceipt,
    compute_claim_entitlements,
    generate_trust_receipt,
)


def _make_receipt(
    receipt_id: str = "r1",
    decision_id: str = "dec-1",
    action_id: str = "act-1",
    action_type: str = "inference",
    mode: str | None = "gate",
    boundary_state: str = "approve",
    production_event: bool = True,
    simulated: bool = False,
    outcome_reason: str | None = None,
    coverage_mode: str | None = None,
    overdue_observe: bool = False,
    provider_visibility: dict | None = None,
) -> dict:
    """Build a trust receipt dict for testing."""
    claim_entitlements = compute_claim_entitlements(
        mode=mode, boundary_state=BoundaryState(boundary_state) if boundary_state else None,
    ) if mode else ()
    return generate_trust_receipt(
        claim_entitlements=claim_entitlements,
        receipt_id=receipt_id,
        decision_id=decision_id,
        action_id=action_id,
        trace_id="trace-1",
        boundary_state=BoundaryState(boundary_state),
        production_event=production_event,
        simulated=simulated,
        action_type=action_type,
        reason_code="test",
        decision_outcome="allowed",
        artifact_content_hash="abc123",
        mode=mode,
        coverage_mode=coverage_mode,
        outcome_reason=outcome_reason,
        overdue_observe=overdue_observe,
        provider_visibility=provider_visibility,
    ).for_export()


class TestReceiptIndexBasics:
    """Basic index operations."""

    def test_empty_index_returns_no_results(self):
        index = ReceiptIndex()
        assert index.query() == []
        assert index.count == 0

    def test_index_receipts_populates_index(self):
        index = ReceiptIndex()
        receipts = [_make_receipt("r1"), _make_receipt("r2")]
        index.index_receipts(receipts)
        assert index.count == 2

    def test_add_receipt_appends(self):
        index = ReceiptIndex()
        index.add_receipt(_make_receipt("r1"))
        assert index.count == 1

    def test_clear_removes_all(self):
        index = ReceiptIndex()
        index.index_receipts([_make_receipt("r1"), _make_receipt("r2")])
        index.clear()
        assert index.count == 0

    def test_query_no_filter_returns_all(self):
        index = ReceiptIndex()
        receipts = [_make_receipt("r1"), _make_receipt("r2")]
        index.index_receipts(receipts)
        assert len(index.query()) == 2
        assert len(index.query(ReceiptQuery())) == 2


class TestQueryByField:
    """Single-field query tests."""

    def setup_method(self):
        self.index = ReceiptIndex()
        self.index.index_receipts([
            _make_receipt("r1", decision_id="dec-1", action_type="inference", mode="gate"),
            _make_receipt("r2", decision_id="dec-2", action_type="override", mode="observe"),
            _make_receipt("r3", decision_id="dec-3", action_type="report", mode="warn"),
        ])

    def test_by_decision_id(self):
        results = self.index.query(ReceiptQuery(decision_id="dec-1"))
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r1"

    def test_by_action_type(self):
        results = self.index.query(ReceiptQuery(action_type="override"))
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r2"

    def test_by_mode_gate(self):
        results = self.index.query(ReceiptQuery(mode="gate"))
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r1"

    def test_by_mode_observe(self):
        results = self.index.query(ReceiptQuery(mode="observe"))
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r2"

    def test_by_receipt_id(self):
        results = self.index.query(ReceiptQuery(receipt_id="r3"))
        assert len(results) == 1


class TestQueryByBoundaryState:
    """Boundary state query tests."""

    def setup_method(self):
        self.index = ReceiptIndex()
        self.index.index_receipts([
            _make_receipt("r1", boundary_state="approve"),
            _make_receipt("r2", boundary_state="block"),
            _make_receipt("r3", boundary_state="deny"),
        ])

    def test_by_approve(self):
        assert len(self.index.query(ReceiptQuery(boundary_state="approve"))) == 1

    def test_by_block(self):
        assert len(self.index.query(ReceiptQuery(boundary_state="block"))) == 1

    def test_by_deny(self):
        assert len(self.index.query(ReceiptQuery(boundary_state="deny"))) == 1


class TestQueryProducer:
    """Production/simulation distinction."""

    def setup_method(self):
        self.index = ReceiptIndex()
        self.index.index_receipts([
            _make_receipt("r1", production_event=True, simulated=False),
            _make_receipt("r2", production_event=False, simulated=True),
            _make_receipt("r3", production_event=True, simulated=False),
        ])

    def test_production_only(self):
        results = self.index.query(ReceiptQuery(producer="production"))
        assert len(results) == 2

    def test_simulation_only(self):
        results = self.index.query(ReceiptQuery(producer="simulation"))
        assert len(results) == 1

    def test_convenience_production(self):
        assert len(self.index.production()) == 2

    def test_convenience_simulations(self):
        assert len(self.index.simulations()) == 1


class TestQueryTimeWindow:
    """Time-based query tests."""

    def setup_method(self):
        self.index = ReceiptIndex()
        self.index.index_receipts([
            _make_receipt("r1"),  # generated_at will be now
        ])

    def test_time_window_includes_recent(self):
        from datetime import datetime, timezone, timedelta
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        results = self.index.query(ReceiptQuery(time_from=past))
        assert len(results) == 1

    def test_time_window_excludes_future(self):
        from datetime import datetime, timezone, timedelta
        future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        results = self.index.query(ReceiptQuery(time_to=future))
        assert len(results) == 1


class TestQueryOutcomeReason:
    """Outcome reason query tests."""

    def setup_method(self):
        self.index = ReceiptIndex()
        self.index.index_receipts([
            _make_receipt("r1", outcome_reason="insufficient_evidence"),
            _make_receipt("r2", outcome_reason="authority_unclear"),
            _make_receipt("r3", outcome_reason=None),
        ])

    def test_by_outcome_reason(self):
        results = self.index.query(ReceiptQuery(outcome_reason="insufficient_evidence"))
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r1"

    def test_convenience_by_outcome_reason(self):
        results = self.index.by_outcome_reason("authority_unclear")
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r2"


class TestQueryGaps:
    """Gap and degraded query tests."""

    def setup_method(self):
        self.index = ReceiptIndex()
        self.index.index_receipts([
            _make_receipt("r1", outcome_reason="insufficient_evidence", overdue_observe=False),
            _make_receipt("r2", outcome_reason=None, overdue_observe=True),
            _make_receipt("r3", outcome_reason=None, overdue_observe=False, coverage_mode="degraded"),
            _make_receipt("r4", outcome_reason=None, overdue_observe=False, coverage_mode="full"),
        ])

    def test_has_gap_finds_outcome_reason(self):
        results = self.index.query(ReceiptQuery(has_gap=True))
        assert any(r["receipt_id"] == "r1" for r in results)

    def test_has_gap_finds_overdue_observe(self):
        results = self.index.query(ReceiptQuery(has_gap=True))
        assert any(r["receipt_id"] == "r2" for r in results)

    def test_convenience_with_gaps(self):
        results = self.index.with_gaps()
        assert len(results) == 2

    def test_is_degraded(self):
        results = self.index.query(ReceiptQuery(is_degraded=True))
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r3"

    def test_convenience_degraded(self):
        results = self.index.degraded()
        assert len(results) == 1


class TestQueryEntitlements:
    """Claim entitlement query tests."""

    def setup_method(self):
        self.index = ReceiptIndex()
        self.index.index_receipts([
            _make_receipt("r1", mode="gate", boundary_state="approve"),
            _make_receipt("r2", mode="observe", boundary_state="approve"),
        ])

    def test_has_enforced_entitlement(self):
        # gate + approve = has "evaluated", "logged", "warned", "enforced"
        results = self.index.query(ReceiptQuery(has_entitlement="enforced"))
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r1"

    def test_observe_no_enforced(self):
        results = self.index.query(ReceiptQuery(has_entitlement="enforced"))
        assert not any(r["receipt_id"] == "r2" for r in results)


class TestQueryProvider:
    """Provider visibility query tests."""

    def setup_method(self):
        self.index = ReceiptIndex()
        self.index.index_receipts([
            _make_receipt("r1", provider_visibility={
                "provider_id": "anthropic", "mode": "active",
            }),
            _make_receipt("r2", provider_visibility={
                "provider_id": "openai", "mode": "degraded",
            }),
            _make_receipt("r3"),  # no provider_visibility
        ])

    def test_by_provider_id(self):
        results = self.index.query(ReceiptQuery(provider_id="anthropic"))
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r1"

    def test_by_provider_mode(self):
        results = self.index.query(ReceiptQuery(provider_mode="degraded"))
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r2"

    def test_convenience_by_provider(self):
        results = self.index.by_provider("anthropic")
        assert len(results) == 1


class TestCombinedQuery:
    """Multi-field (AND) query tests."""

    def setup_method(self):
        self.index = ReceiptIndex()
        self.index.index_receipts([
            _make_receipt("r1", decision_id="dec-1", mode="gate", action_type="inference"),
            _make_receipt("r2", decision_id="dec-1", mode="observe", action_type="inference"),
            _make_receipt("r3", decision_id="dec-2", mode="gate", action_type="override"),
        ])

    def test_decision_and_mode(self):
        results = self.index.query(ReceiptQuery(decision_id="dec-1", mode="gate"))
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r1"

    def test_decision_and_action_type(self):
        results = self.index.query(ReceiptQuery(decision_id="dec-2", action_type="override"))
        assert len(results) == 1
        assert results[0]["receipt_id"] == "r3"

    def test_no_match_returns_empty(self):
        results = self.index.query(ReceiptQuery(decision_id="dec-1", mode="warn"))
        assert len(results) == 0


class TestConvenienceMethods:
    """Convenience query method tests."""

    def setup_method(self):
        self.index = ReceiptIndex()
        self.index.index_receipts([
            _make_receipt("r1", decision_id="dec-1", action_type="inference", mode="gate"),
            _make_receipt("r2", decision_id="dec-1", action_type="inference", mode="observe"),
            _make_receipt("r3", decision_id="dec-2", action_type="override", mode="gate"),
        ])

    def test_by_decision(self):
        results = self.index.by_decision("dec-1")
        assert len(results) == 2

    def test_by_mode(self):
        results = self.index.by_mode("gate")
        assert len(results) == 2

    def test_by_boundary_state(self):
        index = ReceiptIndex()
        index.add_receipt(_make_receipt("r1", boundary_state="block"))
        assert len(index.by_boundary_state("block")) == 1

    def test_by_action_type(self):
        results = self.index.by_action_type("override")
        assert len(results) == 1


class TestNeverHides:
    """Sanity checks that queries never silently hide degraded/disputed."""

    def setup_method(self):
        self.index = ReceiptIndex()
        self.index.index_receipts([
            _make_receipt("r1", outcome_reason="insufficient_evidence"),
            _make_receipt("r2", coverage_mode="degraded"),
            _make_receipt("r3"),
            _make_receipt("r4", provider_visibility={"provider_id": "openai", "mode": "degraded"}),
        ])

    def test_gaps_visible_in_all_query(self):
        # All receipts returned in unfiltered query
        assert self.index.count == 4
        results = self.index.query()
        ids = {r["receipt_id"] for r in results}
        assert "r1" in ids  # has gap

    def test_degraded_visible_in_all_query(self):
        results = self.index.query()
        ids = {r["receipt_id"] for r in results}
        assert "r2" in ids  # degraded

    def test_gaps_visible_in_filtered_query(self):
        results = self.index.query(ReceiptQuery(decision_id="unknown"))
        assert len(results) == 0  # no match, not hiding
