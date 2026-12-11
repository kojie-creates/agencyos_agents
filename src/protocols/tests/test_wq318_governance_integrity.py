import json
import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.protocols.runtime.diagnostics.governance_integrity_monitor import (
    check_rule_engine_health,
    detect_silent_failures,
    emit_health_attestation,
)


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(data))


def test_missing_file_critical(tmp_path):
    r = check_rule_engine_health(str(tmp_path / "x.json"))
    assert r["status"] == "critical"


def test_corrupt_json_critical(tmp_path):
    p = tmp_path / "h.json"
    p.write_text("bad", encoding="utf-8")
    r = check_rule_engine_health(str(p))
    assert r["status"] == "critical"


def test_healthy(tmp_path):
    p = tmp_path / "h.json"
    _write_json(str(p), [{"rule_id": "R1", "lifecycle_state": "ACTIVE", "version": "1.0", "timestamp": "t"}])
    r = check_rule_engine_health(str(p))
    assert r["status"] == "healthy"
    assert "R1" in r["active_rule_ids"]


def test_missing_active_degraded(tmp_path):
    p = tmp_path / "h.json"
    _write_json(str(p), [{"rule_id": "R1", "lifecycle_state": "ACTIVE", "version": "1.0", "timestamp": "t"}])
    r = check_rule_engine_health(str(p), expected_rule_ids=["R1", "R2"])
    assert r["status"] == "degraded"
    assert "R2" in r["missing_active"]


def test_deprecated_only_degraded(tmp_path):
    p = tmp_path / "h.json"
    _write_json(str(p), [{"rule_id": "R1", "lifecycle_state": "DEPRECATED", "version": "1.0", "timestamp": "t"}])
    r = check_rule_engine_health(str(p))
    assert r["status"] == "degraded"
    assert "R1" in r["deprecated_only"]


def test_no_active_critical(tmp_path):
    p = tmp_path / "h.json"
    _write_json(str(p), [{"rule_id": "R1", "lifecycle_state": "DRAFT", "version": "1.0", "timestamp": "t"}])
    r = check_rule_engine_health(str(p), expected_rule_ids=["R1"])
    assert r["status"] == "critical"


def test_silent_ok(tmp_path):
    f = tmp_path / "rules.json"
    f.write_text(json.dumps({"x": 1}), encoding="utf-8")
    r = detect_silent_failures({"rules": str(f)})
    assert r["all_healthy"] is True
    assert r["artifacts"][0]["status"] == "ok"


def test_silent_missing(tmp_path):
    r = detect_silent_failures({"rules": str(tmp_path / "no.json")})
    assert r["all_healthy"] is False
    assert r["artifacts"][0]["status"] == "missing"


def test_silent_empty(tmp_path):
    f = tmp_path / "rules.json"
    f.write_text("", encoding="utf-8")
    r = detect_silent_failures({"rules": str(f)})
    assert r["artifacts"][0]["status"] == "empty"


def test_silent_corrupt(tmp_path):
    f = tmp_path / "rules.json"
    f.write_text("{bad", encoding="utf-8")
    r = detect_silent_failures({"rules": str(f)})
    assert r["artifacts"][0]["status"] == "corrupt"


def test_silent_jsonl_ok(tmp_path):
    f = tmp_path / "event_log.jsonl"
    f.write_text(json.dumps({"e": "x"}) + chr(10) + json.dumps({"e": "y"}), encoding="utf-8")
    r = detect_silent_failures({"event_log": str(f)})
    assert r["all_healthy"] is True


def test_silent_jsonl_bad(tmp_path):
    f = tmp_path / "event_log.jsonl"
    f.write_text(json.dumps({"ok": True}) + chr(10) + "not json", encoding="utf-8")
    r = detect_silent_failures({"event_log": str(f)})
    assert r["artifacts"][0]["status"] == "corrupt"


def _eng_ok():
    return {"status": "healthy", "active_rule_ids": ["R1"], "missing_active": [], "deprecated_only": [], "parse_error": None}


def _art_ok():
    return {"all_healthy": True, "artifacts": []}


def test_attest_pass(tmp_path):
    out = str(tmp_path / "a.jsonl")
    rec = emit_health_attestation(_eng_ok(), _art_ok(), out)
    assert rec["overall_status"] == "PASS"
    assert rec["attestation_type"] == "governance_self_integrity"
    assert "timestamp" in rec


def test_attest_persisted(tmp_path):
    out = str(tmp_path / "a.jsonl")
    emit_health_attestation(_eng_ok(), _art_ok(), out)
    rows = open(out, encoding="utf-8").read().strip().splitlines()
    assert len(rows) == 1
    assert json.loads(rows[0])["overall_status"] == "PASS"


def test_attest_fail_critical(tmp_path):
    out = str(tmp_path / "a.jsonl")
    eng = {"status": "critical", "active_rule_ids": [], "missing_active": [], "deprecated_only": [], "parse_error": "x"}
    rec = emit_health_attestation(eng, _art_ok(), out)
    assert rec["overall_status"] == "FAIL"


def test_attest_fail_artifact(tmp_path):
    out = str(tmp_path / "a.jsonl")
    art = {"all_healthy": False, "artifacts": [{"name": "r", "status": "missing"}]}
    rec = emit_health_attestation(_eng_ok(), art, out)
    assert rec["overall_status"] == "FAIL"


def test_attest_degraded(tmp_path):
    out = str(tmp_path / "a.jsonl")
    eng = {"status": "degraded", "active_rule_ids": ["R1"], "missing_active": ["R2"], "deprecated_only": [], "parse_error": None}
    rec = emit_health_attestation(eng, _art_ok(), out)
    assert rec["overall_status"] == "DEGRADED"


def test_attest_appends(tmp_path):
    out = str(tmp_path / "a.jsonl")
    emit_health_attestation(_eng_ok(), _art_ok(), out)
    emit_health_attestation(_eng_ok(), _art_ok(), out)
    rows = open(out, encoding="utf-8").read().strip().splitlines()
    assert len(rows) == 2


def test_attest_creates_dirs(tmp_path):
    out = str(tmp_path / "nested" / "dir" / "a.jsonl")
    emit_health_attestation(_eng_ok(), _art_ok(), out)
    assert os.path.exists(out)
