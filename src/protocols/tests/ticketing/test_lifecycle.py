"""Tests for tools.ticketing.lifecycle — select_next_ticket, next_step, is_closeable."""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from tools.ticketing.client import Ticket
from tools.ticketing.lifecycle import (
    Verdict,
    is_closeable,
    next_step,
    select_next_ticket,
)


def _ticket(
    wq_id: str,
    priority: str | None = "P1",
    stage: str = "product_steward",
    status: str = "open",
) -> Ticket:
    return Ticket(
        wq_id=wq_id,
        title="Test ticket",
        description=None,
        priority=priority,
        stage=stage,
        status=status,
        current_owner="product_steward",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        closed_at=None,
        metadata={},
    )


# ---------------------------------------------------------------------------
# select_next_ticket
# ---------------------------------------------------------------------------


class TestSelectNextTicket:
    def test_returns_highest_priority(self):
        """Sorts by priority (P1 < P2) then wq_id."""
        client = MagicMock()
        client.query_tickets.return_value = [
            _ticket("T002", priority="P2"),
            _ticket("T001", priority="P1"),
        ]
        result = select_next_ticket(client)
        assert result is not None
        assert result.wq_id == "T001"

    def test_tie_breaks_by_wq_id(self):
        """Same priority sorted by wq_id ascending."""
        client = MagicMock()
        client.query_tickets.return_value = [
            _ticket("T002", priority="P1"),
            _ticket("T001", priority="P1"),
        ]
        result = select_next_ticket(client)
        assert result is not None
        assert result.wq_id == "T001"

    def test_returns_none_when_empty(self):
        client = MagicMock()
        client.query_tickets.return_value = []
        assert select_next_ticket(client) is None

    def test_filters_by_open_and_product_steward(self):
        """Must query with status='open' and current_owner='product_steward'."""
        client = MagicMock()
        client.query_tickets.return_value = []
        select_next_ticket(client)
        client.query_tickets.assert_called_once_with(
            status="open", current_owner="product_steward"
        )

    def test_default_priority_99_when_none(self):
        """Ticket with None priority sorts after explicit priorities."""
        client = MagicMock()
        client.query_tickets.return_value = [
            _ticket("T002", priority=None),
            _ticket("T001", priority="P1"),
        ]
        result = select_next_ticket(client)
        assert result is not None
        assert result.wq_id == "T001"  # P1 sorts before None→99


# ---------------------------------------------------------------------------
# next_step
# ---------------------------------------------------------------------------


class TestNextStep:
    # -- blocked always routes to product_steward --
    def test_blocked_always_product_steward(self):
        for stage in ("product_steward", "architect", "engineering", "qa_tester",
                      "runtime_truth_keeper", "distribution_packager"):
            result = next_step(stage, "blocked")
            assert result == "product_steward", f"{stage} blocked should route to product_steward"

    # -- product_steward --
    def test_ps_satisfied_returns_none(self):
        assert next_step("product_steward", "satisfied") is None

    def test_ps_success_structural_design_routes_to_architect(self):
        assert next_step("product_steward", "success", signal="structural_design") == "architect"

    def test_ps_success_implementation_routes_to_engineering(self):
        assert next_step("product_steward", "success", signal="implementation") == "engineering"

    def test_ps_success_validation_routes_to_qa_tester(self):
        assert next_step("product_steward", "success", signal="validation") == "qa_tester"

    def test_ps_success_default_signal_routes_to_engineering(self):
        assert next_step("product_steward", "success") == "engineering"

    def test_ps_success_unknown_signal_routes_to_engineering(self):
        assert next_step("product_steward", "success", signal="unknown_signal") == "engineering"

    def test_ps_fail_returns_product_steward(self):
        assert next_step("product_steward", "fail") == "product_steward"

    def test_ps_truth_cleared_routes_to_ps(self):
        """truth_cleared_final_report from product_steward is atypical;
        the code routes it back to product_steward as a safe default."""
        assert next_step("product_steward", "truth_cleared_final_report") == "product_steward"

    # -- architect --
    def test_architect_success_single_recommendation_returns_ps(self):
        assert next_step("architect", "success", packet_out={"single_recommendation": True}) == "product_steward"

    def test_architect_success_no_single_recommendation_returns_engineering(self):
        assert next_step("architect", "success") == "engineering"

    def test_architect_fail_returns_product_steward(self):
        assert next_step("architect", "fail") == "product_steward"

    # -- engineering --
    def test_engineering_success_returns_qa_tester(self):
        assert next_step("engineering", "success") == "qa_tester"

    def test_engineering_fail_returns_engineering(self):
        assert next_step("engineering", "fail") == "engineering"

    def test_engineering_truth_cleared_defaults(self):
        """truth_cleared_final_report from engineering is atypical;
        falls through to default product_steward."""
        assert next_step("engineering", "truth_cleared_final_report") == "product_steward"

    # -- qa_tester --
    def test_qa_success_returns_runtime_truth_keeper(self):
        assert next_step("qa_tester", "success") == "runtime_truth_keeper"

    def test_qa_fail_returns_engineering(self):
        assert next_step("qa_tester", "fail") == "engineering"

    # -- runtime_truth_keeper --
    def test_rtk_truth_cleared_returns_none_for_close(self):
        assert next_step("runtime_truth_keeper", "truth_cleared_final_report") is None

    def test_rtk_success_no_packaging_returns_product_steward(self):
        assert next_step("runtime_truth_keeper", "success") == "product_steward"

    def test_rtk_success_with_packaging_returns_distribution(self):
        assert next_step("runtime_truth_keeper", "success", packet_out={"packaging_required": True}) == "distribution_packager"

    def test_rtk_fail_with_owning_role(self):
        assert next_step("runtime_truth_keeper", "fail", packet_out={"owning_role": "engineering"}) == "engineering"

    def test_rtk_fail_default_owning_role(self):
        assert next_step("runtime_truth_keeper", "fail") == "product_steward"

    def test_rtk_satisfied_falls_through_to_ps(self):
        """satisfied verdict from RTK is atypical; falls to default PS."""
        assert next_step("runtime_truth_keeper", "satisfied") == "product_steward"

    # -- distribution_packager --
    def test_distribution_success_returns_rtk(self):
        assert next_step("distribution_packager", "success") == "runtime_truth_keeper"

    def test_distribution_fail_returns_rtk(self):
        assert next_step("distribution_packager", "fail") == "runtime_truth_keeper"

    # -- unknown stage --
    def test_unknown_stage_defaults_to_product_steward(self):
        assert next_step("unknown_role", "success") == "product_steward"

    def test_unknown_stage_with_blocked(self):
        assert next_step("unknown_role", "blocked") == "product_steward"

    # -- truth_cleared_final_report only closes from RTK --
    def test_truth_cleared_rtk_returns_none(self):
        """Only runtime_truth_keeper returning truth_cleared_final_report closes."""
        assert next_step("runtime_truth_keeper", "truth_cleared_final_report") is None

    def test_truth_cleared_other_stages_default_to_ps(self):
        """Other stages with truth_cleared fall through to safe default."""
        for stage in ("product_steward", "architect", "engineering", "qa_tester",
                      "distribution_packager"):
            result = next_step(stage, "truth_cleared_final_report")
            assert result is not None, f"{stage} truth_cleared should not close directly"


# ---------------------------------------------------------------------------
# is_closeable
# ---------------------------------------------------------------------------


class TestIsCloseable:
    def test_truth_cleared_is_closeable(self):
        assert is_closeable("truth_cleared_final_report") is True

    def test_satisfied_is_closeable(self):
        assert is_closeable("satisfied") is True

    def test_success_not_closeable(self):
        assert is_closeable("success") is False

    def test_fail_not_closeable(self):
        assert is_closeable("fail") is False

    def test_blocked_not_closeable(self):
        assert is_closeable("blocked") is False
