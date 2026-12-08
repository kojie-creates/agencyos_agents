"""Tests for tools.cbom.cbom_report — WQ-UNI-3235."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.cbom import cbom_report
from tools.cbom.cbom_report import (
    DEFAULT_INVENTORY_PATH,
    DEFERRED_FRAMEWORKS,
    DEFERRED_TICKET,
    IN_SCOPE_FRAMEWORKS,
    TICKET,
    build_report,
    load_inventory,
    main,
)


@pytest.fixture
def real_controls() -> list[dict]:
    return load_inventory(DEFAULT_INVENTORY_PATH)


# -- load_inventory ---------------------------------------------------------

def test_load_inventory_real_file_returns_list(real_controls):
    assert isinstance(real_controls, list)
    assert len(real_controls) >= 10
    assert all("control_id" in c for c in real_controls)


def test_load_inventory_missing_file_raises(tmp_path):
    missing = tmp_path / "nope.yaml"
    with pytest.raises(FileNotFoundError):
        load_inventory(missing)


def test_load_inventory_parse_error_raises(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("controls: [unclosed", encoding="utf-8")
    with pytest.raises(ValueError):
        load_inventory(bad)


def test_load_inventory_missing_controls_key_raises(tmp_path):
    bad = tmp_path / "noctrl.yaml"
    bad.write_text("schema_version: '1.0.0'\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_inventory(bad)


def test_load_inventory_controls_not_list_raises(tmp_path):
    bad = tmp_path / "wrongtype.yaml"
    bad.write_text("controls: notalist\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_inventory(bad)


# -- build_report happy path -----------------------------------------------

def test_build_report_shape(real_controls):
    report = build_report(real_controls)
    assert report["ticket"] == TICKET
    assert report["scope"] == "2-framework (EU AI Act + NIST AI RMF)"
    assert isinstance(report["generated_at"], str)
    assert isinstance(report["controls"], list)
    assert isinstance(report["frameworks"], dict)
    assert isinstance(report["coverage_pct"], dict)
    assert isinstance(report["gaps"], dict)
    assert "controls_with_no_in_scope_framework" in report["gaps"]
    assert "deferred_frameworks" in report["gaps"]


def test_build_report_frameworks_block(real_controls):
    report = build_report(real_controls)
    fw = report["frameworks"]
    assert fw["EU AI Act"] == {"in_scope": True, "source_field": "EU_AI_Act_article"}
    assert fw["NIST AI RMF"] == {"in_scope": True, "source_field": "NIST_AI_RMF_function"}


def test_build_report_controls_entry_keys(real_controls):
    report = build_report(real_controls)
    for c in report["controls"]:
        assert set(c.keys()) == {
            "control_id",
            "title",
            "frameworks_covered",
            "frameworks_uncovered_in_scope",
        }
        assert isinstance(c["frameworks_covered"], list)
        assert isinstance(c["frameworks_uncovered_in_scope"], list)


def test_build_report_coverage_math(real_controls):
    report = build_report(real_controls)
    total = len(real_controls)
    eu_count = sum(1 for c in real_controls if c.get("EU_AI_Act_article"))
    nist_count = sum(1 for c in real_controls if c.get("NIST_AI_RMF_function"))
    assert report["coverage_pct"]["EU AI Act"] == round((eu_count / total) * 100.0, 2)
    assert report["coverage_pct"]["NIST AI RMF"] == round((nist_count / total) * 100.0, 2)


def test_build_report_no_in_scope_gap_correct(real_controls):
    report = build_report(real_controls)
    expected = sorted(
        c["control_id"]
        for c in real_controls
        if not c.get("EU_AI_Act_article") and not c.get("NIST_AI_RMF_function")
    )
    assert report["gaps"]["controls_with_no_in_scope_framework"] == expected


def test_build_report_deferred_frameworks_always_present(real_controls):
    report = build_report(real_controls)
    deferred = report["gaps"]["deferred_frameworks"]
    assert len(deferred) == 3
    names = [d["framework"] for d in deferred]
    assert names == DEFERRED_FRAMEWORKS
    for d in deferred:
        assert d["tracking_ticket"] == DEFERRED_TICKET == "WQ-UNI-3241"


def test_build_report_synthetic_control_with_no_frameworks_appears_in_gap():
    synthetic = [
        {
            "control_id": "CTRL-X99",
            "title": "Synthetic uncovered control",
            "EU_AI_Act_article": None,
            "NIST_AI_RMF_function": None,
        }
    ]
    report = build_report(synthetic)
    assert "CTRL-X99" in report["gaps"]["controls_with_no_in_scope_framework"]


def test_build_report_empty_inventory_zero_coverage():
    report = build_report([])
    assert report["coverage_pct"] == {"EU AI Act": 0.0, "NIST AI RMF": 0.0}
    assert report["controls"] == []
    assert report["gaps"]["controls_with_no_in_scope_framework"] == []
    # Deferred frameworks still emitted
    assert len(report["gaps"]["deferred_frameworks"]) == 3


# -- build_report filter ---------------------------------------------------

def test_build_report_filter_eu(real_controls):
    report = build_report(real_controls, framework_filter="EU AI Act")
    assert "filter=EU AI Act" in report["scope"]
    assert set(report["frameworks"].keys()) == {"EU AI Act"}
    assert set(report["coverage_pct"].keys()) == {"EU AI Act"}
    for c in report["controls"]:
        assert "EU AI Act" in c["frameworks_covered"]


def test_build_report_filter_nist(real_controls):
    report = build_report(real_controls, framework_filter="NIST AI RMF")
    assert "filter=NIST AI RMF" in report["scope"]
    assert set(report["frameworks"].keys()) == {"NIST AI RMF"}
    for c in report["controls"]:
        assert "NIST AI RMF" in c["frameworks_covered"]


def test_build_report_filter_invalid_raises(real_controls):
    with pytest.raises(ValueError):
        build_report(real_controls, framework_filter="LGPD")


# -- CLI / main exit codes -------------------------------------------------

def test_main_happy_path_exit_zero(tmp_path):
    out = tmp_path / "cbom.json"
    rc = main(["--output", str(out)])
    assert rc == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["ticket"] == TICKET
    assert "controls" in payload


def test_main_with_filter(tmp_path):
    out = tmp_path / "cbom.json"
    rc = main(["--output", str(out), "--framework", "EU AI Act"])
    assert rc == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert "EU AI Act" in payload["coverage_pct"]
    assert "NIST AI RMF" not in payload["coverage_pct"]


def test_main_invalid_filter_argparse_exits(tmp_path):
    out = tmp_path / "cbom.json"
    with pytest.raises(SystemExit) as exc_info:
        main(["--output", str(out), "--framework", "Bogus"])
    # argparse uses exit code 2 for invalid choice
    assert exc_info.value.code == 2


def test_main_missing_inventory_exit_two(tmp_path):
    out = tmp_path / "cbom.json"
    rc = main(["--output", str(out), "--inventory", str(tmp_path / "nope.yaml")])
    assert rc == 2


def test_main_parse_error_exit_one(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("controls: [unclosed", encoding="utf-8")
    out = tmp_path / "cbom.json"
    rc = main(["--output", str(out), "--inventory", str(bad)])
    assert rc == 1


def test_main_creates_parent_dirs(tmp_path):
    nested = tmp_path / "a" / "b" / "cbom.json"
    rc = main(["--output", str(nested)])
    assert rc == 0
    assert nested.exists()


# -- module-level constants ------------------------------------------------

def test_in_scope_frameworks_constant():
    assert IN_SCOPE_FRAMEWORKS == {
        "EU AI Act": "EU_AI_Act_article",
        "NIST AI RMF": "NIST_AI_RMF_function",
    }


def test_deferred_frameworks_constant():
    assert DEFERRED_FRAMEWORKS == ["SOC 2 (TSC)", "GDPR (UK-GDPR)", "LGPD"]
    assert DEFERRED_TICKET == "WQ-UNI-3241"
