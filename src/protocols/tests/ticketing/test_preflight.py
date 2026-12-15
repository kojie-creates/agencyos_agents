"""WQ-PIPE-02 -- Pre-flight check seam tests.

Tests for tools.ticketing.preflight.check(): the three verdict branches
(Continue / Satisfied / Blocked) and metadata merge correctness.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from unittest.mock import Mock

import pytest

from tools.ticketing.client import Ticket, TicketingClient
from tools.ticketing.preflight import check


def _make_ticket(
    wq_id: str = "T-1",
    status: str = "open",
    stage: str = "product_steward",
    metadata: dict[str, Any] | None = None,
) -> Ticket:
    return Ticket(
        wq_id=wq_id,
        title="Test ticket",
        description=None,
        priority="P2",
        stage=stage,
        status=status,
        current_owner="product_steward",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
        closed_at=None,
        metadata=metadata or {},
    )


@pytest.fixture
def mock_client() -> Mock:
    """Return a Mock(spec=TicketingClient) for read/write isolation."""
    return Mock(spec=TicketingClient)


class TestSatisfiedBranch:
    """Pre-flight returns 'Satisfied' when ticket is already closed."""

    def test_status_closed_returns_satisfied(self, mock_client: Mock) -> None:
        ticket = _make_ticket(status="closed")
        assert check(ticket, mock_client) == "Satisfied"

    def test_stage_closed_returns_satisfied(self, mock_client: Mock) -> None:
        ticket = _make_ticket(stage="closed")
        assert check(ticket, mock_client) == "Satisfied"

    def test_open_ticket_does_not_return_satisfied(self, mock_client: Mock) -> None:
        """Open ticket with full packet returns Continue (not Satisfied)."""
        ticket = _make_ticket(status="open", stage="product_steward")
        import tools.ticketing.packet_builder as pb
        original_build = pb.build
        pb.build = lambda t, c: {
            "signal": "implementation",
            "task_goal": "do thing",
            "stop_condition": "tests pass",
            "constraints": ["one ticket"],
        }
        try:
            assert check(ticket, mock_client) == "Continue"
        finally:
            pb.build = original_build


class TestBlockedBranch:
    """Pre-flight returns 'Blocked' when packet lacks required fields."""

    PACKET_BUILDER = "tools.ticketing.packet_builder.build"

    def _run_blocked(self, mock_client: Mock, packet: dict[str, Any]) -> str:
        import tools.ticketing.packet_builder as pb
        original_build = pb.build
        pb.build = lambda t, c: packet
        ticket = _make_ticket(metadata={"existing_key": "existing_value"})
        try:
            return check(ticket, mock_client)
        finally:
            pb.build = original_build

    def test_empty_packet_returns_blocked(self, mock_client: Mock) -> None:
        verdict = self._run_blocked(mock_client, {})
        assert verdict == "Blocked"

    def test_missing_signal_returns_blocked(self, mock_client: Mock) -> None:
        verdict = self._run_blocked(mock_client, {
            "task_goal": "x",
            "stop_condition": "y",
            "constraints": ["z"],
        })
        assert verdict == "Blocked"

    def test_missing_task_goal_returns_blocked(self, mock_client: Mock) -> None:
        verdict = self._run_blocked(mock_client, {
            "signal": "implementation",
            "stop_condition": "y",
            "constraints": ["z"],
        })
        assert verdict == "Blocked"

    def test_missing_stop_condition_returns_blocked(self, mock_client: Mock) -> None:
        verdict = self._run_blocked(mock_client, {
            "signal": "implementation",
            "task_goal": "x",
            "constraints": ["z"],
        })
        assert verdict == "Blocked"

    def test_missing_constraints_returns_blocked(self, mock_client: Mock) -> None:
        verdict = self._run_blocked(mock_client, {
            "signal": "implementation",
            "task_goal": "x",
            "stop_condition": "y",
        })
        assert verdict == "Blocked"

    def test_does_not_clobber_existing_metadata(self, mock_client: Mock) -> None:
        """Blocked branch merges blocked_reason without overwriting other keys."""
        import tools.ticketing.packet_builder as pb
        original_build = pb.build
        pb.build = lambda t, c: {}
        ticket = _make_ticket(metadata={"existing_key": "existing_value"})
        try:
            check(ticket, mock_client)
        finally:
            pb.build = original_build

        call_kwargs = mock_client.update_ticket.call_args.kwargs
        assert "metadata" in call_kwargs
        meta = call_kwargs["metadata"]
        assert meta.get("blocked_reason") == "incomplete_brief"
        assert meta.get("existing_key") == "existing_value"


class TestContinueBranch:
    """Pre-flight returns 'Continue' when packet is complete."""

    def test_complete_packet_returns_continue(self, mock_client: Mock) -> None:
        ticket = _make_ticket()

        import tools.ticketing.packet_builder as pb
        original_build = pb.build
        pb.build = lambda t, c: {
            "signal": "implementation",
            "task_goal": "do thing",
            "stop_condition": "tests pass",
            "constraints": ["one ticket"],
        }
        try:
            assert check(ticket, mock_client) == "Continue"
        finally:
            pb.build = original_build

    def test_extra_fields_still_returns_continue(self, mock_client: Mock) -> None:
        """Packet with all required fields plus extras still returns Continue."""
        ticket = _make_ticket()

        import tools.ticketing.packet_builder as pb
        original_build = pb.build
        pb.build = lambda t, c: {
            "signal": "implementation",
            "primary_owner": "engineering",
            "supporting_roles": [],
            "task_goal": "do thing",
            "inputs": [],
            "constraints": ["one ticket"],
            "excluded_scope": [],
            "stop_condition": "tests pass",
            "handoff_to": "engineering",
        }
        try:
            assert check(ticket, mock_client) == "Continue"
        finally:
            pb.build = original_build
