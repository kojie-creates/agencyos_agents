"""WQ-UNI-3197: CLI verification tests for tools/witness/verify_evf.py.

Covers the 13 §8 scenarios from the architect design. Break tests use
``InMemoryWitnessPersistence`` because the production Supabase trigger
``witness_evf_block_mutation`` rejects UPDATE / DELETE.
"""

from __future__ import annotations

import io
import json
import logging
from typing import Any

import pytest
import requests

from src.protocols.runtime.witness.evf_emitter import (
    EVFSubmitTestimony,
    InMemoryWitnessPersistence,
    WITNESS_GENESIS_HASH,
    chain_hash,
)
from tools.witness import verify_evf as cli


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_testimony(
    *,
    customer_id: str,
    seq_offset: int = 0,
    prior_chain_hash: str = WITNESS_GENESIS_HASH,
) -> EVFSubmitTestimony:
    return EVFSubmitTestimony(
        session_id=f"sess-{customer_id}-{seq_offset}",
        submission_id=f"sub-{customer_id}-{seq_offset}",
        customer_id=customer_id,
        caller_org_id="org-A",
        composite_key=("REF", "initial", "2026-05-08"),
        schema_id="evf-7-0",
        prism_package_id=None,
        submitted_at=f"2026-05-08T00:0{seq_offset}:00Z",
        prior_chain_hash=prior_chain_hash,
    )


def _seed_chain(persistence: InMemoryWitnessPersistence, customer_id: str, n: int) -> None:
    chain_id = f"evf:{customer_id}"
    prior = WITNESS_GENESIS_HASH
    for i in range(n):
        seq, prior_from_head = persistence.get_chain_head(chain_id)
        testimony = _make_testimony(
            customer_id=customer_id, seq_offset=i, prior_chain_hash=prior_from_head
        )
        record_hash = chain_hash(testimony)
        persistence.append_testimony(
            chain_id=chain_id,
            sequence_no=seq,
            testimony=testimony,
            record_chain_hash=record_hash,
        )


def _run(argv, persistence):
    out, err = io.StringIO(), io.StringIO()
    code = cli.cli_main(argv, persistence=persistence, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


# ---------------------------------------------------------------------------
# Scenarios 1–3: empty / clean chains
# ---------------------------------------------------------------------------


def test_scenario_1_empty_chain_exits_ok_with_empty_status():
    p = InMemoryWitnessPersistence()
    code, out, err = _run(["--customer-id", "ghost"], p)
    assert code == cli.EXIT_OK
    assert "EMPTY" in out
    assert err == ""


def test_scenario_2_clean_one_record_chain_exits_ok():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "cust-A", 1)
    code, out, err = _run(["--customer-id", "cust-A"], p)
    assert code == cli.EXIT_OK
    assert "OK" in out
    assert "verified_count: 1" in out
    assert err == ""


def test_scenario_3_clean_three_record_chain_exits_ok():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "cust-B", 3)
    code, out, err = _run(["--chain-id", "evf:cust-B"], p)
    assert code == cli.EXIT_OK
    assert "verified_count: 3" in out


def test_clean_chain_json_output_matches_schema():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "cust-C", 2)
    code, out, _ = _run(["--customer-id", "cust-C", "--json"], p)
    assert code == cli.EXIT_OK
    payload = json.loads(out)
    assert payload["chain_id"] == "evf:cust-C"
    assert payload["verified_count"] == 2
    assert payload["first_break_index"] is None
    assert payload["break_reason"] is None
    assert payload["since"] is None
    assert len(payload["records"]) == 2
    rec = payload["records"][0]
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
# Scenarios 4–6: break reasons
# ---------------------------------------------------------------------------


def _corrupt_prior_hash(p: InMemoryWitnessPersistence, chain_id: str, seq: int) -> None:
    """Mutate prior_chain_hash on a record (in-memory only). Triggers hash_mismatch."""
    entries = p._chains[chain_id]
    idx = next(i for i, (s, _, _) in enumerate(entries) if s == seq)
    seq_no, testimony, record_hash = entries[idx]
    fake_prior = "ff" + "0" * 62
    new_testimony = EVFSubmitTestimony(
        session_id=testimony.session_id,
        submission_id=testimony.submission_id,
        customer_id=testimony.customer_id,
        caller_org_id=testimony.caller_org_id,
        composite_key=testimony.composite_key,
        schema_id=testimony.schema_id,
        prism_package_id=testimony.prism_package_id,
        submitted_at=testimony.submitted_at,
        prior_chain_hash=fake_prior,
    )
    entries[idx] = (seq_no, new_testimony, record_hash)


def _delete_first_record(p: InMemoryWitnessPersistence, chain_id: str) -> None:
    entries = p._chains[chain_id]
    del entries[0]


def _build_sequence_gap(p: InMemoryWitnessPersistence, customer_id: str) -> None:
    """Seed a chain with seq=1 and seq=3 (skipping 2) — both link-valid.

    Triggers ``sequence_gap`` because the hash chain itself is correct
    but ``sequence_no`` is non-contiguous.
    """
    chain_id = f"evf:{customer_id}"
    t1 = _make_testimony(customer_id=customer_id, seq_offset=1)
    h1 = chain_hash(t1)
    p.append_testimony(chain_id=chain_id, sequence_no=1, testimony=t1, record_chain_hash=h1)
    t3 = _make_testimony(customer_id=customer_id, seq_offset=3, prior_chain_hash=h1)
    h3 = chain_hash(t3)
    p.append_testimony(chain_id=chain_id, sequence_no=3, testimony=t3, record_chain_hash=h3)


def _corrupt_record_hash(p: InMemoryWitnessPersistence, chain_id: str, seq: int) -> None:
    entries = p._chains[chain_id]
    idx = next(i for i, (s, _, _) in enumerate(entries) if s == seq)
    seq_no, testimony, _ = entries[idx]
    entries[idx] = (seq_no, testimony, "ee" + "0" * 62)


def test_scenario_4_hash_mismatch_break_exit_one_with_stderr():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "cust-D", 3)
    _corrupt_prior_hash(p, "evf:cust-D", seq=2)
    code, out, err = _run(["--customer-id", "cust-D"], p)
    assert code == cli.EXIT_BREAK
    assert "BROKEN at seq=2" in out
    assert "hash_mismatch" in out
    assert "CHAIN BREAK" in err
    assert "seq=2" in err
    assert "hash_mismatch" in err


def test_scenario_5_sequence_gap_break():
    p = InMemoryWitnessPersistence()
    _build_sequence_gap(p, "cust-E")
    code, out, _err = _run(["--customer-id", "cust-E"], p)
    assert code == cli.EXIT_BREAK
    assert "sequence_gap" in out


def test_deleted_first_record_surfaces_as_hash_mismatch():
    """Removing seq=1 leaves seq=2 whose prior_chain_hash != GENESIS."""
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "cust-E2", 3)
    _delete_first_record(p, "evf:cust-E2")
    code, out, _err = _run(["--customer-id", "cust-E2"], p)
    assert code == cli.EXIT_BREAK
    assert "hash_mismatch" in out


def test_scenario_6_genesis_corrupt_break():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "cust-F", 1)
    _corrupt_record_hash(p, "evf:cust-F", seq=1)
    code, out, _err = _run(["--customer-id", "cust-F"], p)
    assert code == cli.EXIT_BREAK
    assert "genesis_corrupt" in out


def test_break_json_output_omits_stderr_warning():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "cust-G", 2)
    _corrupt_prior_hash(p, "evf:cust-G", seq=2)
    code, out, err = _run(["--customer-id", "cust-G", "--json"], p)
    assert code == cli.EXIT_BREAK
    payload = json.loads(out)
    assert payload["first_break_index"] == 2
    assert payload["break_reason"] == "hash_mismatch"
    assert "CHAIN BREAK" not in err


# ---------------------------------------------------------------------------
# Scenarios 7–8: network / credential failures
# ---------------------------------------------------------------------------


class _RaisingPersistence:
    def __init__(self, exc):
        self._exc = exc

    def get_chain_records(self, chain_id, *, since=None):
        raise self._exc

    def verify_chain(self, chain_id, *, since=None):  # pragma: no cover - never reached
        raise self._exc


def test_scenario_7_network_failure_exits_three():
    p = _RaisingPersistence(requests.ConnectionError("connection refused"))
    code, _out, err = _run(["--customer-id", "x"], p)
    assert code == cli.EXIT_NETWORK
    assert "Network error" in err


def test_scenario_8_credential_failure_exits_three():
    p = _RaisingPersistence(RuntimeError("401 unauthorized"))
    code, _out, err = _run(["--customer-id", "x"], p)
    assert code == cli.EXIT_NETWORK
    assert "Verification failed" in err


# ---------------------------------------------------------------------------
# Scenarios 9–10: CLI usage errors
# ---------------------------------------------------------------------------


def test_scenario_9_mutually_exclusive_flags_exit_two():
    code, _out, _err = _run(
        ["--customer-id", "a", "--chain-id", "evf:b"], InMemoryWitnessPersistence()
    )
    assert code == cli.EXIT_USAGE


def test_scenario_10_missing_target_flag_exit_two():
    code, _out, _err = _run([], InMemoryWitnessPersistence())
    assert code == cli.EXIT_USAGE


def test_invalid_since_format_exit_two():
    code, _out, err = _run(
        ["--customer-id", "x", "--since", "not-iso"], InMemoryWitnessPersistence()
    )
    assert code == cli.EXIT_USAGE
    assert "Invalid --since" in err


# ---------------------------------------------------------------------------
# Scenario 11: --since trims records
# ---------------------------------------------------------------------------


def test_scenario_11_since_filter_trims_records():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "cust-H", 3)
    code, out, _ = _run(
        ["--customer-id", "cust-H", "--since", "2026-05-08T00:02:00Z"], p
    )
    assert code == cli.EXIT_OK
    payload_lines = [ln for ln in out.splitlines() if ln.strip().startswith("seq=")]
    assert len(payload_lines) == 1


# ---------------------------------------------------------------------------
# Scenario 13: break detection emits structured event log
# ---------------------------------------------------------------------------


def test_scenario_13_break_emits_audit_event(caplog):
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "cust-I", 2)
    _corrupt_prior_hash(p, "evf:cust-I", seq=2)
    with caplog.at_level(logging.WARNING, logger="tools.witness.verify_evf"):
        code, _out, _err = _run(["--customer-id", "cust-I"], p)
    assert code == cli.EXIT_BREAK
    matched = [r for r in caplog.records if "break_detected" in r.getMessage()]
    assert matched, "no break_detected log emitted"
    rec = matched[0]
    assert getattr(rec, "first_break_index") == 2
    assert getattr(rec, "break_reason") == "hash_mismatch"


# ---------------------------------------------------------------------------
# Persistence factory paths (--service-key + missing creds)
# ---------------------------------------------------------------------------


def test_missing_service_key_exits_usage(monkeypatch):
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    code, _out, err = _run(["--customer-id", "x"], None)
    assert code == cli.EXIT_USAGE
    assert "Missing service key" in err


def test_factory_failure_exits_network(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "k")

    def _boom(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "_build_persistence", _boom)
    code, _out, err = _run(["--customer-id", "x"], None)
    assert code == cli.EXIT_NETWORK
    assert "Failed to construct" in err


def test_real_factory_path_constructs_supabase_adapter(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "k")

    captured = {}

    class _Stub:
        def __init__(self, *, url, service_key):
            captured["url"] = url
            captured["service_key"] = service_key

        def get_chain_records(self, *_a, **_k):
            return []

        def verify_chain(self, *_a, **_k):
            from src.protocols.runtime.witness.evf_emitter import ChainVerificationResult

            return ChainVerificationResult(
                chain_id="evf:x",
                verified_count=0,
                first_break_index=None,
                break_reason=None,
            )

    monkeypatch.setattr(
        cli, "_build_persistence", lambda ns: _Stub(url=ns.supabase_url, service_key=ns.service_key)
    )
    code, out, _err = _run(["--customer-id", "x"], None)
    assert code == cli.EXIT_OK
    assert captured == {"url": "https://x.supabase.co", "service_key": "k"}
    assert "EMPTY" in out


def test_build_persistence_uses_factory(monkeypatch):
    """Direct unit on the factory wrapper — ensures ns args flow through."""
    captured = {}

    def _factory(*, url, service_key):
        captured["url"] = url
        captured["service_key"] = service_key
        return "stub"

    ns = cli._build_parser().parse_args(
        ["--customer-id", "x", "--supabase-url", "u", "--service-key", "k"]
    )
    out = cli._build_persistence(ns, factory=_factory)
    assert out == "stub"
    assert captured == {"url": "u", "service_key": "k"}


def test_main_invokes_cli_main_and_exits(monkeypatch):
    """Tiny smoke for the ``__main__`` shell — ensures import works."""
    monkeypatch.setattr(cli, "cli_main", lambda: 0)
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 0


def test_break_stderr_includes_expected_recorded_lines():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "cust-J", 3)
    _corrupt_prior_hash(p, "evf:cust-J", seq=3)
    code, _out, err = _run(["--customer-id", "cust-J"], p)
    assert code == cli.EXIT_BREAK
    assert "expected_prior=" in err
    assert "recorded_prior=" in err


def test_break_stderr_handles_genesis_corrupt_no_prior_record():
    p = InMemoryWitnessPersistence()
    _seed_chain(p, "cust-K", 1)
    _corrupt_record_hash(p, "evf:cust-K", seq=1)
    code, _out, err = _run(["--customer-id", "cust-K"], p)
    assert code == cli.EXIT_BREAK
    assert "expected_prior=" in err
