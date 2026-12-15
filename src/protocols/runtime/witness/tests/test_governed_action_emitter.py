"""WQ-UNI-3548-CHILD-09b — tests for governed-action Witness emitter.

Covers REQ-3548-CHILD-09b-002 (hash determinism), -003 (find_chain_by_trace
known), -004 (unknown), -008 (failure isolation), -009 (opt-in emitter).
"""
from __future__ import annotations

import logging

import pytest

from src.protocols.runtime.witness.evf_emitter import WITNESS_GENESIS_HASH
from src.protocols.runtime.witness.governed_action_emitter import (
    GOVERNED_ACTION_CHAIN_PREFIX,
    GovernedActionEmitter,
    GovernedActionTestimony,
    InMemoryWitnessGovernedActionPersistence,
    canonical_bytes,
    chain_hash,
)


def _t(**overrides):
    defaults = dict(
        trace_id="trace_abc",
        decision_id=None,
        tenant_id="tenant_x",
        turn_number=1,
        sequence=1,
        overall_state="approved",
        selected_framework_ids=["eu_ai_act", "gdpr"],
        region="eu",
        jurisdiction="ie",
        decided_at="2026-05-29T10:00:00Z",
        prior_chain_hash=WITNESS_GENESIS_HASH,
    )
    defaults.update(overrides)
    return GovernedActionTestimony(**defaults)


class TestCanonicalAndHash:
    """REQ-3548-CHILD-09b-002 — testimony hash determinism."""

    def test_canonical_bytes_is_deterministic(self):
        t = _t()
        assert canonical_bytes(t) == canonical_bytes(t)

    def test_canonical_bytes_sorts_keys(self):
        # Same fields, different construction order → same bytes
        t1 = _t(trace_id="x", region="r")
        t2 = _t(region="r", trace_id="x")
        assert canonical_bytes(t1) == canonical_bytes(t2)

    def test_chain_hash_changes_when_field_changes(self):
        t1 = _t(trace_id="trace_a")
        t2 = _t(trace_id="trace_b")
        assert chain_hash(t1) != chain_hash(t2)

    def test_chain_hash_is_64_hex_chars(self):
        h = chain_hash(_t())
        assert len(h) == 64
        int(h, 16)  # parses as hex

    def test_canonical_bytes_includes_trace_id_top_level(self):
        # trace_id MUST be a top-level payload key so payload->>trace_id
        # PostgREST predicate works.
        raw = canonical_bytes(_t(trace_id="trace_lookup_me"))
        assert b'"trace_id":"trace_lookup_me"' in raw


class TestInMemoryPersistence:
    """REQ-3548-CHILD-09b-003/004 — find_chain_by_trace known/unknown."""

    def test_empty_chain_head_returns_genesis(self):
        p = InMemoryWitnessGovernedActionPersistence()
        seq, prev = p.get_chain_head("governed_action:tenant_a")
        assert seq == 1
        assert prev == WITNESS_GENESIS_HASH

    def test_append_then_get_records(self):
        p = InMemoryWitnessGovernedActionPersistence()
        t = _t()
        p.append_testimony(
            chain_id="governed_action:tenant_x",
            sequence_no=1,
            testimony=t,
            record_chain_hash=chain_hash(t),
        )
        rows = p.get_chain_records("governed_action:tenant_x")
        assert len(rows) == 1
        assert rows[0]["trace_id"] == "trace_abc"
        assert rows[0]["sequence_no"] == 1
        assert rows[0]["tenant_id"] == "tenant_x"

    def test_find_chain_by_trace_returns_chain_when_known(self):
        p = InMemoryWitnessGovernedActionPersistence()
        t = _t(trace_id="trace_target")
        p.append_testimony(
            chain_id="governed_action:tenant_target",
            sequence_no=1,
            testimony=t,
            record_chain_hash=chain_hash(t),
        )
        chain_id, records = p.find_chain_by_trace("trace_target")
        assert chain_id == "governed_action:tenant_target"
        assert len(records) == 1
        assert records[0]["trace_id"] == "trace_target"

    def test_find_chain_by_trace_returns_none_when_unknown(self):
        p = InMemoryWitnessGovernedActionPersistence()
        t = _t(trace_id="trace_known")
        p.append_testimony(
            chain_id="governed_action:tenant_x",
            sequence_no=1,
            testimony=t,
            record_chain_hash=chain_hash(t),
        )
        chain_id, records = p.find_chain_by_trace("trace_unknown")
        assert chain_id is None
        assert records == []

    def test_verify_chain_passes_for_valid_chain(self):
        p = InMemoryWitnessGovernedActionPersistence()
        chain = "governed_action:tenant_v"
        # 3 sequential records
        prev = WITNESS_GENESIS_HASH
        for i in range(1, 4):
            t = _t(
                trace_id=f"trace_{i}",
                sequence=i,
                prior_chain_hash=prev,
            )
            h = chain_hash(t)
            p.append_testimony(
                chain_id=chain,
                sequence_no=i,
                testimony=t,
                record_chain_hash=h,
            )
            prev = h
        result = p.verify_chain(chain)
        assert result.verified_count == 3
        assert result.first_break_index is None
        assert result.break_reason is None


class TestEmitterFailureIsolation:
    """REQ-3548-CHILD-09b-008 — emit failure must not raise."""

    class _RaisingPersistence:
        def get_chain_head(self, chain_id):
            raise RuntimeError("simulated backend failure")

        def append_testimony(self, **_):
            raise RuntimeError("should not be reached")

        def get_chain_records(self, chain_id, **_):
            return []

        def verify_chain(self, chain_id, **_):
            raise NotImplementedError

        def find_chain_by_trace(self, trace_id):
            return (None, [])

    def test_emit_swallows_exceptions(self, caplog):
        emitter = GovernedActionEmitter(self._RaisingPersistence())
        caplog.set_level(logging.WARNING, logger="runtime.witness.governed_action_emitter")
        # MUST NOT raise
        emitter.emit(
            trace_id="t1",
            tenant_id="tenant_iso",
            turn_number=1,
            sequence=1,
            overall_state="blocked_hard",
            selected_framework_ids=["eu_ai_act"],
            region="eu",
            jurisdiction="de",
            decided_at="2026-05-29T11:00:00Z",
        )
        # Structured log emitted
        assert any(
            "witness.governed_action.emit_failed" in r.message
            for r in caplog.records
        )

    def test_emit_writes_to_persistence_on_happy_path(self):
        p = InMemoryWitnessGovernedActionPersistence()
        emitter = GovernedActionEmitter(p)
        emitter.emit(
            trace_id="trace_happy",
            tenant_id="tenant_happy",
            turn_number=1,
            sequence=1,
            overall_state="approved",
            selected_framework_ids=["eu_ai_act"],
            region="eu",
            jurisdiction="ie",
            decided_at="2026-05-29T12:00:00Z",
        )
        chain_id, records = p.find_chain_by_trace("trace_happy")
        assert chain_id == f"{GOVERNED_ACTION_CHAIN_PREFIX}tenant_happy"
        assert len(records) == 1
        assert records[0]["trace_id"] == "trace_happy"
        assert records[0]["overall_state"] == "approved"

    def test_emit_builds_hash_chain_across_multiple_calls(self):
        p = InMemoryWitnessGovernedActionPersistence()
        emitter = GovernedActionEmitter(p)
        for i in range(1, 4):
            emitter.emit(
                trace_id=f"trace_{i}",
                tenant_id="tenant_chain",
                turn_number=1,
                sequence=i,
                overall_state="approved",
                selected_framework_ids=[],
                region=None,
                jurisdiction=None,
                decided_at=f"2026-05-29T1{i}:00:00Z",
            )
        result = p.verify_chain("governed_action:tenant_chain")
        assert result.verified_count == 3
        assert result.first_break_index is None
