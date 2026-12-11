"""Tests for the Witness chain-by-trace REST endpoint.

WQ-UNI-3548-CHILD-09b moved this surface from the old receipts-by-trace route
to ``GET /v1/witness/chain/by-trace/{trace_id}``, which VERIFIES A CHAIN via
``app.state.witness_governed_action_persistence`` (find_chain_by_trace +
verify_chain) under a super-admin gate. These tests assert that new contract
(rest_api.py:355-424). The old receipts-by-trace behaviour was intentionally
superseded.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from src.protocols.runtime.witness.rest_api import (
    register_witness_routes,
    ERR_WITNESS_NOT_AUTHORIZED,
    ERR_WITNESS_PERSISTENCE_UNAVAILABLE,
    ERR_WITNESS_CHAIN_NOT_FOUND,
)


class TestWitnessChainByTrace:
    """GET /v1/witness/chain/by-trace/{trace_id} — chain verify by trace_id."""

    def _make_app(self, persistence):
        from fastapi import FastAPI
        app = FastAPI()
        app.state.witness_governed_action_persistence = persistence
        app.state.witness_super_admin_check = lambda _: True
        register_witness_routes(app)
        return app

    def test_verifies_chain_for_trace_id(self):
        """find_chain_by_trace -> (chain_id, records) then verify_chain ->
        the §4 chain-verify payload (rest_api.py:421-424, _build_response)."""
        records = [{"receipt_id": "rcpt_001"}, {"receipt_id": "rcpt_002"}]
        # verify_chain result: _build_response reads verified_count /
        # first_break_index / break_reason (rest_api.py:80-82).
        result = SimpleNamespace(
            verified_count=2,
            first_break_index=None,
            break_reason=None,
        )
        persistence = MagicMock()
        persistence.find_chain_by_trace.return_value = ("chain_abc", records)
        persistence.verify_chain.return_value = result

        client = TestClient(self._make_app(persistence))
        res = client.get("/v1/witness/chain/by-trace/trace_abc")

        assert res.status_code == 200
        data = res.json()
        # Exact _build_response shape (rest_api.py:78-85).
        assert data["chain_id"] == "chain_abc"
        assert data["verified_count"] == 2
        assert data["first_break_index"] is None
        assert data["break_reason"] is None
        assert data["since"] is None
        assert data["records"] == records
        persistence.find_chain_by_trace.assert_called_once_with("trace_abc")
        persistence.verify_chain.assert_called_once_with("chain_abc")

    def test_returns_404_when_no_chain_for_trace(self):
        """find_chain_by_trace -> (None, []) -> 404 (rest_api.py:402-406)."""
        persistence = MagicMock()
        persistence.find_chain_by_trace.return_value = (None, [])
        client = TestClient(self._make_app(persistence))
        res = client.get("/v1/witness/chain/by-trace/nonexistent")
        assert res.status_code == 404
        assert res.json()["error"] == ERR_WITNESS_CHAIN_NOT_FOUND

    def test_returns_503_when_persistence_unavailable(self):
        """No persistence -> 503 (rest_api.py:383-387)."""
        from fastapi import FastAPI
        app = FastAPI()
        app.state.witness_governed_action_persistence = None
        app.state.witness_super_admin_check = lambda _: True
        register_witness_routes(app)
        client = TestClient(app)
        res = client.get("/v1/witness/chain/by-trace/trace_abc")
        assert res.status_code == 503
        assert res.json()["error"] == ERR_WITNESS_PERSISTENCE_UNAVAILABLE

    def test_returns_403_when_not_super_admin(self):
        """Non-super-admin -> 403 (rest_api.py:375-379)."""
        from fastapi import FastAPI
        app = FastAPI()
        app.state.witness_governed_action_persistence = MagicMock()
        app.state.witness_super_admin_check = lambda _: False
        register_witness_routes(app)
        client = TestClient(app)
        res = client.get("/v1/witness/chain/by-trace/trace_abc")
        assert res.status_code == 403
        assert res.json()["error"] == ERR_WITNESS_NOT_AUTHORIZED

    def test_returns_502_when_lookup_raises(self):
        """find_chain_by_trace raises -> 502 (rest_api.py:388-401)."""
        persistence = MagicMock()
        persistence.find_chain_by_trace.side_effect = RuntimeError("backend down")
        client = TestClient(self._make_app(persistence))
        res = client.get("/v1/witness/chain/by-trace/trace_abc")
        assert res.status_code == 502
