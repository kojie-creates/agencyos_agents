"""WQ-UNI-3199: Tests for the Witness chain backfill runner.

Covers the 9 §7 scenarios from the architect design plus auxiliary
unit coverage for plan/apply/verify helpers.
"""

from __future__ import annotations

import io

import pytest

from src.protocols.runtime.witness.evf_emitter import (
    InMemoryWitnessPersistence,
    WITNESS_GENESIS_HASH,
)
from tools.witness import backfill_evf as runner
from tools.witness.backfill_evf import (
    PlannedWrite,
    SourceRow,
    plan_writes,
    summarise_plan,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _row(customer_id: str, n: int, *, prefix: str = "sess") -> SourceRow:
    return SourceRow(
        session_id=f"{prefix}-{customer_id}-{n}",
        customer_id=customer_id,
        caller_org_id=None,
        composite_key=("REF", "initial", "2026-04-25"),
        schema_id="evf-7-0",
        submission_id=f"pkg-{customer_id}-{n}",
        prism_package_id=f"pkg-{customer_id}-{n}",
        submitted_at=f"2026-05-0{n}T00:00:00Z",
    )


def _run_cli(argv, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    code = runner.cli_main(argv, stdout=out, stderr=err, **kwargs)
    return code, out.getvalue(), err.getvalue()


# ---------------------------------------------------------------------------
# Scenario 1: dry-run, empty source
# ---------------------------------------------------------------------------


def test_scenario_1_dry_run_empty_source():
    def _enum(**_kw):
        return []
    code, out, _ = _run_cli(
        ["--dry-run", "--supabase-url", "http://x", "--service-key", "k"],
        enumerate_fn=_enum,
    )
    assert code == runner.EXIT_OK
    assert "0 rows planned" in out


# ---------------------------------------------------------------------------
# Scenario 2: dry-run, 3 rows for one customer
# ---------------------------------------------------------------------------


def test_scenario_2_dry_run_three_rows_one_customer():
    rows = [_row("cust-A", i) for i in (1, 2, 3)]

    def _enum(**_kw):
        return rows
    code, out, _ = _run_cli(
        ["--dry-run", "--supabase-url", "http://x", "--service-key", "k"],
        enumerate_fn=_enum,
    )
    assert code == runner.EXIT_OK
    assert "3 rows planned across 1 chain" in out
    assert "evf:cust-A: 3 record" in out


# ---------------------------------------------------------------------------
# Scenario 3: apply, 3 rows one customer (mocked)
# ---------------------------------------------------------------------------


def test_scenario_3_apply_three_rows_one_customer_writes_and_verifies():
    rows = [_row("cust-B", i) for i in (1, 2, 3)]
    mem = InMemoryWitnessPersistence()

    def _enum(**_kw):
        return rows

    def _wipe(**_kw):
        # Simulate live wipe — InMemoryWitnessPersistence has no
        # cluster table, just clear its dict.
        mem._chains.clear()
        return 0

    code, out, err = _run_cli(
        ["--apply", "--audit-freeze-confirmed", "--supabase-url", "http://x", "--service-key", "k"],
        enumerate_fn=_enum,
        persistence=mem,
        wipe_fn=_wipe,
    )
    assert code == runner.EXIT_OK, err
    assert "3 row(s) inserted" in out
    assert "OK (3 records)" in out
    res = mem.verify_chain("evf:cust-B")
    assert res.verified_count == 3 and res.first_break_index is None


# ---------------------------------------------------------------------------
# Scenario 4: apply, multiple customers → independent chains
# ---------------------------------------------------------------------------


def test_scenario_4_apply_multiple_customers_independent_chains():
    rows = [_row("cust-X", 1), _row("cust-Y", 1), _row("cust-X", 2)]
    mem = InMemoryWitnessPersistence()

    code, _out, _err = _run_cli(
        ["--apply", "--audit-freeze-confirmed", "--supabase-url", "http://x", "--service-key", "k"],
        enumerate_fn=lambda **_kw: rows,
        persistence=mem,
        wipe_fn=lambda **_kw: 0,
    )
    assert code == runner.EXIT_OK
    rx = mem.verify_chain("evf:cust-X")
    ry = mem.verify_chain("evf:cust-Y")
    assert rx.verified_count == 2 and ry.verified_count == 1


# ---------------------------------------------------------------------------
# Scenario 5: source row with NULL customer_id is skipped at enum layer
# ---------------------------------------------------------------------------


def test_scenario_5_null_customer_id_filtered_at_source_layer():
    """The runner depends on enumerate_source_rows to filter NULL
    customer_id rows. Verify the filter logic via direct unit test."""
    from tools.witness.backfill_evf import enumerate_source_rows
    from unittest.mock import patch

    def _fake_get(url, **kwargs):
        class R:
            status_code = 200
            def raise_for_status(self): pass
        if "evf_prism_pipeline_jobs" in url:
            R.json = lambda self=None: [
                {"session_id": "abcd1234567890abcdef1234567890ab", "package_id": "pkg-1",
                 "completed_at": "2026-05-01T00:00:00+00:00"},
                {"session_id": "no-such-session", "package_id": "pkg-orphan",
                 "completed_at": "2026-05-01T00:00:00+00:00"},
            ]
        else:
            R.json = lambda self=None: [
                {"id": "abcd1234-5678-90ab-cdef-1234567890ab", "customer_id": None,
                 "assessment_type": "initial", "session_reference": None,
                 "date_of_intake": "2026-04-25", "assessed_at": "2026-04-25T00:00:00+00:00"},
            ]
        return R()
    with patch("tools.witness.backfill_evf.requests") as mock_req:
        mock_req.get = _fake_get
        rows = enumerate_source_rows(url="http://x", service_key="k", cutoff_iso="2026-05-08T00:00:00Z")
    assert rows == []  # NULL customer + orphan both excluded


# ---------------------------------------------------------------------------
# Scenario 6: apply hits unique-constraint conflict → abort
# ---------------------------------------------------------------------------


def test_scenario_6_apply_hits_conflict_aborts_with_message():
    rows = [_row("cust-Z", 1)]

    def _failing_apply(_persistence, _writes):
        import requests as _r
        raise _r.HTTPError("409 conflict on (chain_id, sequence_no)")

    code, _out, err = _run_cli(
        ["--apply", "--audit-freeze-confirmed", "--supabase-url", "http://x", "--service-key", "k"],
        enumerate_fn=lambda **_kw: rows,
        persistence=InMemoryWitnessPersistence(),
        wipe_fn=lambda **_kw: 0,
        apply_fn=_failing_apply,
    )
    assert code == runner.EXIT_FAILED
    assert "Apply failed" in err


# ---------------------------------------------------------------------------
# Scenario 7: post-apply verify_chain returns break → abort
# ---------------------------------------------------------------------------


def test_scenario_7_post_apply_verify_break_aborts():
    rows = [_row("cust-V", 1)]

    def _broken_verify(_persistence, _chain_ids):
        return {"evf:cust-V": "BROKEN seq=1 reason=hash_mismatch"}

    code, out, err = _run_cli(
        ["--apply", "--audit-freeze-confirmed", "--supabase-url", "http://x", "--service-key", "k"],
        enumerate_fn=lambda **_kw: rows,
        persistence=InMemoryWitnessPersistence(),
        wipe_fn=lambda **_kw: 0,
        verify_fn=_broken_verify,
    )
    assert code == runner.EXIT_FAILED
    assert "BROKEN" in out
    assert "Verification failed" in err


# ---------------------------------------------------------------------------
# Scenario 8: idempotency — same source rows produce identical chain_hashes
# ---------------------------------------------------------------------------


def test_scenario_8_plan_writes_is_deterministic():
    rows = [_row("cust-I", i) for i in (1, 2, 3)]
    plan_a = plan_writes(rows)
    plan_b = plan_writes(rows)
    assert [w.record_chain_hash for w in plan_a] == [w.record_chain_hash for w in plan_b]
    assert plan_a[0].testimony.prior_chain_hash == WITNESS_GENESIS_HASH
    assert plan_a[1].testimony.prior_chain_hash == plan_a[0].record_chain_hash


# ---------------------------------------------------------------------------
# Scenario 9: --apply without --audit-freeze-confirmed refuses
# ---------------------------------------------------------------------------


def test_scenario_9_apply_without_freeze_confirmed_refuses():
    code, _out, err = _run_cli(
        ["--apply", "--supabase-url", "http://x", "--service-key", "k"],
    )
    assert code == runner.EXIT_REFUSED
    assert "audit-freeze-confirmed" in err


# ---------------------------------------------------------------------------
# Auxiliary: usage errors + missing creds
# ---------------------------------------------------------------------------


def test_mutually_exclusive_modes_required():
    code, _out, _err = _run_cli([])
    assert code == runner.EXIT_USAGE


def test_missing_credentials_exits_usage(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    code, _out, err = _run_cli(["--dry-run"])
    assert code == runner.EXIT_USAGE
    assert "Missing Supabase credentials" in err


def test_enumeration_network_failure_exits_failed():
    import requests as _r

    def _enum(**_kw):
        raise _r.ConnectionError("connection refused")
    code, _out, err = _run_cli(
        ["--dry-run", "--supabase-url", "http://x", "--service-key", "k"],
        enumerate_fn=_enum,
    )
    assert code == runner.EXIT_FAILED
    assert "enumeration failed" in err.lower()


def test_enumeration_unexpected_schema_exits_failed():
    def _enum(**_kw):
        raise KeyError("missing column 'submitted_at'")
    code, _out, err = _run_cli(
        ["--dry-run", "--supabase-url", "http://x", "--service-key", "k"],
        enumerate_fn=_enum,
    )
    assert code == runner.EXIT_FAILED
    assert "schema unexpected" in err.lower()


def test_summarise_plan_handles_empty():
    assert summarise_plan([]) == "0 rows planned"


def test_main_invokes_cli_main_and_exits(monkeypatch):
    monkeypatch.setattr(runner, "cli_main", lambda: 0)
    with pytest.raises(SystemExit) as exc:
        runner.main()
    assert exc.value.code == 0


def test_apply_writes_calls_append_for_each_planned_row():
    """Direct unit on apply_writes — ensures default apply path
    invokes persistence.append_testimony per planned row."""
    from tools.witness.backfill_evf import apply_writes
    rows = [_row("cust-AP", i) for i in (1, 2)]
    plan = plan_writes(rows)
    mem = InMemoryWitnessPersistence()
    apply_writes(mem, plan)
    assert mem.verify_chain("evf:cust-AP").verified_count == 2


def test_verify_chains_default_path_returns_ok_for_clean_chain():
    from tools.witness.backfill_evf import verify_chains
    rows = [_row("cust-VC", i) for i in (1, 2)]
    plan = plan_writes(rows)
    mem = InMemoryWitnessPersistence()
    for w in plan:
        mem.append_testimony(
            chain_id=w.chain_id, sequence_no=w.sequence_no,
            testimony=w.testimony, record_chain_hash=w.record_chain_hash,
        )
    out = verify_chains(mem, ["evf:cust-VC"])
    assert out["evf:cust-VC"].startswith("OK (")


def test_admin_wipe_all_calls_rpc_endpoint():
    """Direct unit on admin_wipe_all — confirms RPC URL + payload shape."""
    from unittest.mock import patch, MagicMock
    from tools.witness.backfill_evf import admin_wipe_all
    captured = {}

    def _fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        r = MagicMock()
        r.json.return_value = 7
        r.raise_for_status = MagicMock()
        return r

    with patch("tools.witness.backfill_evf.requests") as mock_req:
        mock_req.post = _fake_post
        out = admin_wipe_all(url="http://h.supabase.co", service_key="k")
    assert out == 7
    assert captured["url"].endswith("/rest/v1/rpc/witness_evf_admin_wipe")
    assert captured["json"] == {"p_chain_id": None}


def test_enumerate_source_rows_happy_path_normalises_uuids():
    """Compact session_id from jobs joins to dashed UUID in evf_sessions."""
    from unittest.mock import patch
    from tools.witness.backfill_evf import enumerate_source_rows

    def _fake_get(url, **_kw):
        class R:
            status_code = 200
            def raise_for_status(self): pass
        if "evf_prism_pipeline_jobs" in url:
            R.json = lambda self=None: [{
                "session_id": "abcd12345678401190abcdef12345678",
                "package_id": "pkg-1",
                "completed_at": "2026-05-01 00:00:00+00:00",
            }]
        else:
            R.json = lambda self=None: [{
                "id": "abcd1234-5678-4011-90ab-cdef12345678",
                "customer_id": "cust-LIVE",
                "assessment_type": "initial",
                "session_reference": "REF-LIVE",
                "date_of_intake": "2026-04-25",
                "assessed_at": "2026-04-25T00:00:00+00:00",
            }]
        return R()
    with patch("tools.witness.backfill_evf.requests") as mock_req:
        mock_req.get = _fake_get
        rows = enumerate_source_rows(
            url="http://x", service_key="k",
            cutoff_iso="2026-05-08T00:00:00Z",
        )
    assert len(rows) == 1
    r = rows[0]
    assert r.customer_id == "cust-LIVE"
    assert r.session_id == "abcd1234-5678-4011-90ab-cdef12345678"
    assert r.composite_key == ("REF-LIVE", "initial", "2026-04-25")
    assert r.submitted_at.endswith("Z")


def test_verify_chains_returns_broken_message_on_break():
    """Covers the BROKEN branch of verify_chains (line 277)."""
    from tools.witness.backfill_evf import verify_chains
    from src.protocols.runtime.witness.evf_emitter import EVFSubmitTestimony, chain_hash

    mem = InMemoryWitnessPersistence()
    chain_id = "evf:cust-broken"
    t1 = EVFSubmitTestimony(
        session_id="s1", submission_id="sub1", customer_id="cust-broken",
        caller_org_id=None, composite_key=("R", "i", "d"),
        schema_id="evf-7-0", prism_package_id=None,
        submitted_at="2026-05-01T00:00:00Z", prior_chain_hash=WITNESS_GENESIS_HASH,
    )
    mem.append_testimony(chain_id=chain_id, sequence_no=1, testimony=t1, record_chain_hash=chain_hash(t1))
    # Corrupt the in-memory record's prior_chain_hash to force a break
    seq, t, h = mem._chains[chain_id][0]
    bad = EVFSubmitTestimony(**{**t.__dict__, "prior_chain_hash": "ff" * 32})
    mem._chains[chain_id][0] = (seq, bad, h)
    out = verify_chains(mem, [chain_id])
    assert out[chain_id].startswith("BROKEN")


def test_apply_path_default_persistence_factory(monkeypatch):
    """Covers line 375 — runner constructs SupabaseWitnessPersistence
    when no persistence is injected. We monkeypatch the class so no
    real network call happens."""
    constructed = {}

    class _Stub:
        def __init__(self, *, url, service_key, table):
            constructed["url"] = url
            constructed["service_key"] = service_key
            constructed["table"] = table

        def append_testimony(self, **_kw):
            pass

        def verify_chain(self, chain_id, **_kw):
            from src.protocols.runtime.witness.evf_emitter import ChainVerificationResult
            return ChainVerificationResult(
                chain_id=chain_id, verified_count=1,
                first_break_index=None, break_reason=None,
            )
    monkeypatch.setattr(runner, "SupabaseWitnessPersistence", _Stub)
    rows = [_row("cust-FAC", 1)]
    code, _out, _err = _run_cli(
        ["--apply", "--audit-freeze-confirmed", "--supabase-url", "http://x", "--service-key", "k"],
        enumerate_fn=lambda **_kw: rows,
        wipe_fn=lambda **_kw: 0,
    )
    assert code == runner.EXIT_OK
    assert constructed == {"url": "http://x", "service_key": "k", "table": "witness_evf"}


def test_apply_wipe_failure_exits_failed():
    """Covers lines 384-386 — wipe_fn raise → exit FAILED."""
    rows = [_row("cust-W", 1)]

    def _failing_wipe(**_kw):
        raise RuntimeError("rpc 500")

    code, _out, err = _run_cli(
        ["--apply", "--audit-freeze-confirmed", "--supabase-url", "http://x", "--service-key", "k"],
        enumerate_fn=lambda **_kw: rows,
        persistence=InMemoryWitnessPersistence(),
        wipe_fn=_failing_wipe,
    )
    assert code == runner.EXIT_FAILED
    assert "Wipe failed" in err


def test_enumerate_source_rows_completed_at_already_iso_z():
    """Covers branch 145→147 when completed_at already ends with Z (no +00:00)."""
    from unittest.mock import patch
    from tools.witness.backfill_evf import enumerate_source_rows

    def _fake_get(url, **_kw):
        class R:
            status_code = 200
            def raise_for_status(self): pass
        if "evf_prism_pipeline_jobs" in url:
            R.json = lambda self=None: [{
                "session_id": "ccccdddd11114011aaaabbbb22223333",
                "package_id": "p-iso",
                "completed_at": "2026-05-01T00:00:00Z",
            }]
        else:
            R.json = lambda self=None: [{
                "id": "ccccdddd-1111-4011-aaaa-bbbb22223333",
                "customer_id": "cust-ISO",
                "assessment_type": "initial",
                "session_reference": "REF",
                "date_of_intake": "2026-04-25",
                "assessed_at": "2026-04-25T00:00:00Z",
            }]
        return R()
    with patch("tools.witness.backfill_evf.requests") as mock_req:
        mock_req.get = _fake_get
        rows = enumerate_source_rows(
            url="http://x", service_key="k",
            cutoff_iso="2026-05-08T00:00:00Z",
        )
    assert len(rows) == 1
    assert rows[0].submitted_at == "2026-05-01T00:00:00Z"


def test_enumerate_source_rows_customer_id_filter():
    """When --customer-id is supplied, non-matching rows are excluded."""
    from unittest.mock import patch
    from tools.witness.backfill_evf import enumerate_source_rows

    def _fake_get(url, **_kw):
        class R:
            status_code = 200
            def raise_for_status(self): pass
        if "evf_prism_pipeline_jobs" in url:
            R.json = lambda self=None: [
                {"session_id": "aaaaaaaa11114011aaaaaaaaaaaaaaaa", "package_id": "p1",
                 "completed_at": "2026-05-01T00:00:00+00:00"},
                {"session_id": "bbbbbbbb22224011bbbbbbbbbbbbbbbb", "package_id": "p2",
                 "completed_at": "2026-05-01T00:00:00+00:00"},
            ]
        else:
            R.json = lambda self=None: [
                {"id": "aaaaaaaa-1111-4011-aaaa-aaaaaaaaaaaa", "customer_id": "cust-A",
                 "assessment_type": "initial", "session_reference": None,
                 "date_of_intake": "2026-04-25", "assessed_at": "2026-04-25T00:00:00+00:00"},
                {"id": "bbbbbbbb-2222-4011-bbbb-bbbbbbbbbbbb", "customer_id": "cust-B",
                 "assessment_type": "initial", "session_reference": None,
                 "date_of_intake": "2026-04-25", "assessed_at": "2026-04-25T00:00:00+00:00"},
            ]
        return R()
    with patch("tools.witness.backfill_evf.requests") as mock_req:
        mock_req.get = _fake_get
        rows = enumerate_source_rows(
            url="http://x", service_key="k",
            cutoff_iso="2026-05-08T00:00:00Z",
            customer_id="cust-A",
        )
    assert [r.customer_id for r in rows] == ["cust-A"]
