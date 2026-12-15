import json

import pytest

from tools.proof.capture_reference_decision import (
    wrap_fixture,
    write_fixture,
    assert_sanitized,
    build_all,
    CLAIM_IDS,
    main,
)
import tools.proof.capture_reference_decision as mod


def test_wrap_fixture_shape():
    out = wrap_fixture("enters", "TraceEvent", {"decision_id": "RD-001", "x": 1})
    assert out == {
        "claim_id": "enters",
        "decision_id": "RD-001",
        "artifact_kind": "TraceEvent",
        "artifact": {"decision_id": "RD-001", "x": 1},
    }


def test_write_fixture_is_byte_stable(tmp_path):
    payload = wrap_fixture("enters", "TraceEvent", {"b": 2, "a": 1})
    p = tmp_path / "enters.json"
    write_fixture(p, payload)
    first = p.read_bytes()
    write_fixture(p, payload)
    assert p.read_bytes() == first
    assert first.endswith(b"\n")
    # sorted keys: "a" appears before "b"
    assert first.index(b'"a"') < first.index(b'"b"')


def test_assert_sanitized_rejects_real_tenant_marker():
    with pytest.raises(AssertionError):
        assert_sanitized({"org": "org-acme", "note": "ok"})


def test_assert_sanitized_passes_clean_payload():
    assert_sanitized({"decision_id": "RD-001", "actor": "agent://claims-bot"})


def test_build_all_returns_seven_sanitized_fixtures():
    fixtures = build_all()
    assert sorted(f["claim_id"] for f in fixtures) == sorted(CLAIM_IDS)
    for f in fixtures:
        assert f["decision_id"] == "RD-001"
        assert isinstance(f["artifact"], dict) and f["artifact"]
        assert_sanitized(f)


def test_key_artifact_semantics():
    by_id = {f["claim_id"]: f for f in build_all()}
    assert by_id["refused"]["artifact"]["state"] == "block"
    assert by_id["changed-condition"]["artifact"]["outcome_changed"] is True
    assert by_id["replay"]["artifact"]["matched"] is True
    assert by_id["boundary"]["artifact"]["verdict"] == "enforced"
    assert by_id["cannot-bind"]["artifact"]["resolution_type"] == "authority"


def test_main_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "FIXTURE_DIR", tmp_path)
    main()
    snap1 = {p.name: p.read_bytes() for p in tmp_path.glob("*.json")}
    main()
    snap2 = {p.name: p.read_bytes() for p in tmp_path.glob("*.json")}
    assert snap1 == snap2
    assert len(snap1) == 7
