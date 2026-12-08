"""WQ-AGENCY-022 — Launch-day monitoring baseline scanner tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.observability.scan_launch_baseline import (
    EXPLICIT_MISSING,
    REPO_ROOT,
    build_baseline,
    write_baseline,
)

FIXED_TS = "2026-05-23T00:00:00+00:00"
BASELINE_ARTIFACT = REPO_ROOT / "docs" / "observability" / "launch_day_monitoring_baseline.json"

REQUIRED_CATEGORIES = {
    "api_latency",
    "error_rate",
    "user_activity",
    "enforcement_gate_pass_fail",
    "critical_events",
}


def _by_key(data: dict, key: str) -> dict:
    for c in data["categories"]:
        if c["category"] == key:
            return c
    raise AssertionError(f"category {key} not in baseline")


def test_scanner_produces_artifact_with_required_categories(tmp_path: Path) -> None:
    out = tmp_path / "baseline.json"
    data = write_baseline(out, fixed_timestamp=FIXED_TS)
    keys = {c["category"] for c in data["categories"]}
    assert REQUIRED_CATEGORIES.issubset(keys), keys
    loaded = json.loads(out.read_text())
    assert loaded["wq_id"] == "WQ-AGENCY-022"
    assert loaded["bypass_used"] is False
    assert loaded["bypass_detail"] == "none"


def test_scanner_classifies_known_present_paths_as_instrumented() -> None:
    data = build_baseline(fixed_timestamp=FIXED_TS)
    api = _by_key(data, "api_latency")
    assert api["status"] == "instrumented"
    paths = {e["path"]: e["present"] for e in api["evidence_paths"]}
    assert paths["runtime/metrics/collector.py"] is True


def test_scanner_marks_aggregate_gate_pass_fail_as_partial() -> None:
    data = build_baseline(fixed_timestamp=FIXED_TS)
    gate = _by_key(data, "enforcement_gate_pass_fail")
    assert gate["status"] == "partial"
    paths = [e["path"] for e in gate["evidence_paths"]]
    assert any("enforcement_gate" in p for p in paths), paths


def test_scanner_lists_explicit_missing_signals() -> None:
    data = build_baseline(fixed_timestamp=FIXED_TS)
    signals = {m["signal"] for m in data["missing"]}
    for required in {
        "external_metrics_exporter",
        "multi_instance_aggregation",
        "launch_day_dashboard",
        "sli_slo_definitions",
        "alert_thresholds_and_paging",
        "aggregate_enforcement_gate_pass_fail_metric",
    }:
        assert required in signals, signals
    assert {m["signal"] for m in EXPLICIT_MISSING} == signals


def test_scanner_falls_back_to_missing_for_unknown_root(tmp_path: Path) -> None:
    data = build_baseline(root=tmp_path, fixed_timestamp=FIXED_TS)
    for cat in data["categories"]:
        assert cat["status"] == "missing", cat


def test_main_entrypoint_writes_artifact(tmp_path: Path, monkeypatch, capsys) -> None:
    import sys
    from tools.observability import scan_launch_baseline as mod

    out = tmp_path / "baseline.json"
    monkeypatch.setattr(sys, "argv", [
        "scan_launch_baseline.py",
        "--out", str(out),
        "--fixed-timestamp", FIXED_TS,
    ])
    rc = mod.main()
    assert rc == 0
    assert out.exists()
    printed = capsys.readouterr().out
    assert "api_latency" in printed


def test_baseline_artifact_is_in_sync_with_scanner() -> None:
    assert BASELINE_ARTIFACT.exists(), (
        f"missing checked-in artifact: {BASELINE_ARTIFACT}. "
        "Run: python tools/observability/scan_launch_baseline.py"
    )
    on_disk = json.loads(BASELINE_ARTIFACT.read_text())
    fresh = build_baseline(fixed_timestamp=on_disk["generated_at"])
    on_disk_no_ts = {k: v for k, v in on_disk.items() if k != "generated_at"}
    fresh_no_ts = {k: v for k, v in fresh.items() if k != "generated_at"}
    assert on_disk_no_ts == fresh_no_ts, (
        "checked-in baseline drifted from scanner output. "
        "Regenerate: python tools/observability/scan_launch_baseline.py"
    )
