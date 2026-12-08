"""WQ-UNI-3444: coordinator-lock test plan (T1-T17).

Uses an in-memory stub backend that implements just enough of the Backend
protocol to exercise the conditional UPDATE filters used by
``begin_coordination`` / ``release_coordination`` / ``extend_coordination``.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from tools.ticketing.client import (
    CoordinatorLockHeld,
    TicketingClient,
    TicketingError,
)
from tools.ticketing.coordinator_lock import CoordinatorLock


# -----------------------------------------------------------------------------
# In-memory stub backend (only the surface coordinator_lock paths touch)
# -----------------------------------------------------------------------------

def _coerce_dt(val):
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    return val


class StubBackend:
    """Minimal Backend stub for tickets, ticket_notes, handoffs."""

    def __init__(self):
        self.tickets: dict[str, dict] = {}
        self.notes: list[dict] = []
        self.handoffs: list[dict] = []
        self._note_id = 0
        self._handoff_id = 0

    # -- helpers ---------------------------------------------------------------
    def _match(self, row: dict, filters) -> bool:
        for f in filters:
            col, op, val = f.column, f.op, f.value
            cell = row.get(col)
            if op == "eq":
                if cell != val:
                    return False
            elif op == "is":
                # is None / is null
                if val is None and cell is not None:
                    return False
                if val is not None and cell != val:
                    return False
            elif op == "lt":
                if cell is None:
                    return False
                a = _coerce_dt(cell)
                b = _coerce_dt(val)
                if not (a < b):
                    return False
            else:  # pragma: no cover - other ops unused in lock tests
                raise NotImplementedError(op)
        return True

    # -- Backend protocol surface ---------------------------------------------
    def select(self, table, *, filters=(), columns=None, order=(), limit=None):
        if table == "tickets":
            out = [r for r in self.tickets.values() if self._match(r, filters)]
        elif table == "ticket_notes":
            out = [r for r in self.notes if self._match(r, filters)]
        elif table == "handoffs":
            out = [r for r in self.handoffs if self._match(r, filters)]
        else:  # pragma: no cover
            raise NotImplementedError(table)
        if limit is not None:
            out = out[:limit]
        return [dict(r) for r in out]

    def insert(self, table, rows, *, returning=False):
        out = []
        for r in rows:
            r = dict(r)
            if table == "ticket_notes":
                self._note_id += 1
                r["id"] = self._note_id
                r.setdefault("created_at", datetime.now(timezone.utc).isoformat())
                self.notes.append(r)
            elif table == "handoffs":
                self._handoff_id += 1
                r["id"] = self._handoff_id
                r.setdefault("created_at", datetime.now(timezone.utc).isoformat())
                self.handoffs.append(r)
            elif table == "tickets":  # pragma: no cover
                self.tickets[r["wq_id"]] = r
            out.append(r)
        return out if returning else []

    def update(self, table, values, *, filters, returning=False):
        if table != "tickets":  # pragma: no cover
            raise NotImplementedError(table)
        updated = []
        for wq_id, row in self.tickets.items():
            if self._match(row, filters):
                row.update(values)
                updated.append(dict(row))
        return updated if returning else []


# -----------------------------------------------------------------------------
# Fixtures
# -----------------------------------------------------------------------------

def _make_client(*, with_ticket: bool = True) -> TicketingClient:
    client = TicketingClient("http://localhost", "fake-key")
    backend = StubBackend()
    client._backend = backend
    if with_ticket:
        backend.tickets["WQ-UNI-3444"] = {
            "wq_id": "WQ-UNI-3444",
            "title": "t",
            "description": None,
            "priority": None,
            "stage": "engineering",
            "status": "open",
            "current_owner": None,
            "created_at": "2026-05-19T00:00:00+00:00",
            "updated_at": "2026-05-19T00:00:00+00:00",
            "closed_at": None,
            "metadata": {},
            "active_coordinator": None,
            "coordinator_lock_expires_at": None,
        }
    return client


@pytest.fixture
def client():
    return _make_client()


@pytest.fixture(autouse=True)
def _clear_advisory_warning_cache():
    from tools.ticketing import client as cli_mod
    cli_mod._ADVISORY_SKIP_WARNED.clear()
    yield


@pytest.fixture(autouse=True)
def _disable_stage_gate():
    """Tests focus on coordinator-lock semantics; bypass the unrelated stage gate."""
    with patch.dict(os.environ, {"LIFECYCLE_EVIDENCE_GATE_ENFORCE": "0",
                                 "ORIN_HANDOFF_CLOSURE_ENFORCE": "0"}):
        yield


# -----------------------------------------------------------------------------
# T1-T7: lock-primitive cases
# -----------------------------------------------------------------------------

class TestLockPrimitives:
    def test_T1_acquire_on_empty_lock(self, client):
        lock = client.begin_coordination("WQ-UNI-3444", "agent_A")
        assert isinstance(lock, CoordinatorLock)
        assert lock.wq_id == "WQ-UNI-3444"
        assert lock.agent_id == "agent_A"
        row = client._backend.tickets["WQ-UNI-3444"]
        assert row["active_coordinator"] == "agent_A"
        assert row["coordinator_lock_expires_at"] is not None

    def test_T2_acquire_fails_when_held(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        with pytest.raises(CoordinatorLockHeld) as exc:
            client.begin_coordination("WQ-UNI-3444", "agent_B")
        assert exc.value.holder_agent_id == "agent_A"
        assert exc.value.requested_by == "agent_B"
        assert exc.value.wq_id == "WQ-UNI-3444"

    def test_T3_acquire_succeeds_when_expired(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        # Manually expire.
        row = client._backend.tickets["WQ-UNI-3444"]
        row["coordinator_lock_expires_at"] = (
            datetime.now(timezone.utc) - timedelta(minutes=5)
        ).isoformat()
        lock = client.begin_coordination("WQ-UNI-3444", "agent_B")
        assert lock.agent_id == "agent_B"
        assert client._backend.tickets["WQ-UNI-3444"]["active_coordinator"] == "agent_B"

    def test_T4_release_clears_lock(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        client.release_coordination("WQ-UNI-3444", "agent_A")
        row = client._backend.tickets["WQ-UNI-3444"]
        assert row["active_coordinator"] is None
        assert row["coordinator_lock_expires_at"] is None

    def test_T5_release_by_non_holder(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        before = dict(client._backend.tickets["WQ-UNI-3444"])
        with pytest.raises(CoordinatorLockHeld) as exc:
            client.release_coordination("WQ-UNI-3444", "agent_B")
        assert exc.value.holder_agent_id == "agent_A"
        assert client._backend.tickets["WQ-UNI-3444"] == before

    def test_T6_extend_refreshes_expiry(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A", ttl_minutes=1)
        t1 = _coerce_dt(
            client._backend.tickets["WQ-UNI-3444"]["coordinator_lock_expires_at"]
        )
        client.extend_coordination("WQ-UNI-3444", "agent_A", ttl_minutes=30)
        t2 = _coerce_dt(
            client._backend.tickets["WQ-UNI-3444"]["coordinator_lock_expires_at"]
        )
        assert t2 > t1

    def test_T7_extend_by_non_holder(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        with pytest.raises(CoordinatorLockHeld) as exc:
            client.extend_coordination("WQ-UNI-3444", "agent_B")
        assert exc.value.holder_agent_id == "agent_A"


# -----------------------------------------------------------------------------
# T8-T13: gated mutation paths
# -----------------------------------------------------------------------------

class TestGatedMutations:
    def test_T8_holder_update_ticket(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        # update_ticket calls get_ticket internally for closure gate; harmless.
        client.update_ticket("WQ-UNI-3444", agent_id="agent_A", priority="P1")
        assert client._backend.tickets["WQ-UNI-3444"]["priority"] == "P1"

    def test_T9_holder_append_note(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        note = client.append_note(
            "WQ-UNI-3444", author="engineering", body="hello",
            kind="status", agent_id="agent_A",
        )
        assert note.body == "hello"

    def test_T10_holder_record_handoff(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        h = client.record_handoff(
            "WQ-UNI-3444",
            from_stage="engineering",
            to_stage="qa_tester",
            packet={"evidence": {"any": 1}},
            agent_id="agent_A",
            verify=False,
        )
        assert h.to_stage == "qa_tester"

    def test_T11_non_holder_update_ticket(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        before = dict(client._backend.tickets["WQ-UNI-3444"])
        with pytest.raises(CoordinatorLockHeld):
            client.update_ticket("WQ-UNI-3444", agent_id="agent_B", priority="P1")
        # row unchanged (priority still None)
        assert client._backend.tickets["WQ-UNI-3444"]["priority"] == before["priority"]

    def test_T12_non_holder_append_note(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        with pytest.raises(CoordinatorLockHeld):
            client.append_note(
                "WQ-UNI-3444", author="x", body="y", agent_id="agent_B",
            )
        assert client._backend.notes == []

    def test_T13_non_holder_record_handoff(self, client):
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        with pytest.raises(CoordinatorLockHeld):
            client.record_handoff(
                "WQ-UNI-3444",
                from_stage="engineering",
                to_stage="qa_tester",
                packet={"evidence": {"any": 1}},
                agent_id="agent_B",
                verify=False,
            )
        assert client._backend.handoffs == []


# -----------------------------------------------------------------------------
# T14-T17: cross-cutting
# -----------------------------------------------------------------------------

class TestCrossCutting:
    def test_T14_cross_process_re_fetch_visibility(self):
        """Two clients sharing a backend see the same holder."""
        client_1 = _make_client()
        client_2 = TicketingClient("http://localhost", "fake-key")
        client_2._backend = client_1._backend  # shared backend == "cross-process"
        client_1.begin_coordination("WQ-UNI-3444", "agent_A")
        t = client_2.get_ticket("WQ-UNI-3444")
        assert t.active_coordinator == "agent_A"
        assert t.coordinator_lock_expires_at is not None

    def test_T15_advisory_skip_when_env_empty(self, client, caplog):
        """No agent_id + no env var = skip + warn-once."""
        # Make sure env var is absent.
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ORIN_AGENT_ID", None)
            # Even with a holder set, mutation proceeds.
            client.begin_coordination("WQ-UNI-3444", "agent_A")
            import logging as _logging
            with caplog.at_level(_logging.WARNING):
                client.append_note(
                    "WQ-UNI-3444", author="legacy", body="hi",
                )  # no agent_id
            assert any("advisory skip" in r.message for r in caplog.records)
            # Second call: no new warning record (warned-once).
            caplog.clear()
            with caplog.at_level(_logging.WARNING):
                client.append_note(
                    "WQ-UNI-3444", author="legacy", body="again",
                )
            assert not any("advisory skip" in r.message for r in caplog.records)

    def test_T16_env_var_used_for_agent_id(self, client):
        """ORIN_AGENT_ID is consulted when kwarg absent."""
        client.begin_coordination("WQ-UNI-3444", "agent_A")
        with patch.dict(os.environ, {"ORIN_AGENT_ID": "agent_A"}):
            # holder bypass via env var
            client.append_note("WQ-UNI-3444", author="x", body="y")
        with patch.dict(os.environ, {"ORIN_AGENT_ID": "agent_B"}):
            with pytest.raises(CoordinatorLockHeld):
                client.append_note("WQ-UNI-3444", author="x", body="z")

    def test_T17_concurrent_acquire_one_winner(self):
        """Two acquires against a shared backend: exactly one wins."""
        client_1 = _make_client()
        client_2 = TicketingClient("http://localhost", "fake-key")
        client_2._backend = client_1._backend
        client_1.begin_coordination("WQ-UNI-3444", "agent_A")
        with pytest.raises(CoordinatorLockHeld):
            client_2.begin_coordination("WQ-UNI-3444", "agent_B")
