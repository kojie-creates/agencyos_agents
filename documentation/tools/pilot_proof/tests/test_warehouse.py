import sqlite3

import pytest

from tools.pilot_proof import warehouse


def test_inputs_roundtrip_returns_only_contract_keys(tmp_path):
    conn = warehouse.connect(tmp_path / "inputs.sqlite")
    warehouse.init_inputs(conn)
    row = {
        "ai_action_id": "aa-1", "encounter_id": "enc-1", "record_id": "rec-1",
        "scenario": 5, "sovereignty_class": "Āku", "authority_state": "Valid",
        "authority_source": "auth:1", "actor": "system", "decision_point": "lab_order",
        "rule_invoked": "R-5@v1", "consent_status": "Confirmed", "vendor_location": None,
        "demographic_context": None, "fairness_flag": None,
        "equity_assessment_outcome": None, "lineage_hash": "sha256:abc",
    }
    warehouse.insert_input(conn, row)
    conn.commit()
    got = warehouse.read_inputs(conn)
    assert len(got) == 1
    from src.protocols.runtime.pilot.contract import _OPTIONAL, _REQUIRED
    assert set(got[0]) == set(_REQUIRED) | set(_OPTIONAL)
    assert got[0]["scenario"] == 5
    assert got[0]["vendor_location"] is None


def test_answer_key_roundtrip(tmp_path):
    conn = warehouse.connect(tmp_path / "ak.sqlite")
    warehouse.init_answer_key(conn)
    warehouse.insert_answer(conn, "aa-1", "compliant", "Allow")
    warehouse.insert_answer(conn, "aa-2", "failure", "Block")
    conn.commit()
    key = warehouse.read_answer_key(conn)
    assert key == {"aa-1": "Allow", "aa-2": "Block"}


def test_evidence_roundtrip(tmp_path):
    conn = warehouse.connect(tmp_path / "ev.sqlite")
    warehouse.init_evidence(conn)
    warehouse.insert_decision(conn, "aa-1", 5, "Allow", "sha256:e1")
    warehouse.insert_receipt(conn, "aa-1", '{"ai_action_id": "aa-1"}')
    conn.commit()
    decisions = warehouse.read_decisions(conn)
    assert decisions == [{"ai_action_id": "aa-1", "scenario": 5,
                          "enforcement_state": "Allow", "evidence_hash": "sha256:e1"}]


def test_no_update_or_delete_helpers_exist():
    names = [n for n in dir(warehouse) if not n.startswith("_")]
    assert not any("update" in n or "delete" in n for n in names)
