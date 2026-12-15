"""Tests for tools.ticketing.packet_builder — build()."""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from tools.ticketing.client import Handoff, Link, Ticket
from tools.ticketing.packet_builder import build


def _ticket(
    wq_id: str = "WQ-TEST-001",
    title: str = "Test ticket",
    priority: str = "P1",
    stage: str = "product_steward",
    metadata: dict | None = None,
) -> Ticket:
    return Ticket(
        wq_id=wq_id,
        title=title,
        description=None,
        priority=priority,
        stage=stage,
        status="open",
        current_owner="product_steward",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        closed_at=None,
        metadata=metadata or {},
    )


class TestBuild:
    def test_basic_packet_structure(self):
        """Packet includes signal, primary_owner, task_goal, inputs, handoff_to."""
        ticket = _ticket()
        client = MagicMock()
        client.list_links.return_value = []
        client.list_handoffs.return_value = []

        p = build(ticket, client)

        assert p["signal"] == "implementation"
        assert p["primary_owner"] == "product_steward"
        assert p["task_goal"] == "Test ticket"
        assert isinstance(p["inputs"], list)
        assert p["handoff_to"] == "product_steward"
        assert p["stop_condition"] == "truth_cleared_final_report"

    def test_signal_from_metadata(self):
        ticket = _ticket(metadata={"signal": "structural_design"})
        client = MagicMock()
        client.list_links.return_value = []
        client.list_handoffs.return_value = []

        p = build(ticket, client)
        assert p["signal"] == "structural_design"

    def test_inbound_links_become_inputs(self):
        ticket = _ticket()
        client = MagicMock()
        client.list_links.return_value = [
            Link(from_id="WQ-PREV-01", to_id=ticket.wq_id, kind="depends_on"),
            Link(from_id="WQ-PREV-02", to_id=ticket.wq_id, kind="depends_on"),
        ]
        client.list_handoffs.return_value = []

        p = build(ticket, client)
        dep_inputs = [i for i in p["inputs"] if i.startswith("depends_on:")]
        assert len(dep_inputs) == 2

    def test_packaging_required_carried_from_latest_handoff(self):
        ticket = _ticket()
        client = MagicMock()
        client.list_links.return_value = []

        class FakeHandoff:
            packet = {"packet_out": {"packaging_required": True}}
        client.list_handoffs.return_value = [FakeHandoff()]

        p = build(ticket, client)
        assert p.get("packaging_required") is True

    def test_constraints_included(self):
        ticket = _ticket()
        client = MagicMock()
        client.list_links.return_value = []
        client.list_handoffs.return_value = []

        p = build(ticket, client)
        assert len(p["constraints"]) >= 3

    def test_supporting_roles_from_metadata(self):
        ticket = _ticket(metadata={"supporting_roles": ["qa_tester", "runtime_truth_keeper"]})
        client = MagicMock()
        client.list_links.return_value = []
        client.list_handoffs.return_value = []

        p = build(ticket, client)
        assert "qa_tester" in p["supporting_roles"]

    def test_excluded_scope_from_metadata(self):
        ticket = _ticket(metadata={"excluded_scope": ["no dashboard", "no slack"]})
        client = MagicMock()
        client.list_links.return_value = []
        client.list_handoffs.return_value = []

        p = build(ticket, client)
        assert "no dashboard" in p["excluded_scope"]

    def test_list_links_exception_graceful(self):
        """If list_links raises, packet still builds with empty deps."""
        ticket = _ticket()
        client = MagicMock()
        client.list_links.side_effect = Exception("DB down")
        client.list_handoffs.return_value = []

        p = build(ticket, client)
        assert "ticket:WQ-TEST-001" in p["inputs"]
        dep_inputs = [i for i in p["inputs"] if i.startswith("depends_on:")]
        assert dep_inputs == []  # gracefully handled exception

    def test_list_handoffs_exception_graceful(self):
        ticket = _ticket()
        client = MagicMock()
        client.list_links.return_value = []
        client.list_handoffs.side_effect = Exception("DB down")

        p = build(ticket, client)
        assert p["signal"] == "implementation"  # still builds

    def test_stop_condition_from_metadata(self):
        ticket = _ticket(metadata={"closure_requires": "satisfied"})
        client = MagicMock()
        client.list_links.return_value = []
        client.list_handoffs.return_value = []

        p = build(ticket, client)
        assert p["stop_condition"] == "satisfied"
