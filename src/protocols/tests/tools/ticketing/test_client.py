from datetime import datetime, timezone

from tools.ticketing.client import Ticket, Note, Handoff, Link, TicketBundle


def test_dataclasses_are_frozen_and_typed():
    t = Ticket(
        wq_id="X-001",
        title="demo",
        description=None,
        priority=None,
        stage="engineering",
        status="open",
        current_owner=None,
        created_at=datetime(2026, 4, 17, tzinfo=timezone.utc),
        updated_at=datetime(2026, 4, 17, tzinfo=timezone.utc),
        closed_at=None,
        metadata={},
    )
    import dataclasses
    assert dataclasses.is_dataclass(t)
    import pytest
    with pytest.raises(dataclasses.FrozenInstanceError):
        t.title = "other"  # type: ignore[misc]

    b = TicketBundle(ticket=t, notes=[], handoffs=[], outbound_links=[], inbound_links=[])
    assert b.ticket is t


def test_exception_hierarchy():
    from tools.ticketing.client import (
        TicketingError,
        TicketNotFoundError,
        DuplicateTicketError,
        InvalidFieldError,
    )
    assert issubclass(TicketNotFoundError, TicketingError)
    assert issubclass(DuplicateTicketError, TicketingError)
    assert issubclass(InvalidFieldError, TicketingError)

    err = TicketingError("boom", status_code=500, body="x")
    assert err.status_code == 500
    assert err.body == "x"
    assert "boom" in str(err)


import pytest


def test_client_requires_url_and_key():
    from tools.ticketing.client import TicketingClient
    with pytest.raises(ValueError):
        TicketingClient("", "key")
    with pytest.raises(ValueError):
        TicketingClient("https://x", "")


def test_client_strips_trailing_slash():
    from tools.ticketing.client import TicketingClient
    c = TicketingClient("https://x.supabase.co/", "key")
    assert c._url == "https://x.supabase.co"


@pytest.fixture
def client(supabase_url, supabase_key):
    from tools.ticketing.client import TicketingClient
    return TicketingClient(supabase_url, supabase_key)


def test_client_can_ping_tickets_endpoint(client):
    rows = client._get("tickets", params={"limit": "1"})
    assert isinstance(rows, list)


def test_parse_ticket_row():
    from tools.ticketing.client import _parse_ticket
    row = {
        "wq_id": "X-1", "title": "t", "description": None, "priority": None,
        "stage": "engineering", "status": "open", "current_owner": None,
        "created_at": "2026-04-17T00:00:00+00:00",
        "updated_at": "2026-04-17T00:00:00+00:00",
        "closed_at": None, "metadata": {"k": "v"},
    }
    t = _parse_ticket(row)
    assert t.wq_id == "X-1"
    assert t.metadata == {"k": "v"}
    assert t.created_at.year == 2026


def test_parse_link_row():
    from tools.ticketing.client import _parse_link
    assert _parse_link({"from_id": "A", "to_id": "B", "kind": "depends_on"}).kind == "depends_on"


def test_create_ticket_happy(client, wq):
    wid = wq("create")
    t = client.create_ticket(wid, "hello", stage="engineering")
    assert t.wq_id == wid
    assert t.status == "open"
    assert t.metadata == {}


def test_create_ticket_duplicate(client, wq):
    from tools.ticketing.client import DuplicateTicketError
    wid = wq("dup")
    client.create_ticket(wid, "first", stage="engineering")
    with pytest.raises(DuplicateTicketError):
        client.create_ticket(wid, "second", stage="engineering")


def test_get_ticket_hit_and_miss(client, wq):
    wid = wq("get")
    client.create_ticket(wid, "x", stage="engineering")
    assert client.get_ticket(wid).wq_id == wid
    assert client.get_ticket(wq("missing")) is None


def test_query_tickets_filters(client, wq):
    a = wq("qa")
    b = wq("qb")
    client.create_ticket(a, "a", stage="engineering", status="open", priority="P1")
    client.create_ticket(b, "b", stage="architect", status="open", priority="P0")
    got = client.query_tickets(stage="architect", status="open")
    assert any(t.wq_id == b for t in got)
    assert not any(t.wq_id == a for t in got)


def test_query_tickets_limit(client, wq):
    for i in range(3):
        client.create_ticket(wq(f"lim{i}"), "x", stage="engineering")
    got = client.query_tickets(stage="engineering", limit=1)
    assert len(got) == 1


def test_update_ticket_happy(client, wq):
    wid = wq("upd")
    client.create_ticket(wid, "x", stage="engineering")
    t = client.update_ticket(wid, status="blocked", current_owner="architect")
    assert t.status == "blocked"
    assert t.current_owner == "architect"


def test_update_ticket_not_found(client, wq):
    from tools.ticketing.client import TicketNotFoundError
    with pytest.raises(TicketNotFoundError):
        client.update_ticket(wq("nope"), status="blocked")


def test_update_ticket_invalid_field(client, wq):
    from tools.ticketing.client import InvalidFieldError
    wid = wq("bad")
    client.create_ticket(wid, "x", stage="engineering")
    with pytest.raises(InvalidFieldError):
        client.update_ticket(wid, bogus="x")


def test_append_and_list_notes(client, wq):
    wid = wq("note")
    client.create_ticket(wid, "x", stage="engineering")
    n1 = client.append_note(wid, author="alice", body="one", kind="evidence")
    n2 = client.append_note(wid, author="bob", body="two")
    notes = client.list_notes(wid)
    assert [n.id for n in notes] == [n1.id, n2.id]
    assert notes[0].body == "one"
    assert notes[0].kind == "evidence"


def test_record_and_list_handoffs(client, wq):
    wid = wq("hand")
    client.create_ticket(wid, "x", stage="engineering")
    h = client.record_handoff(
        wid,
        from_stage="engineering",
        to_stage="qa",
        from_owner="engineering",
        to_owner="qa",
        packet={"summary": "ready"},
        created_by="test",
    )
    assert h.to_stage == "qa"
    assert h.packet == {"summary": "ready"}
    lst = client.list_handoffs(wid)
    assert any(x.id == h.id for x in lst)


def test_links_round_trip(client, wq):
    a = wq("la")
    b = wq("lb")
    client.create_ticket(a, "a", stage="engineering")
    client.create_ticket(b, "b", stage="engineering")
    client.add_link(a, b, "depends_on")
    out = client.list_links(a, direction="out")
    assert any(l.to_id == b for l in out)
    inb = client.list_links(b, direction="in")
    assert any(l.from_id == a for l in inb)
    # idempotent
    client.add_link(a, b, "depends_on")
    assert len(client.list_links(a, direction="out")) == 1
    client.delete_link(a, b, "depends_on")
    assert client.list_links(a, direction="out") == []


def test_get_ticket_full(client, wq):
    from tools.ticketing.client import TicketNotFoundError
    wid = wq("full")
    client.create_ticket(wid, "x", stage="engineering")
    client.append_note(wid, author="t", body="b")
    bundle = client.get_ticket_full(wid)
    assert bundle.ticket.wq_id == wid
    assert len(bundle.notes) == 1
    with pytest.raises(TicketNotFoundError):
        client.get_ticket_full(wq("nope"))


def test_default_client_returns_singleton():
    import tools.ticketing.client as mod
    c1 = mod.default_client()
    c2 = mod.default_client()
    assert c1 is c2


def test_package_reexports():
    import tools.ticketing as pkg
    for name in ("TicketingClient", "default_client", "Ticket", "Note",
                 "Handoff", "Link", "TicketBundle", "TicketingError",
                 "TicketNotFoundError", "DuplicateTicketError", "InvalidFieldError"):
        assert hasattr(pkg, name), f"missing re-export: {name}"
