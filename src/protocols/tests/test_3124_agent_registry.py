"""WQ-UNI-3124 — AgentRegistry tests."""

from __future__ import annotations

import threading

import pytest

from src.protocols.runtime.reflect.agent_registry import AgentRegistry


class TestRegisterUnregister:
    def test_register_new_returns_true(self):
        r = AgentRegistry()
        assert r.register("a") is True
        assert "a" in r

    def test_register_duplicate_returns_false(self):
        r = AgentRegistry()
        r.register("a")
        assert r.register("a") is False

    def test_unregister_existing_returns_true(self):
        r = AgentRegistry()
        r.register("a")
        assert r.unregister("a") is True
        assert "a" not in r

    def test_unregister_absent_returns_false(self):
        r = AgentRegistry()
        assert r.unregister("ghost") is False


class TestSnapshot:
    def test_snapshot_returns_tuple(self):
        r = AgentRegistry()
        r.register("a")
        r.register("b")
        snap = r.snapshot()
        assert isinstance(snap, tuple)
        assert set(snap) == {"a", "b"}

    def test_snapshot_isolated_from_later_mutations(self):
        r = AgentRegistry()
        r.register("a")
        snap = r.snapshot()
        r.register("b")
        r.unregister("a")
        assert set(snap) == {"a"}


class TestDunder:
    def test_contains(self):
        r = AgentRegistry()
        r.register("x")
        assert "x" in r
        assert "y" not in r

    def test_len(self):
        r = AgentRegistry()
        assert len(r) == 0
        r.register("a")
        r.register("b")
        assert len(r) == 2
        r.unregister("a")
        assert len(r) == 1


class TestThreadSafety:
    def test_concurrent_register_unregister(self):
        r = AgentRegistry()
        n_threads = 10
        n_ops = 200
        ids = [f"agent-{i}" for i in range(20)]

        def worker(seed: int):
            for j in range(n_ops):
                aid = ids[(seed + j) % len(ids)]
                if (seed + j) % 2 == 0:
                    r.register(aid)
                else:
                    r.unregister(aid)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        # Final state must be a subset of known IDs (no corruption)
        snap = set(r.snapshot())
        assert snap <= set(ids)


class TestSeedFromWitness:
    def test_seed_distinct_session_ids(self):
        events = [
            {"session_id": "agent-1", "event_type": "x"},
            {"session_id": "agent-2", "event_type": "x"},
            {"session_id": "agent-1", "event_type": "y"},
            {"session_id": "agent-3", "event_type": "z"},
        ]

        class StubReader:
            def iter_stream(self, time_range=None):
                yield from events

        r = AgentRegistry()
        added = r.seed_from_witness(StubReader())
        assert added == 3
        assert set(r.snapshot()) == {"agent-1", "agent-2", "agent-3"}

    def test_seed_skips_missing_session_id(self):
        events = [
            {"event_type": "x"},  # no session_id
            {"session_id": "", "event_type": "y"},  # empty
            {"session_id": "agent-1", "event_type": "z"},
        ]

        class StubReader:
            def iter_stream(self, time_range=None):
                yield from events

        r = AgentRegistry()
        added = r.seed_from_witness(StubReader())
        assert added == 1
        assert set(r.snapshot()) == {"agent-1"}

    def test_seed_handles_reader_exception(self):
        class ExplodingReader:
            def iter_stream(self, time_range=None):
                raise RuntimeError("disk gone")
                yield  # pragma: no cover

        r = AgentRegistry()
        added = r.seed_from_witness(ExplodingReader())
        assert added == 0
        assert len(r) == 0

    def test_seed_skips_non_dict_events(self):
        class StubReader:
            def iter_stream(self, time_range=None):
                yield "not-a-dict"
                yield {"session_id": "agent-1"}

        r = AgentRegistry()
        added = r.seed_from_witness(StubReader())
        assert added == 1


class TestBulkRegister:
    def test_bulk_register_counts_new(self):
        r = AgentRegistry()
        added = r.bulk_register(["a", "b", "a", "c"])
        assert added == 3
        assert set(r.snapshot()) == {"a", "b", "c"}
