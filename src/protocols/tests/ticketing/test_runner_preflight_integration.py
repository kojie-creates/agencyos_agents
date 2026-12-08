"""WQ-PIPE-02 — Runner × Preflight integration tests.

Verifies PIPE-02 verdict routes the iteration as designed:
- Continue → enters role chain
- Satisfied → routes straight to close
- Blocked → stops + writes blocked_reason

Uses real preflight.check with mocked packet_builder for isolation.
The runner module's preflight.check reference is patched at import time
so the real check() function runs against controlled preconditions.
"""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from tools.ticketing.client import Ticket, TicketingClient
from tools.ticketing.runner import run_once


def _ticket(
    wq_id: str = "WQ-PIPE-02-INT-001",
    status: str = "open",
    stage: str = "product_steward",
    metadata: dict | None = None,
) -> Ticket:
    return Ticket(
        wq_id=wq_id,
        title="Integration test ticket",
        description=None,
        priority="P2",
        stage=stage,
        status=status,
        current_owner="product_steward",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        closed_at=None,
        metadata=metadata or {},
    )


class TestPreflightRunnerIntegration:
    """Runner routes correctly based on real preflight.check verdict."""

    def test_continue_enters_role_chain(self):
        """Continue verdict → role_dispatch.invoke is called."""
        client = MagicMock(spec=TicketingClient)
        ticket = _ticket()
        client.get_ticket.return_value = ticket
        client.list_links.return_value = []
        client.list_handoffs.return_value = []

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            # Don't patch preflight.check — let real check() run
            # patch packet_builder to return a full packet (not missing fields)
            patch("tools.ticketing.packet_builder.build", return_value={
                "signal": "implementation",
                "task_goal": "do thing",
                "stop_condition": "tests pass",
                "constraints": ["one ticket"],
            }),
            patch("tools.ticketing.runner.role_dispatch.invoke", return_value=MagicMock(
                verdict="success",
                next_handoff_to=None,
                packet_out={"signal": "implementation"},
                asdict=lambda: {"verdict": "success"},
            )) as mock_invoke,
            patch("tools.ticketing.runner.lifecycle.is_closeable", return_value=True),
        ):
            result = run_once(client)

        assert result is True
        # Continue → role_dispatch must have been called
        mock_invoke.assert_called()

    def test_satisfied_closes_ticket(self):
        """Satisfied verdict → ticket closed without role chain."""
        client = MagicMock(spec=TicketingClient)
        ticket = _ticket(status="closed")  # already closed → Satisfied
        client.get_ticket.return_value = ticket

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            # preflight.check real — status=closed → Satisfied
            patch("tools.ticketing.runner.role_dispatch.invoke") as mock_invoke,
        ):
            result = run_once(client)

        assert result is True
        # Satisfied path closes via _close_ticket helper (stage=closed, status=closed)
        close_calls = [c for c in client.update_ticket.call_args_list
                       if c[0][0] == ticket.wq_id and c[1].get("stage") == "closed"]
        assert len(close_calls) >= 1
        # Role chain should NOT have been entered
        mock_invoke.assert_not_called()

    def test_blocked_stops_and_writes_reason(self):
        """Blocked verdict → ticket blocked with reason, no role chain."""
        client = MagicMock(spec=TicketingClient)
        ticket = _ticket(status="open", metadata={"existing_key": "val"})
        client.get_ticket.return_value = ticket
        client.list_links.return_value = []
        client.list_handoffs.return_value = []

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            # Make packet_builder return empty dict → missing fields → Blocked
            patch("tools.ticketing.packet_builder.build", return_value={}),
            patch("tools.ticketing.runner.role_dispatch.invoke") as mock_invoke,
        ):
            result = run_once(client)

        assert result is True
        # Must have set status=blocked
        blocked_calls = [c for c in client.update_ticket.call_args_list
                         if c[0][0] == ticket.wq_id and c[1].get("status") == "blocked"]
        assert len(blocked_calls) >= 1
        # Metadata must contain blocked_reason (last update_ticket wins)
        last_blocked_call = None
        for c in client.update_ticket.call_args_list:
            if c[0][0] == ticket.wq_id and c[1].get("status") == "blocked":
                last_blocked_call = c
        assert last_blocked_call is not None
        meta = last_blocked_call[1].get("metadata", {})
        assert meta.get("blocked_reason") == "preflight_check_failed"
        # Role chain should NOT have been entered
        mock_invoke.assert_not_called()
