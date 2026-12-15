"""Tests for WQ-UNI-3382: handoff persistence verify wrapper + count gate.

Memory anchor: project_handoff_persistence_drift.md.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest

from tools.ticketing.client import (
    Filter,
    HandoffPersistenceError,
    TicketingClient,
    TicketingError,
)


# ---------------------------------------------------------------------------
# Fake backend
# ---------------------------------------------------------------------------


class FakeBackend:
    """Minimal Backend stub. Tracks inserts + selects on `handoffs` table."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self._next_id = 1
        # Test-controlled behavior toggles
        self.swallow_insert: bool = False  # insert returns row but row not persisted
        self.return_empty_insert: bool = False
        self.corrupt_refetch: bool = False  # re-fetch returns wrong wq_id

    def insert(self, table, rows, *, returning=False):
        assert table == "handoffs"
        if self.return_empty_insert:
            return []
        out: list[dict[str, Any]] = []
        for r in rows:
            row = dict(r)
            row["id"] = self._next_id
            row["created_at"] = datetime.now(timezone.utc).isoformat()
            self._next_id += 1
            if not self.swallow_insert:
                self.rows.append(row)
            out.append(row)
        return out

    def select(self, table, *, filters=(), columns=None, order=(), limit=None):
        if table == "tickets":
            # WQ-TOOL-003: record_handoff/update_ticket now run the WQ-UNI-3444
            # coordinator-lock pre-check, which does get_ticket() -> select("tickets").
            # Return a minimal no-lock ticket so the lock check returns early and the
            # handoff-persistence path under test runs regardless of whether
            # ORIN_AGENT_ID is set in the environment (the source of the test rot).
            wq = next((f.value for f in filters if f.column == "wq_id"), "WQ-TEST")
            return [{"wq_id": wq, "title": "fake", "stage": "x",
                     "status": "open", "active_coordinator": None}]
        assert table == "handoffs"
        results = list(self.rows)
        for f in filters:
            results = [r for r in results if _apply_filter(r, f)]
        if self.corrupt_refetch and results:
            results = [dict(results[0], wq_id="WRONG-WQ-ID")]
        if limit is not None:
            results = results[:limit]
        return results

    # Unused protocol surface — left as stubs.
    def upsert(self, *a, **kw): raise NotImplementedError
    def update(self, *a, **kw): raise NotImplementedError
    def delete(self, *a, **kw): raise NotImplementedError
    def rpc(self, *a, **kw): raise NotImplementedError
    def execute_raw(self, *a, **kw): raise NotImplementedError
    def transaction(self): raise NotImplementedError


def _apply_filter(row: dict, f: Filter) -> bool:
    if f.op == "eq":
        return row.get(f.column) == f.value
    raise NotImplementedError(f"FakeBackend filter op {f.op}")


def _make_client(backend: FakeBackend) -> TicketingClient:
    c = TicketingClient.__new__(TicketingClient)
    c._backend = backend
    return c


@pytest.fixture(autouse=True)
def _neutralize_accreted_gates(monkeypatch):
    """WQ-TOOL-003: since these persistence tests were written, record_handoff
    accreted two env-gated validations unrelated to what they test:
      * WQ-UNI-3444 coordinator-lock -> get_ticket() when ORIN_AGENT_ID is set
      * WQ-UNI-3443 evidence-schema -> rejects trivial packets under
        LIFECYCLE_EVIDENCE_GATE_ENFORCE=1
    Both have their own dedicated tests. Here we isolate the persistence wrapper
    + per-transition handoff-row gate: unset the agent id (lock advisory-skips)
    and default the evidence gate to shadow. Tests that specifically exercise the
    stage gate re-set LIFECYCLE_EVIDENCE_GATE_ENFORCE themselves (per-test wins)."""
    monkeypatch.delenv("ORIN_AGENT_ID", raising=False)
    monkeypatch.setenv("LIFECYCLE_EVIDENCE_GATE_ENFORCE", "0")


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


class TestRecordHandoffVerify:
    def test_happy_path_returns_handoff(self):
        backend = FakeBackend()
        client = _make_client(backend)
        h = client.record_handoff(
            "WQ-UNI-001",
            from_stage="architect",
            to_stage="engineering",
            packet={"k": "v"},
        )
        assert h.wq_id == "WQ-UNI-001"
        assert h.to_stage == "engineering"
        assert h.id == 1

    def test_empty_insert_raises_ticketing_error(self):
        backend = FakeBackend()
        backend.return_empty_insert = True
        client = _make_client(backend)
        with pytest.raises(TicketingError, match="empty response"):
            client.record_handoff(
                "WQ-UNI-002",
                from_stage="engineering",
                to_stage="qa",
                packet={},
            )

    def test_silent_write_failure_raises_persistence_error(self):
        backend = FakeBackend()
        backend.swallow_insert = True  # insert "succeeds" but row vanishes
        client = _make_client(backend)
        with pytest.raises(HandoffPersistenceError) as exc:
            client.record_handoff(
                "WQ-UNI-003",
                from_stage="qa",
                to_stage="runtime_truth_keeper",
                packet={},
            )
        err = exc.value
        assert err.wq_id == "WQ-UNI-003"
        assert err.to_stage == "runtime_truth_keeper"
        assert err.handoff_id == 1

    def test_corrupt_refetch_raises_persistence_error(self):
        backend = FakeBackend()
        backend.corrupt_refetch = True
        client = _make_client(backend)
        with pytest.raises(HandoffPersistenceError, match="mismatched row"):
            client.record_handoff(
                "WQ-UNI-004",
                from_stage="x",
                to_stage="y",
                packet={},
            )

    def test_verify_false_skips_refetch(self):
        backend = FakeBackend()
        backend.swallow_insert = True  # would fail verify
        client = _make_client(backend)
        # Should NOT raise because verify=False bypasses re-fetch.
        h = client.record_handoff(
            "WQ-UNI-005",
            from_stage="a",
            to_stage="b",
            packet={},
            verify=False,
        )
        assert h.wq_id == "WQ-UNI-005"


# ---------------------------------------------------------------------------
# count_handoffs
# ---------------------------------------------------------------------------


class TestCountHandoffs:
    def test_zero_when_none(self):
        client = _make_client(FakeBackend())
        assert client.count_handoffs("WQ-UNI-EMPTY") == 0

    def test_counts_only_matching_wq_id(self):
        backend = FakeBackend()
        client = _make_client(backend)
        for stage in ("architect", "engineering", "qa"):
            client.record_handoff(
                "WQ-UNI-100",
                from_stage="ps",
                to_stage=stage,
                packet={},
            )
        client.record_handoff(
            "WQ-UNI-200",
            from_stage="ps",
            to_stage="architect",
            packet={},
        )
        assert client.count_handoffs("WQ-UNI-100") == 3
        assert client.count_handoffs("WQ-UNI-200") == 1
        assert client.count_handoffs("WQ-UNI-300") == 0


# ---------------------------------------------------------------------------
# Gate utility
# ---------------------------------------------------------------------------


class TestHandoffPersistenceGate:
    def test_gate_pass(self, monkeypatch, capsys):
        from tools.validate import handoff_persistence_gate as gate_mod
        backend = FakeBackend()
        client = _make_client(backend)
        client.record_handoff(
            "WQ-UNI-G1", from_stage="ps", to_stage="architect", packet={}
        )

        def _fake_default_client():
            return client

        monkeypatch.setattr(
            "tools.ticketing.default_client", _fake_default_client
        )
        rc = gate_mod.gate("WQ-UNI-G1", minimum=1)
        assert rc == 0
        out = capsys.readouterr().out
        assert "OK" in out

    def test_gate_fail(self, monkeypatch, capsys):
        from tools.validate import handoff_persistence_gate as gate_mod
        backend = FakeBackend()
        client = _make_client(backend)

        def _fake_default_client():
            return client

        monkeypatch.setattr(
            "tools.ticketing.default_client", _fake_default_client
        )
        rc = gate_mod.gate("WQ-UNI-G2", minimum=2)
        assert rc == 1
        err = capsys.readouterr().err
        assert "FAIL" in err and "WQ-UNI-G2" in err

    def test_gate_list_diagnostic(self, monkeypatch, capsys):
        from tools.validate import handoff_persistence_gate as gate_mod
        backend = FakeBackend()
        client = _make_client(backend)
        client.record_handoff(
            "WQ-UNI-G3", from_stage="ps", to_stage="architect", packet={}
        )

        def _fake_default_client():
            return client

        monkeypatch.setattr(
            "tools.ticketing.default_client", _fake_default_client
        )
        rc = gate_mod.gate("WQ-UNI-G3", minimum=1, show_list=True)
        assert rc == 0
        out = capsys.readouterr().out
        assert "ps -> architect" in out

    def test_gate_main_entry_point(self, monkeypatch, capsys):
        from tools.validate import handoff_persistence_gate as gate_mod
        backend = FakeBackend()
        client = _make_client(backend)
        client.record_handoff(
            "WQ-UNI-GMAIN", from_stage="ps", to_stage="architect", packet={}
        )

        def _fake_default_client():
            return client

        monkeypatch.setattr(
            "tools.ticketing.default_client", _fake_default_client
        )
        monkeypatch.setattr(
            "sys.argv",
            ["handoff_persistence_gate.py", "--wq-id", "WQ-UNI-GMAIN", "--min", "1", "--list"],
        )
        rc = gate_mod.main()
        assert rc == 0
        out = capsys.readouterr().out
        assert "WQ-UNI-GMAIN" in out

    def test_gate_list_empty(self, monkeypatch, capsys):
        from tools.validate import handoff_persistence_gate as gate_mod
        backend = FakeBackend()
        client = _make_client(backend)

        def _fake_default_client():
            return client

        monkeypatch.setattr(
            "tools.ticketing.default_client", _fake_default_client
        )
        rc = gate_mod.gate("WQ-UNI-GEMPTY", minimum=0, show_list=True)
        assert rc == 0
        out = capsys.readouterr().out
        assert "0 handoffs persisted" in out


# ---------------------------------------------------------------------------
# Per-transition handoff gate inside _validate_stage_transition (new for 3382)
# ---------------------------------------------------------------------------


class TestPerTransitionHandoffGate:
    """REQ-3382-001..004: stage transition requires matching handoff row.

    Tests target the new gate at the top of _validate_stage_transition.
    Transitions chosen to bypass the existing per-transition note checks so
    only the new handoff-gate path is exercised:
      * engineering -> product_steward — no arm in _validate_stage_transition
      * architect -> product_steward — no arm
    Self-transition: same stage on both sides — early-return path.
    """

    def test_missing_handoff_raises_persistence_error(self, monkeypatch):
        monkeypatch.setenv("LIFECYCLE_EVIDENCE_GATE_ENFORCE", "1")
        backend = FakeBackend()
        client = _make_client(backend)
        with pytest.raises(HandoffPersistenceError) as exc:
            client._validate_stage_transition(
                "WQ-UNI-T1", "engineering", "product_steward"
            )
        err = exc.value
        assert err.wq_id == "WQ-UNI-T1"
        assert err.to_stage == "product_steward"
        assert err.handoff_id is None
        assert "no handoffs row exists" in str(err)

    def test_matching_handoff_allows_transition(self, monkeypatch):
        monkeypatch.setenv("LIFECYCLE_EVIDENCE_GATE_ENFORCE", "1")
        backend = FakeBackend()
        client = _make_client(backend)
        # Stage a matching handoff row directly (this test exercises the stage
        # gate, not record_handoff's evidence validation — which under enforce=1
        # would reject this non-canonical transition). The gate only checks that
        # a row with matching (from_stage, to_stage) exists.
        backend.insert("handoffs", rows=[{
            "wq_id": "WQ-UNI-T2",
            "from_stage": "engineering",
            "to_stage": "product_steward",
            "packet": {},
        }])
        # Must not raise.
        client._validate_stage_transition(
            "WQ-UNI-T2", "engineering", "product_steward"
        )

    def test_self_transition_is_exempt(self, monkeypatch):
        monkeypatch.setenv("LIFECYCLE_EVIDENCE_GATE_ENFORCE", "1")
        backend = FakeBackend()
        client = _make_client(backend)
        # No handoff staged; self-transition early-returns before gate.
        client._validate_stage_transition(
            "WQ-UNI-T3", "product_steward", "product_steward"
        )

    def test_shadow_mode_logs_without_raising(self, monkeypatch, caplog):
        monkeypatch.setenv("LIFECYCLE_EVIDENCE_GATE_ENFORCE", "0")
        backend = FakeBackend()
        client = _make_client(backend)
        import logging as _logging
        with caplog.at_level(_logging.WARNING):
            # Must NOT raise under shadow mode even with no handoff.
            client._validate_stage_transition(
                "WQ-UNI-T4", "architect", "product_steward"
            )
        assert any(
            "no handoffs row exists" in rec.message
            and "WQ-UNI-T4" in rec.message
            for rec in caplog.records
        )
