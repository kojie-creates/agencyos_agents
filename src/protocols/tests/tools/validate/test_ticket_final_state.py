from __future__ import annotations

from datetime import datetime, timezone

from tools.validate import ticket_final_state


class _Ticket:
    def __init__(
        self,
        *,
        status: str = "closed",
        stage: str = "closed",
        current_owner: str = "product_steward",
        closed_at: object | None = None,
    ):
        self.status = status
        self.stage = stage
        self.current_owner = current_owner
        self.closed_at = closed_at or datetime.now(timezone.utc)


class _Handoff:
    def __init__(self, from_stage: str, to_stage: str):
        self.from_stage = from_stage
        self.to_stage = to_stage


class _Client:
    def __init__(self, ticket: _Ticket | None):
        self.ticket = ticket

    def get_ticket(self, wq_id: str):
        return self.ticket

    def list_handoffs(self, wq_id: str):
        return [
            _Handoff("product_steward", "architect"),
            _Handoff("architect", "engineering"),
            _Handoff("engineering", "qa_tester"),
            _Handoff("qa_tester", "runtime_truth_keeper"),
            _Handoff("runtime_truth_keeper", "product_steward"),
            _Handoff("product_steward", "closed"),
        ]


def test_ticket_final_state_passes_exact_closed_tuple() -> None:
    result = ticket_final_state.check_ticket(
        "WQ-UNI-1",
        client_factory=lambda: _Client(_Ticket()),
    )

    assert result.ok is True
    assert "status=closed" in result.readback
    assert "stage=closed" in result.readback
    assert "current_owner=product_steward" in result.readback


def test_ticket_final_state_rejects_closed_status_with_product_steward_stage() -> None:
    result = ticket_final_state.check_ticket(
        "WQ-UNI-1",
        client_factory=lambda: _Client(_Ticket(stage="product_steward")),
    )

    assert result.ok is False
    assert "stage must be closed" in result.issues


def test_ticket_final_state_rejects_missing_product_steward_closed_edge() -> None:
    class _MissingClosureEdgeClient(_Client):
        def list_handoffs(self, wq_id: str):
            return [
                _Handoff("product_steward", "architect"),
                _Handoff("architect", "engineering"),
                _Handoff("engineering", "qa_tester"),
                _Handoff("qa_tester", "runtime_truth_keeper"),
                _Handoff("runtime_truth_keeper", "product_steward"),
            ]

    result = ticket_final_state.check_ticket(
        "WQ-UNI-1",
        client_factory=lambda: _MissingClosureEdgeClient(_Ticket()),
    )

    assert result.ok is False
    assert "missing Product Steward -> closed handoff" in result.issues
