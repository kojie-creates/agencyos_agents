"""WQ-PILOT-31 — multi-tenant ``org`` plumbing tests (REQ-1..REQ-10).

Threads ``org`` generation → input contract → receipt → warehouse → index and
promotes the WQ-PILOT-30 reserved-null ``org`` column to a real queryable column.

The highest-risk requirement is REQ-1: adding ``org`` to the canonical field set
changes ``evidence_hash`` for NEW receipts but MUST NOT break OLD (pre-org)
receipts. The hash is computed over keys *present* in the dict, so a legacy
receipt JSON with no ``org`` key hashes byte-identically to what was stored.
"""

import hashlib
import json
import sqlite3

import pytest

from src.protocols.runtime.pilot.contract import parse_input_row
from src.protocols.runtime.pilot.integrity import verify_receipt_integrity
from src.protocols.runtime.pilot.receipt import (
    CANONICAL_FIELD_ORDER,
    PilotEnforcementState,
    build_pilot_receipt,
)
from tools.pilot_proof import generate, receipt_index, warehouse


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #

def _sha256(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _legacy_receipt(action_id="aa-old", state="Allow", ts="2026-06-01T00:00:00+00:00",
                    rule="R-1@v1", encounter="enc-old"):
    """A pre-WQ-PILOT-31 §11 receipt dict — NO ``org`` key — that self-hashes.

    Faithfully represents a receipt persisted before this change: it carries the
    pre-org key set and an ``evidence_hash`` computed over exactly those keys.
    """
    r = {
        "receipt_id": f"r-{action_id}",
        "ai_action_id": action_id,
        "encounter_id": encounter,
        "record_id": f"rec-{action_id}",
        "scenario": 1,
        "decision_point": "lab_order",
        "actor": "system:pilot",
        "authority_source": f"auth:{action_id}",
        "authority_state": "Valid",
        "sovereignty_class": "Āku",
        "rule_invoked": rule,
        "enforcement_state": state,
        "action_taken": "permitted",
        "outcome": "proceeded",
        "timestamp": ts,
        "lineage_ref": f"lr-{action_id}",
        "lineage_hash": _sha256(f"lr-{action_id}"),
    }
    payload = {k: v for k, v in r.items() if k not in ("evidence_hash", "lineage_hash")}
    r["evidence_hash"] = _sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    )
    return r


def _new_receipt(org="org-A", action_id="aa-new", state=PilotEnforcementState.ALLOW,
                 ts="2026-06-13T00:00:00+00:00"):
    """A WQ-PILOT-31 receipt built through the real builder, carrying ``org``."""
    return build_pilot_receipt(
        enforcement_state=state,
        receipt_id=f"r-{action_id}",
        ai_action_id=action_id,
        encounter_id="enc-new",
        record_id=f"rec-{action_id}",
        scenario=1,
        decision_point="lab_order",
        actor="system:pilot",
        org=org,
        authority_source=f"auth:{action_id}",
        authority_state="Valid",
        sovereignty_class="Āku",
        rule_invoked="R-1@v1",
        timestamp=ts,
    )


def _store_with(tmp_path, receipt_dicts, name="evidence.sqlite"):
    """Write the given receipt dicts into a ``trust_receipts`` store (append-only)."""
    path = tmp_path / name
    conn = warehouse.connect(path)
    warehouse.init_evidence(conn)
    for r in receipt_dicts:
        warehouse.insert_receipt(conn, r["ai_action_id"], json.dumps(r))
    conn.commit()
    conn.close()
    return path


# --------------------------------------------------------------------------- #
# REQ-1 — back-compat hash (HIGHEST RISK): old receipts (no org) still verify.
# --------------------------------------------------------------------------- #

def test_req1_legacy_receipt_without_org_still_verifies():
    legacy = _legacy_receipt()
    assert "org" not in legacy  # genuinely pre-org shape
    # The whole point: adding org to the canonical set did NOT invalidate this.
    assert verify_receipt_integrity(legacy) is True


def test_req1_legacy_verify_is_present_key_only():
    # Independent path: recompute exactly as integrity does, confirm no None-fill
    # of the absent org key. A schema-enumerating hash would have broken here.
    legacy = _legacy_receipt(action_id="aa-old2")
    payload = {k: v for k, v in legacy.items()
               if k not in ("evidence_hash", "lineage_hash")}
    assert "org" not in payload
    recomputed = _sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    )
    assert recomputed == legacy["evidence_hash"]


# --------------------------------------------------------------------------- #
# REQ-2 — new-receipt hash self-consistency + tamper-evidence on org.
# --------------------------------------------------------------------------- #

def test_req2_new_receipt_carries_org_and_verifies():
    r = _new_receipt(org="org-A").to_dict()
    assert r["org"] == "org-A"
    assert "org" in CANONICAL_FIELD_ORDER
    assert verify_receipt_integrity(r) is True


def test_req2_tampering_org_flips_integrity_false():
    r = _new_receipt(org="org-A").to_dict()
    tampered = dict(r, org="org-EVIL")
    assert verify_receipt_integrity(tampered) is False


def test_req2_different_org_changes_evidence_hash():
    a = _new_receipt(org="org-A").evidence_hash
    b = _new_receipt(org="org-B").evidence_hash
    assert a != b  # org is inside the hashed payload


# --------------------------------------------------------------------------- #
# REQ-3 — org is a required input field (fail-loud).
# --------------------------------------------------------------------------- #

def _input_row(**over):
    d = dict(
        ai_action_id="aa-1", encounter_id="enc-1", record_id="rec-1", scenario=1,
        sovereignty_class="Āku", authority_state="Valid", authority_source="auth:rec-1",
        actor="system:bot", org="org-A", decision_point="lab_order", rule_invoked="R-5@v1",
    )
    d.update(over)
    return d


def test_req3_missing_org_raises():
    d = _input_row()
    del d["org"]
    with pytest.raises(ValueError, match="missing required input field: org"):
        parse_input_row(d)


def test_req3_empty_org_raises():
    with pytest.raises(ValueError, match="missing required input field: org"):
        parse_input_row(_input_row(org=""))


def test_req3_org_round_trips_to_typed_row():
    parsed = parse_input_row(_input_row(org="org-C"))
    assert parsed.org == "org-C"


def test_req3_unknown_key_still_raises():
    with pytest.raises(ValueError, match="unknown input-contract keys"):
        parse_input_row(_input_row(surprise="x"))


# --------------------------------------------------------------------------- #
# REQ-4 — generation: multi-org, per-encounter stable, deterministic.
# --------------------------------------------------------------------------- #

def test_req4_generation_spans_multiple_orgs():
    orgs = {rec["row"]["org"] for rec in generate.generate_rows()}
    assert len(orgs) >= 2
    assert orgs <= set(generate._ORG_POOL)


def test_req4_org_stable_within_encounter():
    by_encounter = {}
    for rec in generate.generate_rows():
        row = rec["row"]
        by_encounter.setdefault(row["encounter_id"], set()).add(row["org"])
    # Every encounter maps to exactly one org — a lineage chain never mixes tenants.
    mixed = {e: orgs for e, orgs in by_encounter.items() if len(orgs) != 1}
    assert mixed == {}, f"encounters with >1 org: {list(mixed)[:5]}"


def test_req4_org_assignment_is_deterministic():
    first = [rec["row"]["org"] for rec in generate.generate_rows()]
    second = [rec["row"]["org"] for rec in generate.generate_rows()]
    assert first == second


def test_req4_org_is_pure_function_of_encounter():
    # Same encounter id → same org, independent of which row asked.
    assert generate._org_for_encounter("enc-1-0") == generate._org_for_encounter("enc-1-0")


# --------------------------------------------------------------------------- #
# REQ-5 — index projection for BOTH shapes (value for new, None for legacy).
# --------------------------------------------------------------------------- #

def test_req5_derive_hot_columns_new_receipt_carries_org():
    hot = receipt_index.derive_hot_columns(_new_receipt(org="org-A").to_dict())
    assert hot["org"] == "org-A"


def test_req5_derive_hot_columns_legacy_receipt_org_none():
    hot = receipt_index.derive_hot_columns(_legacy_receipt())
    assert hot["org"] is None


def test_req5_rebuild_over_mixed_store_populates_both(tmp_path):
    store = _store_with(tmp_path, [
        _legacy_receipt(action_id="aa-old"),
        _new_receipt(org="org-A", action_id="aa-new").to_dict(),
    ])
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.rebuild(store, idx_path)
    idx = receipt_index.connect(idx_path)
    rows = {r["action_id"]: r["org"]
            for r in idx.execute("SELECT action_id, org FROM receipt_index").fetchall()}
    idx.close()
    assert rows["aa-new"] == "org-A"
    assert rows["aa-old"] is None


# --------------------------------------------------------------------------- #
# REQ-6 — org-scoped query isolation + org sort.
# --------------------------------------------------------------------------- #

def _mixed_index(tmp_path):
    store = _store_with(tmp_path, [
        _legacy_receipt(action_id="aa-old", ts="2026-06-01T00:00:00+00:00"),
        _new_receipt(org="org-A", action_id="aa-a1", ts="2026-06-13T00:00:01+00:00").to_dict(),
        _new_receipt(org="org-A", action_id="aa-a2", ts="2026-06-13T00:00:02+00:00").to_dict(),
        _new_receipt(org="org-B", action_id="aa-b1", ts="2026-06-13T00:00:03+00:00").to_dict(),
    ])
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.rebuild(store, idx_path)
    return idx_path


def test_req6_org_filter_returns_only_that_tenant(tmp_path):
    idx_path = _mixed_index(tmp_path)
    page = receipt_index.query(idx_path, org="org-A", limit=100)
    ids = {p["action_id"] for p in page["pointers"]}
    assert ids == {"aa-a1", "aa-a2"}


def test_req6_org_filter_excludes_legacy_null_rows(tmp_path):
    idx_path = _mixed_index(tmp_path)
    page = receipt_index.query(idx_path, org="org-A", limit=100)
    assert all(p["org"] == "org-A" for p in page["pointers"])
    assert "aa-old" not in {p["action_id"] for p in page["pointers"]}


def test_req6_unfiltered_query_returns_both_shapes(tmp_path):
    idx_path = _mixed_index(tmp_path)
    page = receipt_index.query(idx_path, limit=100)
    ids = {p["action_id"] for p in page["pointers"]}
    assert ids == {"aa-old", "aa-a1", "aa-a2", "aa-b1"}


def test_req6_org_is_a_valid_sort_key(tmp_path):
    idx_path = _mixed_index(tmp_path)
    page = receipt_index.query(idx_path, sort="org", limit=100)
    orgs = [p["org"] for p in page["pointers"]]
    # NULL (legacy) sorts first in ASC, then org-A, org-A, org-B (non-decreasing).
    non_null = [o for o in orgs if o is not None]
    assert non_null == sorted(non_null)


def test_req6_out_of_whitelist_sort_still_raises(tmp_path):
    idx_path = _mixed_index(tmp_path)
    with pytest.raises(receipt_index.IndexQueryError):
        receipt_index.query(idx_path, sort="record_id")


# --------------------------------------------------------------------------- #
# REQ-7 — aggregate scoped by org + aggregate_by_org.
# --------------------------------------------------------------------------- #

def test_req7_aggregate_scoped_to_one_tenant(tmp_path):
    idx_path = _mixed_index(tmp_path)
    counts = receipt_index.aggregate(idx_path, org="org-A")
    assert counts["Allow"] == 2          # aa-a1, aa-a2
    assert sum(counts.values()) == 2     # legacy + org-B excluded


def test_req7_aggregate_by_org_breaks_down_per_tenant(tmp_path):
    idx_path = _mixed_index(tmp_path)
    by_org = receipt_index.aggregate_by_org(idx_path)
    assert by_org["org-A"]["Allow"] == 2
    assert by_org["org-B"]["Allow"] == 1


def test_req7_aggregate_by_org_legacy_rows_in_distinct_bucket(tmp_path):
    idx_path = _mixed_index(tmp_path)
    by_org = receipt_index.aggregate_by_org(idx_path)
    # legacy NULL-org rows are NOT folded into any real tenant.
    assert "(unassigned)" in by_org
    assert by_org["(unassigned)"]["Allow"] == 1
    assert "org-A" in by_org and "org-B" in by_org


# --------------------------------------------------------------------------- #
# REQ-8 — export isolation (no cross-tenant blob leak).
# --------------------------------------------------------------------------- #

def test_req8_export_streams_only_target_tenant_blob(tmp_path):
    idx_path = _mixed_index(tmp_path)
    blob = b"".join(receipt_index.export(idx_path, fmt="json", org="org-A"))
    data = json.loads(blob.decode("utf-8"))
    ids = {d["ai_action_id"] for d in data}
    assert ids == {"aa-a1", "aa-a2"}
    # No other tenant's bytes appear in the stream.
    assert b"aa-b1" not in blob and b"aa-old" not in blob


# --------------------------------------------------------------------------- #
# REQ-9 — composite index ix_ri_org_state_ts present after connect.
# --------------------------------------------------------------------------- #

def test_req9_composite_index_exists(tmp_path):
    idx = receipt_index.connect(tmp_path / "receipt_index.sqlite")
    names = {r["name"] for r in idx.execute(
        "SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
    idx.close()
    assert "ix_ri_org_state_ts" in names


def test_req9_org_state_ts_query_plan_uses_an_index(tmp_path):
    idx_path = _mixed_index(tmp_path)
    idx = receipt_index.connect(idx_path)
    plan = idx.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM receipt_index "
        "WHERE org = ? AND enforcement_state = ? ORDER BY timestamp",
        ("org-A", "Allow"),
    ).fetchall()
    idx.close()
    detail = " ".join(str(r["detail"]) for r in plan)
    assert "USING INDEX" in detail.upper()


# --------------------------------------------------------------------------- #
# REQ-10 — no evidence mutation: the append-only store is byte-frozen.
# --------------------------------------------------------------------------- #

def test_req10_rebuild_does_not_mutate_evidence_store(tmp_path):
    store = _store_with(tmp_path, [
        _legacy_receipt(action_id="aa-old"),
        _new_receipt(org="org-A", action_id="aa-new").to_dict(),
    ])
    before = store.read_bytes()
    idx_path = tmp_path / "receipt_index.sqlite"
    receipt_index.rebuild(store, idx_path)
    receipt_index.index_batch(store, tmp_path / "ix2.sqlite")
    after = store.read_bytes()
    assert before == after  # the evidence file is never written by the index layer


def test_req10_legacy_receipt_json_byte_identical_after_index(tmp_path):
    legacy = _legacy_receipt(action_id="aa-old")
    stored_json = json.dumps(legacy)
    store = _store_with(tmp_path, [legacy])
    receipt_index.rebuild(store, tmp_path / "receipt_index.sqlite")
    ev = warehouse.connect(store)
    row = ev.execute(
        "SELECT receipt_json FROM trust_receipts WHERE ai_action_id = ?", ("aa-old",)
    ).fetchone()
    ev.close()
    # The persisted legacy bytes are unchanged — no org injected, no re-serialization.
    assert row["receipt_json"] == stored_json
    assert "org" not in json.loads(row["receipt_json"])
    assert verify_receipt_integrity(json.loads(row["receipt_json"])) is True
