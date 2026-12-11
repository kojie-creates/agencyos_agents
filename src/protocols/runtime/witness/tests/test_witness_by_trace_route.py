"""WQ-UNI-3548-CHILD-09b — tests for GET /v1/witness/chain/by-trace/{trace_id}.

Covers REQ-3548-CHILD-09b-005 (200 success), -006 (404), -007 (403),
plus 503/502 surface.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.protocols.runtime.witness.evf_emitter import WITNESS_GENESIS_HASH
from src.protocols.runtime.witness.governed_action_emitter import (
    GovernedActionTestimony,
    InMemoryWitnessGovernedActionPersistence,
    chain_hash,
)
from src.protocols.runtime.witness.rest_api import (
    ERR_WITNESS_CHAIN_NOT_FOUND,
    ERR_WITNESS_NOT_AUTHORIZED,
    ERR_WITNESS_PERSISTENCE_UNAVAILABLE,
    register_witness_routes,
)


def _make_app(persistence=None, *, super_admin: bool = True) -> FastAPI:
    app = FastAPI()
    if persistence is not None:
        app.state.witness_governed_action_persistence = persistence
    app.state.witness_super_admin_check = lambda _r: super_admin
    register_witness_routes(app)
    return app


def _seed(persistence, *, trace_id: str, chain_id: str = "governed_action:tenant_x"):
    t = GovernedActionTestimony(
        trace_id=trace_id,
        decision_id=None,
        tenant_id="tenant_x",
        turn_number=1,
        sequence=1,
        overall_state="approved",
        selected_framework_ids=["eu_ai_act"],
        region="eu",
        jurisdiction="ie",
        decided_at="2026-05-29T10:00:00Z",
        prior_chain_hash=WITNESS_GENESIS_HASH,
    )
    persistence.append_testimony(
        chain_id=chain_id,
        sequence_no=1,
        testimony=t,
        record_chain_hash=chain_hash(t),
    )


class TestByTraceRoute:
    """GET /v1/witness/chain/by-trace/{trace_id}"""

    def test_200_returns_chain_verification_payload(self):
        # REQ-3548-CHILD-09b-005
        p = InMemoryWitnessGovernedActionPersistence()
        _seed(p, trace_id="trace_seed")
        client = TestClient(_make_app(p))
        res = client.get("/v1/witness/chain/by-trace/trace_seed")
        assert res.status_code == 200
        body = res.json()
        assert body["chain_id"] == "governed_action:tenant_x"
        assert body["verified_count"] == 1
        assert body["first_break_index"] is None
        assert body["break_reason"] is None
        assert len(body["records"]) == 1

    def test_404_when_trace_id_not_found(self):
        # REQ-3548-CHILD-09b-006
        p = InMemoryWitnessGovernedActionPersistence()
        _seed(p, trace_id="some_other_trace")
        client = TestClient(_make_app(p))
        res = client.get("/v1/witness/chain/by-trace/nonexistent_trace")
        assert res.status_code == 404
        assert res.json()["error"] == ERR_WITNESS_CHAIN_NOT_FOUND

    def test_403_when_not_super_admin(self):
        # REQ-3548-CHILD-09b-007
        p = InMemoryWitnessGovernedActionPersistence()
        _seed(p, trace_id="trace_seed")
        client = TestClient(_make_app(p, super_admin=False))
        res = client.get("/v1/witness/chain/by-trace/trace_seed")
        assert res.status_code == 403
        assert res.json()["error"] == ERR_WITNESS_NOT_AUTHORIZED

    def test_503_when_persistence_not_wired(self):
        client = TestClient(_make_app(persistence=None))
        res = client.get("/v1/witness/chain/by-trace/any_trace")
        assert res.status_code == 503
        assert res.json()["error"] == ERR_WITNESS_PERSISTENCE_UNAVAILABLE

    def test_502_on_persistence_lookup_exception(self):
        class _Boom:
            def find_chain_by_trace(self, _trace_id):
                raise RuntimeError("simulated")
        client = TestClient(_make_app(_Boom()))
        res = client.get("/v1/witness/chain/by-trace/any_trace")
        assert res.status_code == 502

    def test_502_on_verify_exception(self):
        class _BoomVerify:
            def find_chain_by_trace(self, _trace_id):
                return ("governed_action:tenant_x", [])
            def verify_chain(self, _chain_id, **_):
                raise RuntimeError("verify boom")
        client = TestClient(_make_app(_BoomVerify()))
        res = client.get("/v1/witness/chain/by-trace/any_trace")
        assert res.status_code == 502
