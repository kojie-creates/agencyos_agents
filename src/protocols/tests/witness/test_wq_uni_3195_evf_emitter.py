"""WQ-UNI-3195 tests — Witness primitive emission on EVF submit success.

Covers (per architect design §8):
  1. Single-submit produces sequence_no=1 + prior_chain_hash=GENESIS.
  2. 3 sequential submits across same customer_id form a valid chain
     where each ``prior_chain_hash`` matches the preceding ``chain_hash``.
  3. 2 sequential submits across different customer_id produce 2
     independent chains (each sequence_no=1).
  4. Persistence failure does NOT propagate; submit returns 200;
     structured-event log emitted.
  5. Persistence absent (no adapter wired) — emit is a no-op; submit
     returns 200; no log noise.

Plus helper unit tests for ``canonical_bytes``, ``chain_hash``, and
``InMemoryWitnessPersistence.verify_chain``.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.protocols.runtime.evf._evf_domain_meta import DOMAIN_META, DOMAINS
from src.protocols.runtime.evf.intake_instrument import EVFIntakeInstrument
from src.protocols.runtime.evf.rest_api import create_app
from src.protocols.runtime.evf.test_wq_uni_251_evf_api import _ALL_REQUIRED_10_DOMAIN_FIELDS
from src.protocols.runtime.witness.evf_emitter import (
    ChainVerificationResult,
    EVFSubmitTestimony,
    EVF_CHAIN_PREFIX,
    InMemoryWitnessPersistence,
    WITNESS_GENESIS_HASH,
    canonical_bytes,
    chain_hash,
    emit_evf_submit_testimony,
    now_iso8601_z,
)


# ---------------------------------------------------------------------------
# Helper-level unit tests
# ---------------------------------------------------------------------------


class TestCanonicalBytes:
    def test_round_trip_through_json_is_stable(self) -> None:
        t = EVFSubmitTestimony(
            session_id="sess-A",
            submission_id="sub-A",
            customer_id="cust-A",
            caller_org_id="org-A",
            composite_key=("REF-1", "initial", "2026-05-07"),
            schema_id="evf-intake-v2-niti",
            prism_package_id="pkg-A",
            submitted_at="2026-05-07T22:00:00Z",
            prior_chain_hash=WITNESS_GENESIS_HASH,
        )
        b = canonical_bytes(t)
        # Sorted keys: caller_org_id < composite_key < customer_id ...
        decoded = json.loads(b)
        assert list(decoded.keys()) == sorted(decoded.keys())
        assert decoded["composite_key"] == ["REF-1", "initial", "2026-05-07"]

    def test_canonical_bytes_changes_when_any_field_changes(self) -> None:
        base = EVFSubmitTestimony(
            session_id="sess",
            submission_id="sub",
            customer_id="cust",
            caller_org_id=None,
            composite_key=("R", "initial", "2026-05-07"),
            schema_id="schema",
            prism_package_id=None,
            submitted_at="2026-05-07T22:00:00Z",
            prior_chain_hash=WITNESS_GENESIS_HASH,
        )
        h1 = chain_hash(base)
        from dataclasses import replace
        h2 = chain_hash(replace(base, session_id="sess-other"))
        assert h1 != h2

    def test_chain_hash_is_64_char_hex(self) -> None:
        t = EVFSubmitTestimony(
            session_id="x", submission_id="y", customer_id="z",
            caller_org_id=None, composite_key=("a", "b", "c"),
            schema_id="s", prism_package_id=None,
            submitted_at="2026-05-07T00:00:00Z",
            prior_chain_hash=WITNESS_GENESIS_HASH,
        )
        h = chain_hash(t)
        assert len(h) == 64
        assert all(ch in "0123456789abcdef" for ch in h)

    def test_genesis_hash_is_literal_zero_string(self) -> None:
        assert WITNESS_GENESIS_HASH == "0" * 64
        # NOT SHA-256 of the empty string.
        empty_sha = hashlib.sha256(b"").hexdigest()
        assert WITNESS_GENESIS_HASH != empty_sha

    def test_now_iso8601_z_format(self) -> None:
        ts = now_iso8601_z()
        assert ts.endswith("Z")
        assert "T" in ts
        # No microseconds:
        assert "." not in ts


# ---------------------------------------------------------------------------
# InMemoryWitnessPersistence
# ---------------------------------------------------------------------------


def _stub_testimony(
    *,
    customer_id: str = "cust-A",
    session_id: str = "sess-A",
    prior_chain_hash: str = WITNESS_GENESIS_HASH,
) -> EVFSubmitTestimony:
    return EVFSubmitTestimony(
        session_id=session_id,
        submission_id=f"sub-{session_id}",
        customer_id=customer_id,
        caller_org_id="org-X",
        composite_key=(f"REF-{session_id}", "initial", "2026-05-07"),
        schema_id="evf-intake-v2-niti",
        prism_package_id=f"pkg-{session_id}",
        submitted_at="2026-05-07T22:00:00Z",
        prior_chain_hash=prior_chain_hash,
    )


class TestInMemoryPersistence:
    def test_empty_chain_returns_genesis(self) -> None:
        p = InMemoryWitnessPersistence()
        seq, prior = p.get_chain_head("evf:cust-1")
        assert seq == 1
        assert prior == WITNESS_GENESIS_HASH

    def test_append_and_advance_chain_head(self) -> None:
        p = InMemoryWitnessPersistence()
        t = _stub_testimony()
        h = chain_hash(t)
        p.append_testimony(
            chain_id="evf:cust-A",
            sequence_no=1,
            testimony=t,
            record_chain_hash=h,
        )
        seq, prior = p.get_chain_head("evf:cust-A")
        assert seq == 2
        assert prior == h

    def test_append_rejects_duplicate_sequence(self) -> None:
        p = InMemoryWitnessPersistence()
        t = _stub_testimony()
        h = chain_hash(t)
        p.append_testimony(
            chain_id="evf:cust-A",
            sequence_no=1,
            testimony=t,
            record_chain_hash=h,
        )
        with pytest.raises(ValueError):
            p.append_testimony(
                chain_id="evf:cust-A",
                sequence_no=1,
                testimony=t,
                record_chain_hash=h,
            )

    def test_verify_chain_passes_for_valid_three_record_chain(self) -> None:
        p = InMemoryWitnessPersistence()
        prior = WITNESS_GENESIS_HASH
        for i in range(3):
            t = _stub_testimony(
                session_id=f"sess-{i}",
                prior_chain_hash=prior,
            )
            h = chain_hash(t)
            p.append_testimony(
                chain_id="evf:cust-A",
                sequence_no=i + 1,
                testimony=t,
                record_chain_hash=h,
            )
            prior = h
        result = p.verify_chain("evf:cust-A")
        assert result.verified_count == 3
        assert result.first_break_index is None
        assert result.break_reason is None

    def test_verify_chain_empty_returns_zero_no_break(self) -> None:
        p = InMemoryWitnessPersistence()
        result = p.verify_chain("evf:nobody")
        assert result.verified_count == 0
        assert result.first_break_index is None

    def test_verify_chain_detects_genesis_corrupt(self) -> None:
        # First record carries non-genesis prior_chain_hash → break.
        p = InMemoryWitnessPersistence()
        bogus = _stub_testimony(prior_chain_hash="a" * 64)
        p.append_testimony(
            chain_id="evf:cust-bad",
            sequence_no=1,
            testimony=bogus,
            record_chain_hash=chain_hash(bogus),
        )
        result = p.verify_chain("evf:cust-bad")
        assert result.first_break_index == 1
        assert result.break_reason == "hash_mismatch"

    def test_verify_chain_detects_recorded_hash_corruption(self) -> None:
        # Record with mismatched recorded_hash → break at sequence_no.
        p = InMemoryWitnessPersistence()
        t = _stub_testimony()
        # Inject directly to bypass append_testimony's would-recompute path
        # (here we WANT a wrong recorded hash).
        p._chains["evf:cust-corrupt"] = [(1, t, "f" * 64)]
        result = p.verify_chain("evf:cust-corrupt")
        # genesis_corrupt because seq == 1.
        assert result.first_break_index == 1
        assert result.break_reason == "genesis_corrupt"

    def test_verify_chain_detects_sequence_gap(self) -> None:
        # Manually craft 2 records with sequence_no 1 + 3 (gap).
        p = InMemoryWitnessPersistence()
        t1 = _stub_testimony(session_id="s1")
        h1 = chain_hash(t1)
        t3 = _stub_testimony(session_id="s3", prior_chain_hash=h1)
        h3 = chain_hash(t3)
        p._chains["evf:cust-gap"] = [(1, t1, h1), (3, t3, h3)]
        result = p.verify_chain("evf:cust-gap")
        assert result.break_reason == "sequence_gap"
        assert result.first_break_index == 3

    def test_verify_chain_since_filter_skips_old_records(self) -> None:
        p = InMemoryWitnessPersistence()
        prior = WITNESS_GENESIS_HASH
        for i in range(2):
            t = _stub_testimony(
                session_id=f"sess-{i}",
                prior_chain_hash=prior,
            )
            h = chain_hash(t)
            p.append_testimony(
                chain_id="evf:cust-S",
                sequence_no=i + 1,
                testimony=t,
                record_chain_hash=h,
            )
            prior = h
        result = p.verify_chain(
            "evf:cust-S", since="2099-12-31T00:00:00Z"
        )
        # All entries skipped; verified_count == 0 but no break.
        assert result.verified_count == 0
        assert result.break_reason is None


# ---------------------------------------------------------------------------
# emit_evf_submit_testimony helper
# ---------------------------------------------------------------------------


def _emit_args(**overrides) -> dict[str, Any]:
    base = dict(
        session_id="sess-1",
        submission_id="sub-1",
        customer_id="cust-1",
        caller_org_id="org-1",
        composite_key=("REF-1", "initial", "2026-05-07"),
        schema_id="evf-intake-v2-niti",
        prism_package_id="pkg-1",
        submitted_at="2026-05-07T22:00:00Z",
    )
    base.update(overrides)
    return base


class TestEmitter:
    def test_first_submit_uses_genesis_prior_hash(self) -> None:
        p = InMemoryWitnessPersistence()
        h = emit_evf_submit_testimony(persistence=p, **_emit_args())
        assert h is not None
        # Inspect chain.
        chain = p._chains[f"{EVF_CHAIN_PREFIX}cust-1"]
        seq, t, recorded = chain[0]
        assert seq == 1
        assert t.prior_chain_hash == WITNESS_GENESIS_HASH
        assert recorded == h

    def test_three_sequential_submits_form_valid_chain(self) -> None:
        p = InMemoryWitnessPersistence()
        hashes = []
        for i in range(3):
            h = emit_evf_submit_testimony(
                persistence=p,
                **_emit_args(session_id=f"sess-{i}", submission_id=f"sub-{i}"),
            )
            hashes.append(h)
        chain = p._chains["evf:cust-1"]
        assert len(chain) == 3
        # Chain integrity: each prior_chain_hash equals preceding record hash.
        for i, (seq, t, recorded) in enumerate(chain):
            assert seq == i + 1
            if i == 0:
                assert t.prior_chain_hash == WITNESS_GENESIS_HASH
            else:
                _, _, prev_recorded = chain[i - 1]
                assert t.prior_chain_hash == prev_recorded
        # verify_chain passes.
        result = p.verify_chain("evf:cust-1")
        assert result.verified_count == 3
        assert result.first_break_index is None

    def test_two_customers_get_independent_chains(self) -> None:
        p = InMemoryWitnessPersistence()
        emit_evf_submit_testimony(
            persistence=p, **_emit_args(customer_id="cust-A")
        )
        emit_evf_submit_testimony(
            persistence=p, **_emit_args(customer_id="cust-B")
        )
        chain_a = p._chains["evf:cust-A"]
        chain_b = p._chains["evf:cust-B"]
        assert len(chain_a) == 1 and len(chain_b) == 1
        # Both chains start at sequence_no=1 with GENESIS prior hash.
        assert chain_a[0][0] == 1 and chain_b[0][0] == 1
        assert chain_a[0][1].prior_chain_hash == WITNESS_GENESIS_HASH
        assert chain_b[0][1].prior_chain_hash == WITNESS_GENESIS_HASH

    def test_persistence_failure_does_not_propagate(self, caplog) -> None:
        class BoomPersistence:
            def get_chain_head(self, chain_id):
                raise RuntimeError("boom")

            def append_testimony(self, **_):
                raise RuntimeError("never reached")

            def verify_chain(self, chain_id, *, since=None):
                raise NotImplementedError

        with caplog.at_level(
            logging.ERROR, logger="runtime.witness.evf_emitter"
        ):
            result = emit_evf_submit_testimony(
                persistence=BoomPersistence(), **_emit_args()
            )
        assert result is None
        # Structured-event log emitted.
        assert any(
            "witness.evf.submit.emit_failed" in (r.message or "")
            for r in caplog.records
        )

    def test_no_persistence_adapter_is_silent_noop(self, caplog) -> None:
        with caplog.at_level(
            logging.DEBUG, logger="runtime.witness.evf_emitter"
        ):
            result = emit_evf_submit_testimony(
                persistence=None, **_emit_args()
            )
        assert result is None
        assert caplog.records == []  # zero logs emitted


# ---------------------------------------------------------------------------
# REST integration — wired into submit handler
# ---------------------------------------------------------------------------


def _all_domains_nested(*, customer_id: str, session_reference: str) -> dict:
    flat = _ALL_REQUIRED_10_DOMAIN_FIELDS
    domain_responses = []
    for domain in DOMAINS:
        meta = DOMAIN_META[domain]
        prefix = meta["notesField"].split("_")[0]
        qa = {q: flat.get(q, f"answer for {q}") for q in meta["questions"]}
        entry = {
            "domain": domain,
            "question_answers": qa,
            "risk_signal": flat.get(f"{prefix}_risk_signal", "indicator_present"),
            "session_notes": flat.get(f"{prefix}_session_notes", "n"),
            "priority_action": f"{prefix} priority",
        }
        if meta.get("is_per_system"):
            entry["system_index"] = 1
        domain_responses.append(entry)
    return {
        "session": {
            "session_organisation": "Witness Smoke Org",
            "session_primary_contact": "Alice",
            "session_role_title": "Practitioner",
            "session_date_of_intake": "2026-05-07",
            "session_completed_by": "Alice",
            "practitioner_name": "Alice",
            "practitioner_email": "a@example.com",
            "session_reference": session_reference,
            "instrument_id": "evf-intake-v2-niti",
            "instrument_version": "1.0",
            "assessment_type": "initial",
            "customer_id": customer_id,
            "prequal_gate_passed": True,
            "prequal_id": "PREQ-WITNESS",
        },
        "domain_responses": domain_responses,
        "diagnostic": {
            "practitioner_notes": "n",
            "recommended_next_steps": "next",
        },
    }


def test_rest_submit_emits_witness_primitive(auth_headers: dict) -> None:
    instrument = EVFIntakeInstrument()
    persistence = InMemoryWitnessPersistence()
    client = TestClient(create_app(instrument, witness_persistence=persistence))

    payload = _all_domains_nested(customer_id="cust-REST-A", session_reference="REST-A")
    resp = client.post(
        "/api/evf/sessions/REST-A/submit",
        json={"field_values": payload},
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    chain = persistence._chains.get("evf:cust-REST-A", [])
    assert len(chain) == 1
    seq, testimony, _ = chain[0]
    assert seq == 1
    assert testimony.customer_id == "cust-REST-A"
    assert testimony.composite_key == ("REST-A", "initial", "2026-05-07")
    assert testimony.prior_chain_hash == WITNESS_GENESIS_HASH


def test_rest_submit_three_sequential_form_chain(auth_headers: dict) -> None:
    instrument = EVFIntakeInstrument()
    persistence = InMemoryWitnessPersistence()
    client = TestClient(create_app(instrument, witness_persistence=persistence))

    for i in range(3):
        payload = _all_domains_nested(
            customer_id="cust-REST-CHAIN",
            session_reference=f"CHAIN-{i}",
        )
        # Each submit needs a unique session_date_of_intake to avoid
        # composite-key dedupe on the second hit.
        payload["session"]["session_date_of_intake"] = f"2026-05-{7 + i:02d}"
        resp = client.post(
            f"/api/evf/sessions/CHAIN-{i}/submit",
            json={"field_values": payload},
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
    result = persistence.verify_chain("evf:cust-REST-CHAIN")
    assert result.verified_count == 3
    assert result.first_break_index is None


def test_rest_submit_no_persistence_adapter_returns_200(
    auth_headers: dict,
) -> None:
    instrument = EVFIntakeInstrument()
    # No witness_persistence kwarg → app.state.witness_persistence = None.
    client = TestClient(create_app(instrument))
    payload = _all_domains_nested(
        customer_id="cust-NO-WITNESS",
        session_reference="NO-WITNESS",
    )
    resp = client.post(
        "/api/evf/sessions/NO-WITNESS/submit",
        json={"field_values": payload},
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text


def test_rest_submit_persistence_failure_does_not_mask_200(
    auth_headers: dict, caplog,
) -> None:
    class BoomPersistence:
        def get_chain_head(self, chain_id):
            raise RuntimeError("boom")

        def append_testimony(self, **_):
            raise RuntimeError("never reached")

        def verify_chain(self, chain_id, *, since=None):
            raise NotImplementedError

    instrument = EVFIntakeInstrument()
    client = TestClient(
        create_app(instrument, witness_persistence=BoomPersistence())
    )
    payload = _all_domains_nested(
        customer_id="cust-BOOM",
        session_reference="BOOM",
    )
    with caplog.at_level(
        logging.ERROR, logger="runtime.witness.evf_emitter"
    ):
        resp = client.post(
            "/api/evf/sessions/BOOM/submit",
            json={"field_values": payload},
            headers=auth_headers,
        )
    # Submit success is preserved.
    assert resp.status_code == 200, resp.text
    # Failure was structured-logged.
    assert any(
        "witness.evf.submit.emit_failed" in (r.message or "")
        for r in caplog.records
    )
