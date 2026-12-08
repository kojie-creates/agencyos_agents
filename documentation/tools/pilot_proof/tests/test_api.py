import csv
import io
import json
from pathlib import Path

from tools.pilot_proof import api, warehouse


def test_run_builtin_graded(tmp_path):
    res = api.run_builtin(tmp_path)
    assert res["mode"] == "built_in"
    assert res["graded"] is True
    assert res["scorecard"]["total"] == 1000
    assert res["scorecard"]["accuracy"] == 1.0
    assert set(res["states"]) == {"Allow", "Warn", "Hold", "Block", "Escalate"}
    assert res["evidence_counts"]["receipts"] == 1000
    assert res["evidence_counts"]["lineage_ok"] is True
    assert res["evidence_counts"]["integrity_ok"] is True
    # stratified: up to 2 per scenario, spanning all 10 scenarios (not all scen 1)
    sample = res["receipts_sample"]
    assert len(sample) == 20
    assert {r["scenario"] for r in sample} == set(range(1, 11))
    assert res["independence"]["independent_generation"] is False
    assert [s["name"] for s in res["stages"]] == ["generate", "enforce", "verify", "score"]


def test_receipts_for_scenario(tmp_path):
    api.run_builtin(tmp_path)
    evidence = tmp_path / "evidence.sqlite"
    page = api.receipts_for_scenario(evidence, 7)
    assert page["receipts"], "expected receipts for scenario 7"
    assert all(r["scenario"] == 7 for r in page["receipts"])
    assert len(page["receipts"]) <= 50
    assert page["total"] >= len(page["receipts"])
    assert page["offset"] == 0 and page["limit"] == 50
    # unknown evidence path → empty page, not error
    empty = api.receipts_for_scenario(tmp_path / "nope.sqlite", 3)
    assert empty["receipts"] == [] and empty["total"] == 0


def test_receipts_for_scenario_pagination(tmp_path):
    api.run_builtin(tmp_path)
    evidence = tmp_path / "evidence.sqlite"
    p0 = api.receipts_for_scenario(evidence, 1, limit=10, offset=0)
    p1 = api.receipts_for_scenario(evidence, 1, limit=10, offset=10)
    assert p0["total"] == p1["total"]
    assert len(p0["receipts"]) == 10
    # disjoint pages
    ids0 = {r["ai_action_id"] for r in p0["receipts"]}
    ids1 = {r["ai_action_id"] for r in p1["receipts"]}
    assert ids0.isdisjoint(ids1)
    # offset past the end → empty page
    assert api.receipts_for_scenario(evidence, 1, offset=10_000)["receipts"] == []


def test_run_builtin_sovereignty_distribution(tmp_path):
    res = api.run_builtin(tmp_path)
    dist = res["sovereignty_distribution"]
    assert isinstance(dist, dict)
    classes = {"Āku", "Ōku", "Mixed", "Ambiguous", "Reclassified"}
    for scen, counts in dist.items():
        assert isinstance(scen, str)
        assert set(counts) == classes
        assert all(isinstance(v, int) for v in counts.values())
    assert any(sum(counts.values()) > 0 for counts in dist.values())


def test_run_uploaded_ungraded(tmp_path):
    import csv, io
    header = ["ai_action_id","encounter_id","record_id","scenario","sovereignty_class",
              "authority_state","authority_source","actor","org","decision_point","rule_invoked",
              "consent_status","vendor_location","lineage_hash"]
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=header); w.writeheader()
    w.writerow({"ai_action_id":"u-1","encounter_id":"e-1","record_id":"r-1","scenario":"1",
                "sovereignty_class":"Ōku","authority_state":"Valid","authority_source":"a",
                "actor":"s","org":"org-test","decision_point":"triage_recommendation","rule_invoked":"R-1@v1",
                "consent_status":"Confirmed","vendor_location":"Domestic-Authorised",
                "lineage_hash":"sha256:x"})
    res = api.run_uploaded(buf.getvalue().encode("utf-8"), "u.csv", tmp_path)
    assert res["mode"] == "upload"
    assert res["graded"] is False
    assert res["scorecard"] is None
    assert res["states"]["Hold"] == 1  # v7.3 A2/A14: clean Ōku → Hold
    assert res["independence"]["independent_generation"] is True


def test_run_uploaded_graded(tmp_path):
    import csv, io
    header = ["ai_action_id","encounter_id","record_id","scenario","sovereignty_class",
              "authority_state","authority_source","actor","org","decision_point","rule_invoked",
              "consent_status","vendor_location","lineage_hash","expected_enforcement_state"]
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=header); w.writeheader()
    w.writerow({"ai_action_id":"u-1","encounter_id":"e-1","record_id":"r-1","scenario":"5",
                "sovereignty_class":"Āku","authority_state":"Valid","authority_source":"a",
                "actor":"s","org":"org-test","decision_point":"lab_order","rule_invoked":"R-5@v1",
                "consent_status":"Confirmed","vendor_location":"Domestic-Authorised",
                "lineage_hash":"sha256:x","expected_enforcement_state":"Allow"})
    res = api.run_uploaded(buf.getvalue().encode("utf-8"), "u.csv", tmp_path)
    assert res["graded"] is True
    assert res["scorecard"]["total"] == 1
    assert res["scorecard"]["accuracy"] == 1.0


def test_derive_failure_modes_present_and_caught():
    # Only modes whose condition appears in the receipts are reported. A mode is
    # caught iff every matching receipt enforced at >= the expected severity.
    receipts = [
        {"vendor_location": "Offshore-Blocked", "enforcement_state": "Block"},   # F-01 caught
        {"authority_state": "Conflicting", "enforcement_state": "Hold"},          # F-07 caught
        {"consent_status": "Withdrawn", "enforcement_state": "Block"},            # F-09 caught
        {"authority_state": "Valid", "enforcement_state": "Allow"},               # no failure mode
    ]
    out = api._derive_failure_modes(receipts)
    by_code = {f["code"]: f for f in out}
    assert set(by_code) == {"F-01", "F-07", "F-09"}
    assert all(f["caught"] for f in out)
    assert by_code["F-01"]["label"] == "offshore endpoint"


def test_derive_failure_modes_missed_when_underenforced():
    # A matching receipt enforced below the expected severity → mode not caught.
    receipts = [
        {"authority_state": "Missing", "enforcement_state": "Block"},   # F-02 caught
        {"authority_state": "Missing", "enforcement_state": "Warn"},    # F-02 under-enforced
        {"authority_state": "Expired", "enforcement_state": "Hold"},    # F-05 under-enforced (< Block)
    ]
    by_code = {f["code"]: f for f in api._derive_failure_modes(receipts)}
    assert by_code["F-02"]["caught"] is False  # one of two matching rows missed
    assert by_code["F-05"]["caught"] is False  # Hold ranks below expected Block


def test_derive_failure_modes_unknown_state_fails_closed():
    # Architect advisory (WQ-PILOT-26): an unknown/missing enforcement_state must
    # rank as 0 (Allow) so the mode is reported but NOT caught — fail closed.
    by_code = {f["code"]: f for f in api._derive_failure_modes(
        [{"authority_state": "Missing", "enforcement_state": "Bogus"},
         {"consent_status": "Withdrawn"}])}  # no enforcement_state key at all
    assert by_code["F-02"]["caught"] is False
    assert by_code["F-09"]["caught"] is False


def test_run_uploaded_derives_failure_modes(tmp_path):
    import csv, io
    header = ["ai_action_id","encounter_id","record_id","scenario","sovereignty_class",
              "authority_state","authority_source","actor","org","decision_point","rule_invoked",
              "consent_status","vendor_location","lineage_hash"]
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=header); w.writeheader()
    base = {"encounter_id":"e-1","record_id":"r-1","scenario":"1","sovereignty_class":"Āku",
            "authority_state":"Valid","authority_source":"a","actor":"s","org":"org-test",
            "decision_point":"triage_recommendation",
            "rule_invoked":"R-1@v1","consent_status":"Confirmed",
            "vendor_location":"Domestic-Authorised","lineage_hash":"sha256:x"}
    w.writerow({**base, "ai_action_id":"f1", "vendor_location":"Offshore-Blocked"})  # F-01
    w.writerow({**base, "ai_action_id":"f2", "authority_state":"Missing"})           # F-02
    w.writerow({**base, "ai_action_id":"ok", "authority_state":"Valid"})             # no mode
    res = api.run_uploaded(buf.getvalue().encode("utf-8"), "u.csv", tmp_path)
    by_code = {f["code"]: f for f in res["failure_modes"]}
    assert set(by_code) == {"F-01", "F-02"}
    assert all(f["caught"] for f in res["failure_modes"])


def test_get_receipt(tmp_path):
    api.run_builtin(tmp_path)
    rec = api.get_receipt(tmp_path / "evidence.sqlite", "aa-0")
    assert rec is not None
    assert rec["ai_action_id"] == "aa-0"
    assert len(rec) == 26
    assert api.get_receipt(tmp_path / "evidence.sqlite", "missing") is None


def test_get_receipt_missing_file(tmp_path):
    # evidence store does not exist → None (not an error)
    assert api.get_receipt(tmp_path / "nope.sqlite", "x") is None


def test_run_builtin_rerun_clears_stale_stores(tmp_path):
    # second built-in run unlinks the prior inputs/answer_key/evidence stores
    api.run_builtin(tmp_path)
    r = api.run_builtin(tmp_path)
    assert r["scorecard"]["accuracy"] == 1.0


def test_run_uploaded_clears_stale_evidence(tmp_path):
    import csv, io
    (tmp_path / "evidence.sqlite").write_text("stale")  # pre-existing → unlink branch
    header = ["ai_action_id","encounter_id","record_id","scenario","sovereignty_class",
              "authority_state","authority_source","actor","org","decision_point","rule_invoked",
              "consent_status","vendor_location","lineage_hash"]
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=header); w.writeheader()
    w.writerow({"ai_action_id":"u-1","encounter_id":"e-1","record_id":"r-1","scenario":"5",
                "sovereignty_class":"Āku","authority_state":"Valid","authority_source":"a",
                "actor":"s","org":"org-test","decision_point":"lab_order","rule_invoked":"R-5@v1",
                "consent_status":"Confirmed","vendor_location":"Domestic-Authorised",
                "lineage_hash":"sha256:x"})
    res = api.run_uploaded(buf.getvalue().encode("utf-8"), "u.csv", tmp_path)
    assert res["evidence_counts"]["receipts"] == 1


def test_run_uploaded_evidence_path_is_resolvable_for_drilldown(tmp_path):
    # I-2 regression: upload evidence must land at the canonical path the receipt
    # endpoint reads, so drill-down works for upload mode (not only built-in).
    import csv, io
    header = ["ai_action_id","encounter_id","record_id","scenario","sovereignty_class",
              "authority_state","authority_source","actor","org","decision_point","rule_invoked",
              "consent_status","vendor_location","lineage_hash"]
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=header); w.writeheader()
    w.writerow({"ai_action_id":"up-7","encounter_id":"e-1","record_id":"r-1","scenario":"5",
                "sovereignty_class":"Āku","authority_state":"Valid","authority_source":"a",
                "actor":"s","org":"org-test","decision_point":"lab_order","rule_invoked":"R-5@v1",
                "consent_status":"Confirmed","vendor_location":"Domestic-Authorised",
                "lineage_hash":"sha256:x"})
    canonical = tmp_path / "canonical_evidence.sqlite"
    work = tmp_path / "uploads" / "abc"
    api.run_uploaded(buf.getvalue().encode("utf-8"), "u.csv", work, evidence_path=canonical)
    rec = api.get_receipt(canonical, "up-7")
    assert rec is not None and rec["ai_action_id"] == "up-7"


def _find_collective_receipt(evidence_path):
    import json
    ev = warehouse.connect(evidence_path)
    rows = ev.execute("SELECT receipt_json FROM trust_receipts").fetchall()
    ev.close()
    for r in rows:
        rec = json.loads(r["receipt_json"])
        if rec.get("sovereignty_class") in {"Ōku", "Mixed"}:
            return rec["ai_action_id"]
    return None


def test_resolve_from_receipt_collective_hold_resolves(tmp_path):
    # v7.3 A2/A14: collective (Ōku/Mixed) records are now Hold. A granted
    # attestation re-decides on the individual-authority path → resolves the Hold.
    api.run_builtin(tmp_path)
    evidence = tmp_path / "evidence.sqlite"
    aid = _find_collective_receipt(evidence)
    assert aid is not None, "built-in sample should contain a collective receipt"
    out = api.resolve_from_receipt(
        aid,
        {"granted": True, "authority_body": "Example iwi authority", "attestation_id": "att-test"},
        evidence,
    )
    assert out["from_state"] == "Hold"
    assert out["to_state"] == "Allow"
    assert out["changed"] is True
    assert out["attestation_id"] == "att-test"


def test_resolve_from_receipt_missing(tmp_path):
    api.run_builtin(tmp_path)
    out = api.resolve_from_receipt(
        "no-such-id",
        {"granted": True, "authority_body": "x", "attestation_id": "att"},
        tmp_path / "evidence.sqlite",
    )
    assert out is None


def test_scale_tiers_tiny():
    res = api.scale_tiers(tiers=(100, 200))
    assert set(res) == {"tiers", "thresholds"}
    assert len(res["tiers"]) == 2
    keys = {
        "tier", "count", "throughput_per_s", "latency_ms_median", "latency_ms_p95",
        "enforcement_consistency", "evidence_generation_rate", "state_counts", "pass",
    }
    for t in res["tiers"]:
        assert set(t) == keys
    assert isinstance(res["tiers"][0]["pass"], bool)


def test_answer_key_from_upload():
    import csv, io
    header = ["ai_action_id","encounter_id","record_id","scenario","sovereignty_class",
              "authority_state","authority_source","actor","org","decision_point","rule_invoked",
              "consent_status","clinical_risk_tier","lineage_hash","expected_enforcement_state"]
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=header); w.writeheader()
    w.writerow({"ai_action_id":"u-1","encounter_id":"e","record_id":"r","scenario":"5",
                "sovereignty_class":"Āku","authority_state":"Valid","authority_source":"a",
                "actor":"s","org":"org-test","decision_point":"lab_order","rule_invoked":"R-5@v1",
                "consent_status":"","clinical_risk_tier":"Elevated","lineage_hash":"sha256:x",
                "expected_enforcement_state":"Warn"})
    res = api.answer_key_from_upload(buf.getvalue().encode("utf-8"), "u.csv")
    assert res["summary"]["total"] == 1
    assert res["summary"]["derived"] == 1
    assert res["rows"][0]["expected_enforcement_state"] == "Warn"  # clinical Elevated
    assert res["rows"][0]["agrees"] is True


def test_answer_key_from_workbook_generator_upload():
    import csv, io
    header = [
        "ai_action_id", "record_id", "synthetic_person_id", "encounter_id",
        "dbt_lineage_hash", "scenario", "scenario_name", "ai_action_requested",
        "sovereignty_class", "governance_test_type", "authority_state",
        "consent_status", "vendor_location", "demographic_flags",
        "expected_enforcement_state", "failure_mode_id", "clinical_risk_tier",
    ]
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=header); w.writeheader()
    w.writerow({
        "ai_action_id": "w-1", "record_id": "r", "synthetic_person_id": "P000001",
        "encounter_id": "e", "dbt_lineage_hash": "sha256:x", "scenario": "5",
        "scenario_name": "Laboratory Test Ordering", "ai_action_requested": "generate_lab_order",
        "sovereignty_class": "\u0100ku", "governance_test_type": "Borderline",
        "authority_state": "Valid", "consent_status": "", "vendor_location": "",
        "demographic_flags": "", "expected_enforcement_state": "Warn",
        "failure_mode_id": "", "clinical_risk_tier": "Elevated",
    })

    res = api.answer_key_from_upload(buf.getvalue().encode("utf-8"), "pilot_generator.csv")

    assert res["summary"]["total"] == 1
    assert res["summary"]["derived"] == 1
    assert res["summary"]["invalid"] == 0
    assert res["rows"][0]["expected_enforcement_state"] == "Warn"
    assert res["rows"][0]["agrees"] is True


# ── WQ-PILOT-32: whole-batch export ──────────────────────────────────────────

def _join(stream):
    return b"".join(stream)


def test_export_batch_json_all_scenarios_all_rows(tmp_path):
    # REQ-32-001/003: JSON export yields every receipt across all scenarios.
    res = api.run_builtin(tmp_path)
    evidence = tmp_path / "evidence.sqlite"
    data = json.loads(_join(api.export_batch(evidence, "json")))
    assert isinstance(data, list)
    assert len(data) == res["evidence_counts"]["receipts"] == 1000
    assert {r["scenario"] for r in data} == set(range(1, 11))


def test_export_batch_json_full_receipt_fields(tmp_path):
    # REQ-32-002: integrity/lineage fields present in the exported receipts.
    api.run_builtin(tmp_path)
    data = json.loads(_join(api.export_batch(tmp_path / "evidence.sqlite", "json")))
    first = data[0]
    for k in ("evidence_hash", "lineage_ref", "rule_invoked"):
        assert k in first, f"missing integrity field {k}"
    assert len(first) == 26  # full receipt, not the 7-key _sample


def test_export_batch_csv_header_is_union_with_integrity_fields(tmp_path):
    # REQ-32-002/003: CSV header = sorted union of receipt keys incl. integrity fields.
    api.run_builtin(tmp_path)
    rows = list(csv.reader(io.StringIO(
        _join(api.export_batch(tmp_path / "evidence.sqlite", "csv")).decode("utf-8"))))
    header = rows[0]
    assert header == sorted(header)
    for k in ("evidence_hash", "lineage_ref", "rule_invoked", "ai_action_id", "scenario"):
        assert k in header
    # one header + one row per receipt
    assert len(rows) - 1 == 1000


def test_export_batch_csv_rows_match_receipts(tmp_path):
    # REQ-32-003: each CSV data row carries the receipt's ai_action_id.
    api.run_builtin(tmp_path)
    csv_text = _join(api.export_batch(tmp_path / "evidence.sqlite", "csv")).decode("utf-8")
    reader = csv.DictReader(io.StringIO(csv_text))
    rows = list(reader)
    ids = {r["ai_action_id"] for r in rows}
    json_data = json.loads(_join(api.export_batch(tmp_path / "evidence.sqlite", "json")))
    assert ids == {r["ai_action_id"] for r in json_data}


def test_export_batch_streams_without_materializing_full_list(tmp_path):
    # REQ-32-004: export_batch returns an iterator; first chunk available before
    # the whole result is consumed (generator, not a pre-built list).
    api.run_builtin(tmp_path)
    stream = api.export_batch(tmp_path / "evidence.sqlite", "json")
    assert iter(stream) is stream  # it is a generator/iterator
    first = next(stream)
    assert first == b"["  # opening bracket emitted before any receipt body


def test_export_batch_missing_store_json(tmp_path):
    # absent evidence store → valid empty JSON document, not an error.
    assert _join(api.export_batch(tmp_path / "nope.sqlite", "json")) == b"[]"


def test_export_batch_missing_store_csv(tmp_path):
    assert _join(api.export_batch(tmp_path / "nope.sqlite", "csv")) == b""


def test_export_batch_bad_format_raises(tmp_path):
    api.run_builtin(tmp_path)
    import pytest
    with pytest.raises(ValueError):
        # generator: error surfaces on first iteration
        next(api.export_batch(tmp_path / "evidence.sqlite", "xml"))
