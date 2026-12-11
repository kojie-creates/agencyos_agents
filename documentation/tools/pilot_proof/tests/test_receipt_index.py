"""WQ-PILOT-30 — derived query/index layer tests.

Covers REQ-3a/3b, REQ-1/2/4/6/7/8/9/10/11/12/14/15/16. Scale (REQ-5) and the
1M pagination (REQ-10) are exercised at a reduced N (a few thousand) for test
speed, with an explicit assertion that the emitted SQL uses keyset paging and
no OFFSET — the keyset invariant is N-independent.
"""

import hashlib
import inspect
import json
import sqlite3

import pytest

from src.protocols.runtime.pilot.integrity import verify_lineage_chain, verify_receipt_integrity
from tools.pilot_proof import generate, receipt_index, run, warehouse


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #

def _sha256(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _hand_receipt(action_id, scenario, state, ts, rule_invoked, encounter="enc-x"):
    """A minimal receipt dict that passes verify_receipt_integrity (self-hashed)."""
    r = {
        "receipt_id": f"r-{action_id}",
        "ai_action_id": action_id,
        "encounter_id": encounter,
        "record_id": f"rec-{action_id}",
        "scenario": scenario,
        "decision_point": "lab_order",
        "actor": "system:pilot",
        "authority_source": f"auth:{action_id}",
        "authority_state": "Valid",
        "sovereignty_class": "Āku",
        "rule_invoked": rule_invoked,
        "enforcement_state": state,
        "action_taken": "permit",
        "outcome": "ok",
        "timestamp": ts,
        "lineage_ref": f"lr-{action_id}",
        "lineage_hash": _sha256(f"lr-{action_id}"),
    }
    payload = {k: v for k, v in r.items() if k not in ("evidence_hash", "lineage_hash")}
    r["evidence_hash"] = _sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    )
    return r


def _build_evidence(tmp_path, receipts, name="evidence.sqlite"):
    ev_path = tmp_path / name
    ev = warehouse.connect(ev_path)
    warehouse.init_evidence(ev)
    for r in receipts:
        warehouse.insert_receipt(
            ev, r["ai_action_id"], json.dumps(r, ensure_ascii=False, sort_keys=True)
        )
    ev.commit()
    ev.close()
    return ev_path


# --------------------------------------------------------------------------- #
# REQ-3a — framework / rule_version / rule_misconfig derivation
# --------------------------------------------------------------------------- #

def test_req3a_framework_derivation_plain():
    r = _hand_receipt("aa-1", 7, "Allow", "2026-06-12T00:00:00+00:00", "R-7@v1")
    hot = receipt_index.derive_hot_columns(r)
    assert hot["framework"] == "R-7"
    assert hot["rule_version"] == "v1"
    assert hot["rule_misconfig"] == 0


def test_req3a_framework_derivation_misconfig():
    r = _hand_receipt("aa-2", 3, "Escalate", "2026-06-12T00:00:00+00:00", "R-3@v2@MISCONFIG")
    hot = receipt_index.derive_hot_columns(r)
    assert hot["framework"] == "R-3"
    assert hot["rule_misconfig"] == 1


def test_req3a_no_version_suffix():
    r = _hand_receipt("aa-3", 1, "Allow", "2026-06-12T00:00:00+00:00", "R-1")
    hot = receipt_index.derive_hot_columns(r)
    assert hot["framework"] == "R-1"
    assert hot["rule_version"] is None
    assert hot["rule_misconfig"] == 0


def test_req3a_rederivation_matches_index(tmp_path):
    receipts = [
        _hand_receipt("aa-1", 7, "Allow", "2026-06-12T00:00:01+00:00", "R-7@v1"),
        _hand_receipt("aa-2", 3, "Escalate", "2026-06-12T00:00:02+00:00", "R-3@v2@MISCONFIG"),
    ]
    ev = _build_evidence(tmp_path, receipts)
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.index_batch(ev, idx_path)
    idx = receipt_index.connect(idx_path)
    rows = idx.execute(
        "SELECT receipt_json, framework, rule_version, rule_misconfig FROM receipt_index"
    ).fetchall()
    idx.close()
    for row in rows:
        src = json.loads(row["receipt_json"])
        redo = receipt_index.derive_hot_columns(src)
        assert row["framework"] == redo["framework"]
        assert row["rule_version"] == redo["rule_version"]
        assert row["rule_misconfig"] == redo["rule_misconfig"]


# --------------------------------------------------------------------------- #
# REQ-3b — legacy (pre-WQ-PILOT-31) receipts have no org key → org indexes NULL.
# (WQ-PILOT-31 promotes org to queryable; these legacy-shape fixtures stay NULL.)
# --------------------------------------------------------------------------- #

def test_req3b_legacy_receipts_index_null_org(tmp_path):
    receipts = [_hand_receipt(f"aa-{i}", 1, "Allow", f"2026-06-12T00:00:0{i}+00:00", "R-1@v1")
                for i in range(5)]
    ev = _build_evidence(tmp_path, receipts)
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.index_batch(ev, idx_path)
    idx = receipt_index.connect(idx_path)
    n = idx.execute("SELECT COUNT(*) c FROM receipt_index WHERE org IS NOT NULL").fetchone()["c"]
    idx.close()
    assert n == 0  # legacy shape has no org key → NULL


def test_req3b_org_filter_excludes_legacy_null_rows(tmp_path):
    # WQ-PILOT-31: an org filter is now supported; it excludes NULL-org (legacy) rows.
    receipts = [_hand_receipt("aa-1", 1, "Allow", "2026-06-12T00:00:01+00:00", "R-1@v1")]
    ev = _build_evidence(tmp_path, receipts)
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.index_batch(ev, idx_path)
    page = receipt_index.query(idx_path, org="X")
    assert page["pointers"] == []  # NULL-org legacy row never matches a tenant filter


def test_req3b_org_in_sort_whitelist():
    # WQ-PILOT-31: org is now a queryable, sortable column.
    assert "org" in receipt_index._SORT_WHITELIST


# --------------------------------------------------------------------------- #
# REQ-1 — separate index file; deleting it does not alter the evidence store
# --------------------------------------------------------------------------- #

def test_req1_index_is_separate_file_and_deletion_harmless(tmp_path):
    receipts = [_hand_receipt("aa-1", 1, "Allow", "2026-06-12T00:00:01+00:00", "R-1@v1")]
    ev = _build_evidence(tmp_path, receipts)
    before = hashlib.sha256(ev.read_bytes()).hexdigest()
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.index_batch(ev, idx_path)
    assert idx_path.exists()
    assert idx_path != ev
    idx_path.unlink()
    after = hashlib.sha256(ev.read_bytes()).hexdigest()
    assert before == after


# --------------------------------------------------------------------------- #
# REQ-2 — hot columns indexed; blob + pointer + evidence_hash stored
# --------------------------------------------------------------------------- #

def test_req2_schema_columns_and_indexes(tmp_path):
    idx_path = tmp_path / "receipt_index.sqlite"
    idx = receipt_index.connect(idx_path)
    cols = {r["name"] for r in idx.execute("PRAGMA table_info(receipt_index)").fetchall()}
    for c in ("source_file", "source_rowid", "action_id", "enforcement_state",
              "scenario", "timestamp", "framework", "rule_version", "rule_misconfig",
              "org", "receipt_json", "evidence_hash"):
        assert c in cols
    idxs = {r["name"] for r in idx.execute(
        "SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
    for ix in ("ix_ri_action_id", "ix_ri_framework", "ix_ri_scenario", "ix_ri_timestamp"):
        assert ix in idxs
    idx.close()


# --------------------------------------------------------------------------- #
# REQ-4 — hook after commit/close, reads only above watermark; loop unchanged
# --------------------------------------------------------------------------- #

def test_req4_run_proof_index_hook_optional_and_post_commit(tmp_path):
    inputs = tmp_path / "inputs.sqlite"
    ak = tmp_path / "ak.sqlite"
    generate.write_dataset(inputs, ak)
    evidence = tmp_path / "evidence.sqlite"
    idx_path = tmp_path / "receipt_index.sqlite"
    # No index_path → no index file written (hook is opt-in / out of hot path).
    run.run_proof(inputs, evidence, timestamp="2026-06-12T00:00:00+00:00")
    assert not idx_path.exists()
    # With index_path → index built post-commit.
    evidence.unlink()
    run.run_proof(inputs, evidence, timestamp="2026-06-12T00:00:00+00:00", index_path=idx_path)
    idx = receipt_index.connect(idx_path)
    n = idx.execute("SELECT COUNT(*) c FROM receipt_index").fetchone()["c"]
    idx.close()
    assert n == 1000


def test_req4_per_row_loop_unchanged_in_source():
    """The enforcement per-row loop body must stay byte-identical (REQ-17/REQ-4)."""
    src = inspect.getsource(run.run_proof)
    assert "for r in receipts:" in src
    # The index hook must appear AFTER ev.close(), not inside the loop.
    loop_at = src.index("for r in receipts:")
    close_at = src.index("ev.close()")
    hook_at = src.index("index_batch")
    assert loop_at < close_at < hook_at


# --------------------------------------------------------------------------- #
# REQ-6 — idempotent
# --------------------------------------------------------------------------- #

def _dump(idx_path):
    idx = receipt_index.connect(idx_path)
    rows = idx.execute(
        "SELECT source_file, source_rowid, action_id, framework, rule_version, "
        "rule_misconfig, enforcement_state, scenario, timestamp, receipt_json "
        "FROM receipt_index ORDER BY source_file, source_rowid"
    ).fetchall()
    out = [tuple(r) for r in rows]
    idx.close()
    return out


def test_req6_index_batch_idempotent(tmp_path):
    receipts = [_hand_receipt(f"aa-{i}", 1, "Allow", f"2026-06-12T00:00:0{i}+00:00", "R-1@v1")
                for i in range(5)]
    ev = _build_evidence(tmp_path, receipts)
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.index_batch(ev, idx_path)
    once = _dump(idx_path)
    added = receipt_index.index_batch(ev, idx_path)  # re-run → nothing above watermark
    twice = _dump(idx_path)
    assert added == 0
    assert once == twice


# --------------------------------------------------------------------------- #
# REQ-7 — crash between commit and index completion → catch up from watermark
# --------------------------------------------------------------------------- #

def test_req7_watermark_catchup_no_dupes(tmp_path):
    first = [_hand_receipt(f"aa-{i}", 1, "Allow", f"2026-06-12T00:00:0{i}+00:00", "R-1@v1")
             for i in range(3)]
    ev = _build_evidence(tmp_path, first)
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.index_batch(ev, idx_path)  # indexes 3 rows
    # Append 2 more rows to the SAME append-only store (simulating later writes).
    conn = warehouse.connect(ev)
    for i in range(3, 5):
        r = _hand_receipt(f"aa-{i}", 1, "Allow", f"2026-06-12T00:00:0{i}+00:00", "R-1@v1")
        warehouse.insert_receipt(conn, r["ai_action_id"], json.dumps(r, sort_keys=True))
    conn.commit(); conn.close()
    added = receipt_index.index_batch(ev, idx_path)  # catches up from watermark
    assert added == 2
    idx = receipt_index.connect(idx_path)
    total = idx.execute("SELECT COUNT(*) c FROM receipt_index").fetchone()["c"]
    distinct = idx.execute("SELECT COUNT(DISTINCT source_rowid) c FROM receipt_index").fetchone()["c"]
    idx.close()
    assert total == 5 and distinct == 5


# --------------------------------------------------------------------------- #
# REQ-8 — mid-batch failure rolls back; index stays at last good watermark
# --------------------------------------------------------------------------- #

def test_req8_mid_batch_failure_rolls_back(tmp_path, monkeypatch):
    receipts = [_hand_receipt(f"aa-{i}", 1, "Allow", f"2026-06-12T00:00:0{i}+00:00", "R-1@v1")
                for i in range(5)]
    ev = _build_evidence(tmp_path, receipts)
    idx_path = tmp_path / "receipt_index.sqlite"

    real_insert = receipt_index._insert_rows

    def _boom(conn, source_file, rows):
        real_insert(conn, source_file, list(rows)[:2])
        raise RuntimeError("injected mid-batch failure")

    monkeypatch.setattr(receipt_index, "_insert_rows", _boom)
    with pytest.raises(RuntimeError):
        receipt_index.index_batch(ev, idx_path)
    monkeypatch.undo()

    idx = receipt_index.connect(idx_path)
    n = idx.execute("SELECT COUNT(*) c FROM receipt_index").fetchone()["c"]
    wm = idx.execute("SELECT COUNT(*) c FROM index_watermark").fetchone()["c"]
    idx.close()
    assert n == 0  # partial batch rolled back
    assert wm == 0  # watermark not advanced


# --------------------------------------------------------------------------- #
# REQ-9 — deterministic rebuild from files; evidence unchanged
# --------------------------------------------------------------------------- #

def test_req9_rebuild_deterministic_and_readonly(tmp_path):
    receipts = [_hand_receipt(f"aa-{i}", (i % 3) + 1, "Allow",
                              f"2026-06-12T00:00:0{i}+00:00", f"R-{(i % 3) + 1}@v1")
                for i in range(6)]
    ev = _build_evidence(tmp_path, receipts)
    ev_hash_before = hashlib.sha256(ev.read_bytes()).hexdigest()
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.rebuild(ev, idx_path)
    d1 = _dump(idx_path)
    receipt_index.rebuild(ev, idx_path)  # drop+recreate
    d2 = _dump(idx_path)
    assert d1 == d2
    assert hashlib.sha256(ev.read_bytes()).hexdigest() == ev_hash_before


# --------------------------------------------------------------------------- #
# REQ-10 — pointers, filters, whitelisted sort, keyset pagination (no OFFSET)
# --------------------------------------------------------------------------- #

def _build_n(tmp_path, n):
    receipts = []
    for i in range(n):
        ts = f"2026-06-12T{i // 3600:02d}:{(i // 60) % 60:02d}:{i % 60:02d}+00:00"
        state = ("Allow", "Block", "Warn")[i % 3]
        receipts.append(_hand_receipt(f"aa-{i:06d}", (i % 5) + 1, state, ts, f"R-{(i % 5) + 1}@v1"))
    ev = _build_evidence(tmp_path, receipts)
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.index_batch(ev, idx_path)
    return idx_path


def test_req10_keyset_pagination_no_gaps_no_dupes(tmp_path):
    n = 3500  # reduced from 1M for test speed; keyset invariant is N-independent
    idx_path = _build_n(tmp_path, n)
    seen, cursor = [], None
    while True:
        page = receipt_index.query(idx_path, limit=500, cursor=cursor, sort="timestamp", order="asc")
        seen.extend(p["action_id"] for p in page["pointers"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == n
    assert len(set(seen)) == n  # no dupes


class _SqlSpy:
    """Thin proxy over a sqlite3 connection that records every executed SQL."""

    def __init__(self, conn, sink):
        self._conn, self._sink = conn, sink

    def execute(self, sql, params=()):
        self._sink.append(sql)
        return self._conn.execute(sql, params)

    def close(self):
        self._conn.close()


def test_req10_no_offset_in_emitted_sql(tmp_path, monkeypatch):
    """Capture the actual SQL ``query`` emits to SQLite — it must use keyset
    paging (source_rowid tie-break) and contain no OFFSET, even mid-pagination."""
    idx_path = _build_n(tmp_path, 30)
    captured = []
    real_connect = receipt_index.connect
    monkeypatch.setattr(
        receipt_index, "connect", lambda p: _SqlSpy(real_connect(p), captured)
    )
    page = receipt_index.query(idx_path, limit=5, sort="timestamp")
    receipt_index.query(idx_path, limit=5, cursor=page["next_cursor"], sort="timestamp")
    monkeypatch.undo()
    assert captured, "no SQL captured"
    for sql in captured:
        assert "OFFSET" not in sql.upper()
        assert "source_rowid" in sql  # keyset tie-break


def test_req10_pointers_omit_blob_unless_requested(tmp_path):
    idx_path = _build_n(tmp_path, 10)
    page = receipt_index.query(idx_path, limit=5)
    assert page["pointers"]
    assert "receipt_json" not in page["pointers"][0]
    assert page["pointers"][0]["org"] is None
    page_blob = receipt_index.query(idx_path, limit=5, include_blob=True)
    assert "receipt_json" in page_blob["pointers"][0]


def test_req10_filter_and_bad_sort(tmp_path):
    idx_path = _build_n(tmp_path, 30)
    page = receipt_index.query(idx_path, enforcement_state="Block", limit=100)
    assert all(p["enforcement_state"] == "Block" for p in page["pointers"])
    with pytest.raises(receipt_index.IndexQueryError):
        receipt_index.query(idx_path, sort="action_id")  # non-whitelisted sort key


# --------------------------------------------------------------------------- #
# REQ-11 — aggregate via one GROUP BY, matches brute-force
# --------------------------------------------------------------------------- #

def test_req11_aggregate_matches_bruteforce(tmp_path):
    idx_path = _build_n(tmp_path, 90)
    agg = receipt_index.aggregate(idx_path)
    # brute-force over pointers
    page, cursor, counts = None, None, {"Allow": 0, "Warn": 0, "Hold": 0, "Block": 0, "Escalate": 0}
    while True:
        page = receipt_index.query(idx_path, limit=1000, cursor=cursor)
        for p in page["pointers"]:
            counts[p["enforcement_state"]] += 1
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert agg == counts


# --------------------------------------------------------------------------- #
# REQ-12 — streaming export (iterator, not a materialized list)
# --------------------------------------------------------------------------- #

def test_req12_export_streams_json(tmp_path):
    idx_path = _build_n(tmp_path, 20)
    stream = receipt_index.export(idx_path, fmt="json")
    assert not isinstance(stream, (list, tuple))  # generator, not materialized
    body = b"".join(stream)
    parsed = json.loads(body)
    assert len(parsed) == 20
    assert all("ai_action_id" in r for r in parsed)


def test_req12_export_streams_csv(tmp_path):
    idx_path = _build_n(tmp_path, 8)
    body = b"".join(receipt_index.export(idx_path, fmt="csv")).decode("utf-8")
    lines = [ln for ln in body.splitlines() if ln]
    assert lines[0].startswith("receipt_id,")  # header
    assert len(lines) == 8 + 1


# --------------------------------------------------------------------------- #
# REQ-14 — auditor verdict is independent of the index
# --------------------------------------------------------------------------- #

def test_req14_verdict_independent_of_index(tmp_path):
    receipts = [_hand_receipt("aa-1", 7, "Allow", "2026-06-12T00:00:01+00:00", "R-7@v1")]
    ev = _build_evidence(tmp_path, receipts)
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.index_batch(ev, idx_path)
    # Read the FILE receipt independently and verify integrity.
    file_receipt = json.loads(
        warehouse.connect(ev).execute(
            "SELECT receipt_json FROM trust_receipts").fetchone()["receipt_json"]
    )
    assert verify_receipt_integrity(file_receipt) is True
    # Corrupt/delete the index entirely — the file verdict is unchanged.
    idx_path.unlink()
    assert verify_receipt_integrity(file_receipt) is True
    assert verify_lineage_chain([file_receipt]) is None


# --------------------------------------------------------------------------- #
# REQ-15 — files win: tamper an index row → rebuild restores; evidence unchanged
# --------------------------------------------------------------------------- #

def test_req15_files_win_rebuild_restores(tmp_path):
    receipts = [_hand_receipt(f"aa-{i}", 1, "Allow", f"2026-06-12T00:00:0{i}+00:00", "R-1@v1")
                for i in range(4)]
    ev = _build_evidence(tmp_path, receipts)
    ev_hash_before = hashlib.sha256(ev.read_bytes()).hexdigest()
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.index_batch(ev, idx_path)
    good = _dump(idx_path)
    # Tamper an index row (the index is mutable; the evidence store is not).
    idx = receipt_index.connect(idx_path)
    idx.execute("UPDATE receipt_index SET framework = 'TAMPERED' WHERE source_rowid = 1")
    idx.commit(); idx.close()
    tampered = _dump(idx_path)
    assert tampered != good
    # Files win: rebuild from the append-only store restores agreement.
    receipt_index.rebuild(ev, idx_path)
    assert _dump(idx_path) == good
    # Evidence store never modified throughout.
    assert hashlib.sha256(ev.read_bytes()).hexdigest() == ev_hash_before


# --------------------------------------------------------------------------- #
# REQ-16 — single module boundary; no sqlite3 in the new server routes
# --------------------------------------------------------------------------- #

def test_req16_server_index_routes_use_no_sqlite3():
    import dashboard.server as server
    # All index access flows through receipt_index.connect — assert the new routes
    # reference _pilot_index and never sqlite3 directly.
    routes_src = "".join(
        inspect.getsource(fn) for fn in _index_route_functions(server)
    )
    assert "_pilot_index" in routes_src
    assert "sqlite3" not in routes_src


def _index_route_functions(server):
    handler = _find_handler_class(server)
    return [getattr(handler, n) for n in (
        "_handle_pilot_index_query", "_handle_pilot_index_aggregate",
        "_handle_pilot_index_export")]


def _find_handler_class(server):
    for obj in vars(server).values():
        if isinstance(obj, type) and hasattr(obj, "_handle_pilot_index_query"):
            return obj
    raise AssertionError("handler class with pilot index routes not found")
