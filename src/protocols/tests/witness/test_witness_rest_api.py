"""WQ-UNI-3197: REST API verification tests for runtime/witness/rest_api.py.

Covers the §8 scenarios from the architect design as REST round-trips
via FastAPI ``TestClient``. Auth gate is wired via
``app.state.witness_super_admin_check``.
"""

from __future__ import annotations

import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.protocols.runtime.witness.evf_emitter import (
    EVFSubmitTestimony,
    InMemoryWitnessPersistence,
    WITNESS_GENESIS_HASH,
    chain_hash,
)
from src.protocols.runtime.witness import rest_api as witness_rest


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_testimony(
    *,
    customer_id: str,
    seq_offset: int,
    prior_chain_hash: str = WITNESS_GENESIS_HASH,
) -> EVFSubmitTestimony:
    return EVFSubmitTestimony(
        session_id=f"sess-{seq_offset}",
        submission_id=f"sub-{seq_offset}",
        customer_id=customer_id,
        caller_org_id="org-A",
        composite_key=("REF", "initial", "2026-05-08"),
        schema_id="evf-7-0",
        prism_package_id=None,
        submitted_at=f"2026-05-08T00:0{seq_offset}:00Z",
        prior_chain_hash=prior_chain_hash,
    )


def _seed_chain(p: InMemoryWitnessPersistence, customer_id: str, n: int) -> None:
    chain_id = f"evf:{customer_id}"
    for i in range(n):
        seq, prior = p.get_chain_head(chain_id)
        t = _make_testimony(customer_id=customer_id, seq_offset=i, prior_chain_hash=prior)
        p.append_testimony(
            chain_id=chain_id,
            sequence_no=seq,
            testimony=t,
            record_chain_hash=chain_hash(t),
        )


def _make_app(
    *,
    persistence: InMemoryWitnessPersistence | None = None,
    is_super_admin: bool = True,
) -> FastAPI:
    app = FastAPI()
    app.state.witness_persistence = persistence
    app.state.witness_super_admin_check = lambda _req: is_super_admin
    witness_rest.register_witness_routes(app)
    return app


def _client(**kwargs) -> TestClient:
    return TestClient(_make_app(**kwargs))


# ---------------------------------------------------------------------------
# Auth: 403 / default fail-closed
# ---------------------------------------------------------------------------


def test_non_super_admin_returns_403_with_typed_error():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "x", 1)
    client = _client(persistence=p, is_super_admin=False)
    resp = client.get("/v1/witness/chain/evf:x")
    assert resp.status_code == 403
    assert resp.json() == {"error": witness_rest.ERR_WITNESS_NOT_AUTHORIZED}


def test_default_super_admin_check_rejects_request():
    """When app.state lacks the check, the fail-closed default fires."""
    app = FastAPI()
    app.state.witness_persistence = InMemoryWitnessPersistence()
    witness_rest.register_witness_routes(app)
    resp = TestClient(app).get("/v1/witness/chain/evf:x")
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Persistence not wired → 503
# ---------------------------------------------------------------------------


def test_missing_persistence_returns_503():
    client = _client(persistence=None)
    resp = client.get("/v1/witness/chain/evf:x")
    assert resp.status_code == 503
    assert resp.json() == {"error": witness_rest.ERR_WITNESS_PERSISTENCE_UNAVAILABLE}


# ---------------------------------------------------------------------------
# 404 empty chain
# ---------------------------------------------------------------------------


def test_empty_chain_returns_404():
    client = _client(persistence=InMemoryWitnessPersistence())
    resp = client.get("/v1/witness/chain/evf:ghost")
    assert resp.status_code == 404
    assert resp.json() == {"error": witness_rest.ERR_WITNESS_CHAIN_NOT_FOUND}


# ---------------------------------------------------------------------------
# 200 clean chain
# ---------------------------------------------------------------------------


def test_clean_chain_returns_200_with_full_payload():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "alpha", 3)
    client = _client(persistence=p)
    resp = client.get("/v1/witness/chain/evf:alpha")
    assert resp.status_code == 200
    body = resp.json()
    assert body["chain_id"] == "evf:alpha"
    assert body["verified_count"] == 3
    assert body["first_break_index"] is None
    assert body["break_reason"] is None
    assert body["since"] is None
    assert len(body["records"]) == 3
    rec = body["records"][0]
    for key in (
        "sequence_no",
        "submitted_at",
        "chain_hash",
        "prior_chain_hash",
        "composite_key",
        "customer_id",
        "caller_org_id",
        "session_id",
        "submission_id",
        "schema_id",
        "prism_package_id",
    ):
        assert key in rec


# ---------------------------------------------------------------------------
# Break detection — 200 + first_break_index populated
# ---------------------------------------------------------------------------


def _corrupt_prior_hash(p: InMemoryWitnessPersistence, chain_id: str, seq: int) -> None:
    entries = p._chains[chain_id]
    idx = next(i for i, (s, _, _) in enumerate(entries) if s == seq)
    seq_no, t, h = entries[idx]
    new_t = EVFSubmitTestimony(
        session_id=t.session_id,
        submission_id=t.submission_id,
        customer_id=t.customer_id,
        caller_org_id=t.caller_org_id,
        composite_key=t.composite_key,
        schema_id=t.schema_id,
        prism_package_id=t.prism_package_id,
        submitted_at=t.submitted_at,
        prior_chain_hash="ff" + "0" * 62,
    )
    entries[idx] = (seq_no, new_t, h)


def _corrupt_record_hash(p: InMemoryWitnessPersistence, chain_id: str, seq: int) -> None:
    entries = p._chains[chain_id]
    idx = next(i for i, (s, _, _) in enumerate(entries) if s == seq)
    seq_no, t, _h = entries[idx]
    entries[idx] = (seq_no, t, "ee" + "0" * 62)


def test_hash_mismatch_break_returns_200_with_first_break_index():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "beta", 3)
    _corrupt_prior_hash(p, "evf:beta", seq=2)
    client = _client(persistence=p)
    resp = client.get("/v1/witness/chain/evf:beta")
    assert resp.status_code == 200
    body = resp.json()
    assert body["first_break_index"] == 2
    assert body["break_reason"] == "hash_mismatch"


def test_genesis_corrupt_break():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "gamma", 1)
    _corrupt_record_hash(p, "evf:gamma", seq=1)
    resp = _client(persistence=p).get("/v1/witness/chain/evf:gamma")
    assert resp.status_code == 200
    body = resp.json()
    assert body["break_reason"] == "genesis_corrupt"


def test_break_emits_audit_event_log(caplog):
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "delta", 2)
    _corrupt_prior_hash(p, "evf:delta", seq=2)
    with caplog.at_level(logging.WARNING, logger="runtime.witness.rest_api"):
        _client(persistence=p).get("/v1/witness/chain/evf:delta")
    matched = [r for r in caplog.records if "break_detected" in r.getMessage()]
    assert matched
    assert getattr(matched[0], "detected_via") == "rest"


# ---------------------------------------------------------------------------
# since filter trims records
# ---------------------------------------------------------------------------


def test_since_filter_trims_records():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "eps", 3)
    resp = _client(persistence=p).get(
        "/v1/witness/chain/evf:eps?since=2026-05-08T00:02:00Z"
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["since"] == "2026-05-08T00:02:00Z"
    assert len(body["records"]) == 1


# ---------------------------------------------------------------------------
# Persistence raises → 502
# ---------------------------------------------------------------------------


class _RaisingPersistence:
    def get_chain_records(self, *_a, **_kw):
        raise RuntimeError("backend exploded")

    def verify_chain(self, *_a, **_kw):  # pragma: no cover
        raise RuntimeError("never reached")


def test_persistence_exception_returns_502():
    app = FastAPI()
    app.state.witness_persistence = _RaisingPersistence()
    app.state.witness_super_admin_check = lambda _req: True
    witness_rest.register_witness_routes(app)
    resp = TestClient(app, raise_server_exceptions=False).get("/v1/witness/chain/evf:x")
    assert resp.status_code == 502


# ---------------------------------------------------------------------------
# JSON schema parity with CLI — _build_response is the shared helper
# ---------------------------------------------------------------------------


def test_build_response_shape_matches_cli_helper():
    """The shared _build_response is the contract surface for §4 schema."""
    from src.protocols.runtime.witness.evf_emitter import ChainVerificationResult

    result = ChainVerificationResult(
        chain_id="evf:z", verified_count=0, first_break_index=None, break_reason=None
    )
    payload = witness_rest._build_response(
        chain_id="evf:z", records=[], result=result, since=None
    )
    assert set(payload.keys()) == {
        "chain_id",
        "verified_count",
        "first_break_index",
        "break_reason",
        "since",
        "records",
    }
