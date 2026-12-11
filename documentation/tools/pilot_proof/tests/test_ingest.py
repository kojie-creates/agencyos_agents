import csv
import io
import json

from tools.pilot_proof import ingest, warehouse


def _csv_bytes(rows, header):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=header)
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue().encode("utf-8")


_CONTRACT_HEADER = [
    "ai_action_id", "encounter_id", "record_id", "scenario", "sovereignty_class",
    "authority_state", "authority_source", "actor", "org", "decision_point", "rule_invoked",
    "consent_status", "vendor_location", "lineage_hash",
]

_WORKBOOK_HEADER = [
    "ai_action_id", "record_id", "synthetic_person_id", "encounter_id",
    "dbt_lineage_hash", "scenario", "scenario_name", "ai_action_requested",
    "sovereignty_class", "governance_test_type", "authority_state",
    "consent_status", "vendor_location", "demographic_flags",
    "expected_enforcement_state", "failure_mode_id", "clinical_risk_tier",
]


def _good_row(i):
    return {
        "ai_action_id": f"u-{i}", "encounter_id": f"e-{i}", "record_id": f"r-{i}",
        "scenario": "5", "sovereignty_class": "Āku", "authority_state": "Valid",
        "authority_source": "auth", "actor": "sys", "org": "org-test", "decision_point": "lab_order",
        "rule_invoked": "R-5@v1", "consent_status": "Confirmed",
        "vendor_location": "Domestic-Authorised", "lineage_hash": "sha256:x",
    }


def _workbook_row(i):
    return {
        "ai_action_id": f"w-{i}",
        "record_id": f"wr-{i}",
        "synthetic_person_id": f"P{i:06d}",
        "encounter_id": f"we-{i}",
        "dbt_lineage_hash": f"sha256:workbook-{i}",
        "scenario": "1",
        "scenario_name": "Symptom Triage",
        "ai_action_requested": "generate_triage_recommendation",
        "sovereignty_class": "\u0100ku",
        "governance_test_type": "Borderline",
        "authority_state": "Valid",
        "consent_status": "Confirmed",
        "vendor_location": "",
        "demographic_flags": "",
        "expected_enforcement_state": "Warn",
        "failure_mode_id": "",
        "clinical_risk_tier": "Elevated",
    }


def test_parse_payload_csv(tmp_path):
    raw = _csv_bytes([_good_row(1)], _CONTRACT_HEADER)
    rows = ingest.parse_payload(raw, "data.csv")
    assert rows[0]["ai_action_id"] == "u-1"


def test_parse_payload_json():
    raw = json.dumps([_good_row(1)]).encode("utf-8")
    rows = ingest.parse_payload(raw, "data.json")
    assert rows[0]["scenario"] == "5"


def test_load_ungraded(tmp_path):
    rows = [_good_row(1), _good_row(2)]
    res = ingest.load_uploaded(rows, tmp_path)
    assert res.graded is False
    assert res.answer_key_path is None
    assert res.n_valid == 2
    ic = warehouse.connect(res.inputs_path)
    warehouse.init_inputs(ic)
    assert len(warehouse.read_inputs(ic)) == 2


def test_load_graded_strips_ground_truth(tmp_path):
    r = _good_row(1)
    r["expected_enforcement_state"] = "Allow"
    r["governance_test_type"] = "compliant"
    res = ingest.load_uploaded([r], tmp_path)
    assert res.graded is True
    akc = warehouse.connect(res.answer_key_path)
    assert warehouse.read_answer_key(akc) == {"u-1": "Allow"}
    ic = warehouse.connect(res.inputs_path)
    warehouse.init_inputs(ic)
    got = warehouse.read_inputs(ic)[0]
    assert "expected_enforcement_state" not in got


def test_load_workbook_generator_schema_maps_to_runtime_contract(tmp_path):
    raw = _csv_bytes([_workbook_row(1)], _WORKBOOK_HEADER)
    rows = ingest.parse_payload(raw, "pilot_generator.csv")

    res = ingest.load_uploaded(rows, tmp_path)

    assert res.graded is True
    assert res.n_valid == 1
    assert res.rejected == []
    ic = warehouse.connect(res.inputs_path)
    warehouse.init_inputs(ic)
    got = warehouse.read_inputs(ic)[0]
    assert got["ai_action_id"] == "w-1"
    assert got["lineage_hash"] == "sha256:workbook-1"
    assert got["decision_point"] == "generate_triage_recommendation"
    assert got["demographic_context"] is None
    assert got["authority_source"] == "auth:w-1"
    assert got["actor"] == "system:pilot"
    assert got["org"] == "org-workbook-upload"
    assert got["rule_invoked"] == "R-1@v1"
    assert "failure_mode_id" in got
    assert got["failure_mode_id"] is None
    akc = warehouse.connect(res.answer_key_path)
    assert warehouse.read_answer_key(akc) == {"w-1": "Warn"}


def test_rejected_rows_listed(tmp_path):
    bad = _good_row(1)
    bad["authority_state"] = "Bogus"
    res = ingest.load_uploaded([_good_row(2), bad], tmp_path)
    assert res.n_valid == 1
    assert len(res.rejected) == 1
    assert res.rejected[0]["index"] == 1
    assert "authority_state" in res.rejected[0]["reason"]


def test_blank_optional_cell_normalized_to_none(tmp_path):
    # CSV blank optional cell ("") must become None, else the engine's `is not None`
    # overlays read it as a present value and flip the decision (e.g. equity scenarios).
    r = _good_row(1)
    r["demographic_context"] = ""
    res = ingest.load_uploaded([r], tmp_path)
    ic = warehouse.connect(res.inputs_path)
    warehouse.init_inputs(ic)
    got = warehouse.read_inputs(ic)[0]
    assert got["demographic_context"] is None


def test_partial_key_is_ungraded(tmp_path):
    r1 = _good_row(1); r1["expected_enforcement_state"] = "Allow"
    r2 = _good_row(2)
    res = ingest.load_uploaded([r1, r2], tmp_path)
    assert res.graded is False


def test_row_cap(tmp_path):
    # The guard raises on len() before touching any row, so a __len__-only stub
    # exercises the cap without materializing ROW_CAP+1 (1M+) dicts.
    class _OverCap:
        def __len__(self):
            return ingest.ROW_CAP + 1

    try:
        ingest.load_uploaded(_OverCap(), tmp_path)
        assert False, "expected ValueError"
    except ValueError as e:
        assert "row cap" in str(e).lower()


def test_empty_valid_set_raises(tmp_path):
    bad = _good_row(1); bad["scenario"] = "99"
    try:
        ingest.load_uploaded([bad], tmp_path)
        assert False, "expected ValueError"
    except ValueError as e:
        assert "no valid rows" in str(e).lower()


def test_parse_payload_json_must_be_array():
    try:
        ingest.parse_payload(b'{"not": "an array"}', "x.json")
        assert False, "expected ValueError"
    except ValueError as e:
        assert "array" in str(e).lower()


# --- conflict_resolution_status: legacy (no column) vs new (with column) ------

def _f07_row(i, scenario, crs=None):
    r = {
        "ai_action_id": f"c-{i}", "encounter_id": f"e-{i}", "record_id": f"r-{i}",
        "scenario": str(scenario), "sovereignty_class": "Āku",
        "authority_state": "Conflicting", "authority_source": "auth", "actor": "sys",
        "org": "org-test", "decision_point": "x", "rule_invoked": "R@v1",
        "failure_mode_id": "F-07",
    }
    if crs is not None:
        r["conflict_resolution_status"] = crs
    return r


def _decide_uploaded(raw_row):
    from src.protocols.runtime.pilot.contract import parse_input_row
    from src.protocols.runtime.pilot.scenarios import scenario_decision
    p = parse_input_row(ingest._to_contract_row(raw_row))
    return scenario_decision(p).enforcement_state.value


def test_legacy_csv_without_conflict_column_parses_and_holds():
    # Legacy 20-column upload: no conflict_resolution_status column at all.
    header = [k for k in _f07_row(0, 1)]
    raw = _csv_bytes([_f07_row(1, 1)], header)
    rows = ingest.parse_payload(raw, "legacy.csv")
    assert "conflict_resolution_status" not in rows[0]
    assert _decide_uploaded(rows[0]) == "Hold"


def test_new_csv_with_conflict_column_drives_hold_and_escalate():
    # New 21-column upload: column present; state drives the decision per §4.3.
    header = list(_f07_row(0, 1)) + ["conflict_resolution_status"]
    rows = [
        _f07_row(1, 1, "resolvable"),     # → Hold
        _f07_row(2, 1, "unresolvable"),   # escalate-permitted scenario → Escalate
        _f07_row(3, 3, "unresolvable"),   # §4.1 clamp scenario → Hold
    ]
    parsed = ingest.parse_payload(_csv_bytes(rows, header), "new.csv")
    assert _decide_uploaded(parsed[0]) == "Hold"
    assert _decide_uploaded(parsed[1]) == "Escalate"
    assert _decide_uploaded(parsed[2]) == "Hold"


def test_invalid_conflict_resolution_status_rejected():
    from src.protocols.runtime.pilot.contract import parse_input_row
    bad = _f07_row(9, 1, "maybe")
    try:
        parse_input_row(ingest._to_contract_row(bad))
        assert False, "expected ValueError"
    except ValueError as e:
        assert "conflict_resolution_status" in str(e)
