from __future__ import annotations

from tools.validate import lifecycle_full


class _Ticket:
    def __init__(self, stage: str = "closed", status: str = "closed", metadata: dict | None = None):
        self.stage = stage
        self.status = status
        self.metadata = metadata or {}


class _Handoff:
    def __init__(self, from_stage=None, to_stage=None):
        self.from_stage = from_stage
        self.to_stage = to_stage


class _Client:
    def __init__(self, ticket, handoffs):
        self.ticket = ticket
        self.handoffs = handoffs

    def get_ticket(self, wq_id):
        return self.ticket

    def list_handoffs(self, wq_id):
        return self.handoffs


def _factory(client):
    return lambda: client


def test_lifecycle_full_passes_closed_ticket_with_all_stage_handoffs() -> None:
    client = _Client(
        _Ticket(),
        [
            _Handoff("product_steward", "architect"),
            _Handoff("architect", "engineering"),
            _Handoff("engineering", "qa_tester"),
            _Handoff("qa_tester", "runtime_truth_keeper"),
            _Handoff("runtime_truth_keeper", "product_steward"),
            _Handoff("product_steward", "closed"),
        ],
    )

    assert lifecycle_full.check_ticket("WQ-UNI-1", client_factory=_factory(client)) == 0


def test_lifecycle_full_rejects_direct_truth_keeper_to_closed_handoff() -> None:
    client = _Client(
        _Ticket(),
        [
            _Handoff("product_steward", "architect"),
            _Handoff("architect", "engineering"),
            _Handoff("engineering", "qa_tester"),
            _Handoff("qa_tester", "runtime_truth_keeper"),
            _Handoff("runtime_truth_keeper", "closed"),
        ],
    )

    assert lifecycle_full.check_ticket("WQ-UNI-1", client_factory=_factory(client)) == 16


def test_lifecycle_full_rejects_missing_truth_keeper_handoff() -> None:
    client = _Client(
        _Ticket(),
        [
            _Handoff("product_steward", "architect"),
            _Handoff("architect", "engineering"),
            _Handoff("engineering", "qa_tester"),
            _Handoff("runtime_truth_keeper", "product_steward"),
            _Handoff("product_steward", "closed"),
        ],
    )

    assert lifecycle_full.check_ticket("WQ-UNI-1", client_factory=_factory(client)) == 15


def test_lifecycle_full_rejects_split_allowed_without_approval() -> None:
    client = _Client(
        _Ticket(metadata={"split_allowed": True}),
        [
            _Handoff("product_steward", "architect"),
            _Handoff("architect", "engineering"),
            _Handoff("engineering", "qa_tester"),
            _Handoff("qa_tester", "runtime_truth_keeper"),
            _Handoff("runtime_truth_keeper", "product_steward"),
            _Handoff("product_steward", "closed"),
        ],
    )

    assert lifecycle_full.check_ticket("WQ-UNI-1", client_factory=_factory(client)) == 18


# ---------------------------------------------------------------------------
# WQ-UNI-3547: parent-track closure path
# ---------------------------------------------------------------------------


class _FinalStateClient:
    """Multi-ticket client for parent-track tests."""

    def __init__(self, tickets: dict, handoffs: dict):
        self._tickets = tickets
        self._handoffs = handoffs

    def get_ticket(self, wq_id):
        return self._tickets.get(wq_id)

    def list_handoffs(self, wq_id):
        return self._handoffs.get(wq_id, [])


class _ChildTicket:
    def __init__(
        self,
        *,
        status="closed",
        stage="closed",
        current_owner="product_steward",
        closed_at="2026-05-22T00:00:00+00:00",
    ):
        self.status = status
        self.stage = stage
        self.current_owner = current_owner
        self.closed_at = closed_at


def _parent_track_setup(
    *,
    children=("WQ-UNI-CHILD-1", "WQ-UNI-CHILD-2"),
    parent_metadata=None,
    parent_handoffs=None,
    child_factory=None,
    child_handoffs_factory=None,
):
    parent_metadata = parent_metadata if parent_metadata is not None else {
        "ticket_type": "parent_track",
        "parent_track_children": list(children),
    }
    parent_handoffs = parent_handoffs if parent_handoffs is not None else [
        _Handoff("product_steward", "closed"),
    ]
    tickets = {"WQ-UNI-PARENT": _Ticket(metadata=parent_metadata)}
    handoffs = {"WQ-UNI-PARENT": parent_handoffs}
    if child_factory is None:
        def child_factory(cid):
            return _ChildTicket()
    if child_handoffs_factory is None:
        def child_handoffs_factory(cid):
            return [_Handoff("product_steward", "closed")]
    for cid in children:
        tickets[cid] = child_factory(cid)
        handoffs[cid] = child_handoffs_factory(cid)
    return _FinalStateClient(tickets, handoffs)


def test_parent_track_passes_with_closed_children_and_ps_to_closed_edge() -> None:
    client = _parent_track_setup()
    assert lifecycle_full.check_ticket(
        "WQ-UNI-PARENT", client_factory=_factory(client)
    ) == 0


def test_normal_ticket_without_parent_track_metadata_still_requires_full_lifecycle() -> None:
    client = _Client(
        _Ticket(metadata={}),
        [_Handoff("product_steward", "closed")],
    )
    # Missing ps -> architect edge: existing behavior, code 12.
    assert lifecycle_full.check_ticket(
        "WQ-UNI-NORMAL", client_factory=_factory(client)
    ) == 12


def test_parent_track_without_children_returns_30() -> None:
    client = _parent_track_setup(
        children=(),
        parent_metadata={
            "ticket_type": "parent_track",
            "parent_track_children": [],
        },
    )
    assert lifecycle_full.check_ticket(
        "WQ-UNI-PARENT", client_factory=_factory(client)
    ) == 30


def test_parent_track_with_missing_children_key_returns_30() -> None:
    client = _parent_track_setup(
        children=(),
        parent_metadata={"ticket_type": "parent_track"},
    )
    assert lifecycle_full.check_ticket(
        "WQ-UNI-PARENT", client_factory=_factory(client)
    ) == 30


def test_parent_track_with_non_list_children_returns_30() -> None:
    client = _parent_track_setup(
        children=(),
        parent_metadata={
            "ticket_type": "parent_track",
            "parent_track_children": "WQ-UNI-CHILD-1",
        },
    )
    assert lifecycle_full.check_ticket(
        "WQ-UNI-PARENT", client_factory=_factory(client)
    ) == 30


def test_parent_track_with_duplicate_children_returns_30() -> None:
    client = _parent_track_setup(
        children=("WQ-UNI-CHILD-1", "WQ-UNI-CHILD-1"),
    )
    assert lifecycle_full.check_ticket(
        "WQ-UNI-PARENT", client_factory=_factory(client)
    ) == 30


def test_parent_track_with_non_string_child_returns_30() -> None:
    client = _parent_track_setup(
        children=(),
        parent_metadata={
            "ticket_type": "parent_track",
            "parent_track_children": ["WQ-UNI-CHILD-1", 1234],
        },
    )
    assert lifecycle_full.check_ticket(
        "WQ-UNI-PARENT", client_factory=_factory(client)
    ) == 30


def test_parent_track_with_blank_child_id_returns_30() -> None:
    client = _parent_track_setup(
        children=("WQ-UNI-CHILD-1", "   "),
    )
    assert lifecycle_full.check_ticket(
        "WQ-UNI-PARENT", client_factory=_factory(client)
    ) == 30


def test_parent_track_with_failing_child_final_state_returns_31() -> None:
    def child_factory(cid):
        if cid == "WQ-UNI-CHILD-2":
            return _ChildTicket(status="open", stage="product_steward")
        return _ChildTicket()
    client = _parent_track_setup(child_factory=child_factory)
    assert lifecycle_full.check_ticket(
        "WQ-UNI-PARENT", client_factory=_factory(client)
    ) == 31


def test_parent_track_with_missing_child_returns_31() -> None:
    def child_factory(cid):
        return None if cid == "WQ-UNI-CHILD-2" else _ChildTicket()
    client = _parent_track_setup(child_factory=child_factory)
    assert lifecycle_full.check_ticket(
        "WQ-UNI-PARENT", client_factory=_factory(client)
    ) == 31


def test_parent_track_with_child_missing_ps_to_closed_handoff_returns_31() -> None:
    def child_handoffs_factory(cid):
        if cid == "WQ-UNI-CHILD-2":
            return []
        return [_Handoff("product_steward", "closed")]
    client = _parent_track_setup(
        child_handoffs_factory=child_handoffs_factory,
    )
    assert lifecycle_full.check_ticket(
        "WQ-UNI-PARENT", client_factory=_factory(client)
    ) == 31


def test_parent_track_without_ps_to_closed_edge_on_parent_returns_32() -> None:
    client = _parent_track_setup(parent_handoffs=[])
    assert lifecycle_full.check_ticket(
        "WQ-UNI-PARENT", client_factory=_factory(client)
    ) == 32


def test_parent_track_explain_includes_new_codes() -> None:
    msg30 = lifecycle_full._explain(30, "WQ-UNI-PARENT")
    msg31 = lifecycle_full._explain(31, "WQ-UNI-PARENT")
    msg32 = lifecycle_full._explain(32, "WQ-UNI-PARENT")
    assert "parent_track_children" in msg30
    assert "parent_track child" in msg31
    assert "Product Steward -> closed" in msg32


def test_lifecycle_full_allows_split_with_approval() -> None:
    client = _Client(
        _Ticket(metadata={"split_allowed": True, "split_approved_by": "product-steward"}),
        [
            _Handoff("product_steward", "architect"),
            _Handoff("architect", "engineering"),
            _Handoff("engineering", "qa_tester"),
            _Handoff("qa_tester", "runtime_truth_keeper"),
            _Handoff("runtime_truth_keeper", "product_steward"),
            _Handoff("product_steward", "closed"),
        ],
    )

    assert lifecycle_full.check_ticket("WQ-UNI-1", client_factory=_factory(client)) == 0
