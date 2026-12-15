"""Tests for tools/learning/dormancy_sweep.py (WQ-CC-007)."""
from __future__ import annotations

from datetime import date

import pytest

from tools.learning import dormancy_sweep as ds

LOG = """\
[2026-06-01T10:00:00] SubagentStop subagent=agencyos-analytics tool_uses=12 result_len=300
[2026-06-20T11:00:00] SubagentStop subagent=agencyos-analytics tool_uses=8 result_len=120
[2026-05-01T09:00:00] SubagentStop subagent=architect tool_uses=5 result_len=80
[2026-06-25T12:00:00] SubagentStop subagent=Explore tool_uses=256 result_len=195
[2026-05-31T15:00:00] SubagentStop subagent= tool_uses=0 result_len=0
garbage line that does not match
[bad-ts] SubagentStop subagent=foo tool_uses=1 result_len=1
"""


def _inventory(tmp_path):
    base = tmp_path / "agents"
    base.mkdir()
    (base / "analytics.md").write_text(
        "---\nname: agencyos-analytics\n---\nbody\n", encoding="utf-8")
    (base / "architect.md").write_text(
        "---\nname: architect\n---\nbody\n", encoding="utf-8")
    (base / "unused.md").write_text(
        "---\nname: agencyos-idea-generator\n---\nbody\n", encoding="utf-8")
    (base / "CLAUDE.md").write_text("not an agent\n", encoding="utf-8")
    return base


def test_parse_completion_log_counts_and_skips():
    records, malformed = ds.parse_completion_log(LOG)
    # 4 well-formed agent lines + 1 empty-agent line = 5 records; 2 malformed
    assert len(records) == 5
    assert malformed == 2  # "garbage line..." + "[bad-ts]..."
    assert sum(1 for r in records if not r.agent) == 1  # one unattributed


def test_parse_skips_blank_lines():
    records, malformed = ds.parse_completion_log(
        "\n   \n[2026-06-01T10:00:00] SubagentStop subagent=x tool_uses=1 result_len=1\n\n")
    assert len(records) == 1
    assert malformed == 0


def test_parse_empty_agent_kept_as_unattributed():
    records, _ = ds.parse_completion_log(
        "[2026-06-01T10:00:00] SubagentStop subagent= tool_uses=0 result_len=0\n")
    assert len(records) == 1
    assert records[0].agent == ""


def test_load_agent_inventory_uses_frontmatter_name(tmp_path):
    base = _inventory(tmp_path)
    inv = ds.load_agent_inventory([base])
    assert set(inv) == {"agencyos-analytics", "architect", "agencyos-idea-generator"}
    assert "CLAUDE.md" not in inv  # excluded


def test_load_inventory_falls_back_to_stem(tmp_path):
    base = tmp_path / "a"
    base.mkdir()
    (base / "nofront.md").write_text("no frontmatter here\n", encoding="utf-8")
    inv = ds.load_agent_inventory([base])
    assert inv == {"nofront": str(base / "nofront.md")}


def test_load_inventory_skips_missing_dir():
    assert ds.load_agent_inventory(["does/not/exist"]) == {}


def test_attribute_groups_and_skips_empty():
    records, _ = ds.parse_completion_log(LOG)
    attr = ds.attribute(records)
    assert "" not in attr            # unattributed dropped
    assert attr["agencyos-analytics"].sessions == 2
    assert attr["agencyos-analytics"].total_tool_uses == 20
    assert attr["agencyos-analytics"].last_seen.date() == date(2026, 6, 20)
    assert attr["architect"].sessions == 1


def test_telemetry_window_days():
    records, _ = ds.parse_completion_log(LOG)
    # earliest attributed = 2026-05-01
    assert ds.telemetry_window_days(records, date(2026, 6, 25)) == 55


def test_telemetry_window_zero_when_no_attributed():
    records, _ = ds.parse_completion_log(
        "[2026-06-01T10:00:00] SubagentStop subagent= tool_uses=0 result_len=0\n")
    assert ds.telemetry_window_days(records, date(2026, 6, 25)) == 0


def test_compute_dormancy_status_tiers(tmp_path):
    base = _inventory(tmp_path)
    records, _ = ds.parse_completion_log(LOG)
    inv = ds.load_agent_inventory([base])
    attr = ds.attribute(records)
    rows = ds.compute_dormancy(
        inv, attr, date(2026, 6, 25),
        threshold_days=30, retire_days=90, window_days=55,
    )
    by_name = {r.name: r for r in rows}
    # analytics last seen 06-20 -> 5 days -> active
    assert by_name["agencyos-analytics"].status == "active"
    assert by_name["agencyos-analytics"].recommendation == "keep"
    # architect last seen 05-01 -> 55 days -> dormant (>=30, <90)
    assert by_name["architect"].status == "dormant"
    assert by_name["architect"].recommendation == "conditional"
    # idea-generator never in telemetry -> never_seen
    assert by_name["agencyos-idea-generator"].status == "never_seen"
    assert by_name["agencyos-idea-generator"].recommendation == "retire-candidate"


def test_compute_dormancy_stale_when_past_retire(tmp_path):
    base = _inventory(tmp_path)
    records, _ = ds.parse_completion_log(LOG)
    inv = ds.load_agent_inventory([base])
    attr = ds.attribute(records)
    rows = ds.compute_dormancy(
        inv, attr, date(2026, 9, 1),  # architect last 05-01 -> 123 days
        threshold_days=30, retire_days=90, window_days=200,
    )
    by_name = {r.name: r for r in rows}
    assert by_name["architect"].status == "stale"
    assert by_name["architect"].recommendation == "retire-candidate"


def test_never_seen_caveat_present_when_window_short(tmp_path):
    base = _inventory(tmp_path)
    records, _ = ds.parse_completion_log(LOG)
    inv = ds.load_agent_inventory([base])
    attr = ds.attribute(records)
    rows = ds.compute_dormancy(
        inv, attr, date(2026, 6, 25),
        threshold_days=30, retire_days=90, window_days=10,  # < retire
    )
    never = next(r for r in rows if r.status == "never_seen")
    assert "no data yet" in never.caveat


def test_never_seen_no_caveat_when_window_trustworthy(tmp_path):
    base = _inventory(tmp_path)
    records, _ = ds.parse_completion_log(LOG)
    inv = ds.load_agent_inventory([base])
    attr = ds.attribute(records)
    rows = ds.compute_dormancy(
        inv, attr, date(2026, 9, 1),
        threshold_days=30, retire_days=90, window_days=120,  # >= retire
    )
    never = next(r for r in rows if r.status == "never_seen")
    assert never.caveat == ""


def test_render_matrix_csv_header_and_rows():
    rows = [
        ds.AgentDormancy("a", "active", date(2026, 6, 20), 5, 2, 20, "keep", ""),
        ds.AgentDormancy("b", "never_seen", None, None, 0, 0, "retire-candidate", "x"),
    ]
    csv_text = ds.render_matrix_csv(rows)
    lines = csv_text.strip().splitlines()
    assert lines[0] == "agent,status,last_seen,days_dormant,sessions,total_tool_uses,recommendation,caveat"
    assert lines[1].startswith("a,active,2026-06-20,5,2,20,keep,")
    assert lines[2] == "b,never_seen,,,0,0,retire-candidate,x"


def test_render_report_mentions_window_caveat():
    rows = [ds.AgentDormancy("a", "never_seen", None, None, 0, 0, "retire-candidate", "")]
    report = ds.render_report(
        rows, as_of=date(2026, 6, 25), threshold_days=30, retire_days=90,
        window_days=10, total_records=5, attributed_records=4,
        unattributed_records=1, malformed=2, builtin_types={"Explore": 1},
    )
    assert "Window caveat" in report
    assert "Built-in agent types" in report
    assert "Explore" in report


def test_diff_baseline_detects_movement():
    prev = (
        "agent,status,last_seen,days_dormant,sessions,total_tool_uses,recommendation,caveat\n"
        "a,active,2026-06-20,5,2,20,keep,\n"
        "b,dormant,2026-04-01,80,1,5,conditional,\n"
    )
    current = [
        ds.AgentDormancy("a", "dormant", date(2026, 6, 20), 40, 2, 20, "conditional", ""),
        ds.AgentDormancy("b", "active", date(2026, 6, 24), 1, 3, 30, "keep", ""),
    ]
    diff = ds.diff_baseline(prev, current)
    assert diff["newly_dormant"] == ["a"]
    assert diff["returned_to_use"] == ["b"]


def test_run_dry_run_writes_nothing(tmp_path):
    base = _inventory(tmp_path)
    log = tmp_path / "log.txt"
    log.write_text(LOG, encoding="utf-8")
    out = tmp_path / "audit"
    res = ds.run(
        telemetry_path=log, inventory_dirs=[base], out_dir=out,
        as_of=date(2026, 6, 25), dry_run=True,
    )
    assert res["written"] == []
    assert not out.exists()
    assert res["inventory"] == 3
    assert res["unattributed"] == 1


def test_run_writes_report_and_matrix(tmp_path):
    base = _inventory(tmp_path)
    log = tmp_path / "log.txt"
    log.write_text(LOG, encoding="utf-8")
    out = tmp_path / "audit"
    res = ds.run(
        telemetry_path=log, inventory_dirs=[base], out_dir=out,
        as_of=date(2026, 6, 25),
    )
    assert len(res["written"]) == 2
    report_path = out / "WQ-CC-007_dormancy_report_2026-06-25.md"
    matrix_path = out / "WQ-CC-007_retirement_decisions_2026-06-25.csv"
    assert report_path.exists()
    assert matrix_path.exists()
    assert "agencyos-analytics" in report_path.read_text(encoding="utf-8")
    assert res["builtin"] == {"Explore": 1}  # built-in surfaced separately


def test_run_with_baseline_diff(tmp_path):
    base = _inventory(tmp_path)
    log = tmp_path / "log.txt"
    log.write_text(LOG, encoding="utf-8")
    baseline = tmp_path / "baseline.csv"
    baseline.write_text(
        "agent,status,last_seen,days_dormant,sessions,total_tool_uses,recommendation,caveat\n"
        "architect,active,2026-06-24,1,1,5,keep,\n",
        encoding="utf-8",
    )
    res = ds.run(
        telemetry_path=log, inventory_dirs=[base], out_dir=tmp_path / "a",
        as_of=date(2026, 6, 25), baseline_path=baseline,
    )
    # architect was active in baseline, now dormant -> newly_dormant
    assert res["diff"]["newly_dormant"] == ["architect"]


def test_main_dry_run(tmp_path, capsys):
    base = _inventory(tmp_path)
    log = tmp_path / "log.txt"
    log.write_text(LOG, encoding="utf-8")
    rc = ds.main([
        "--telemetry", str(log),
        "--inventory-dir", str(base),
        "--as-of", "2026-06-25",
        "--dry-run",
    ])
    assert rc == 0
    out = capsys.readouterr().out
    assert "dry-run — no files written" in out
    assert "inventory=3" in out


def test_parse_invalid_iso_ts_counted_malformed():
    # ts matches the char class [0-9T:\-]+ but is not a valid datetime
    records, malformed = ds.parse_completion_log(
        "[2026-13-45T99:99:99] SubagentStop subagent=foo tool_uses=1 result_len=1\n")
    assert records == []
    assert malformed == 1


def test_main_full_run_prints_builtin_and_written(tmp_path, capsys):
    base = _inventory(tmp_path)
    log = tmp_path / "log.txt"
    log.write_text(LOG, encoding="utf-8")
    rc = ds.main([
        "--telemetry", str(log),
        "--inventory-dir", str(base),
        "--out-dir", str(tmp_path / "audit"),
        "--as-of", "2026-06-25",
    ])
    assert rc == 0
    out = capsys.readouterr().out
    assert "builtin/unregistered: Explore=1" in out
    assert "written:" in out


def test_main_prints_baseline_diff(tmp_path, capsys):
    base = _inventory(tmp_path)
    log = tmp_path / "log.txt"
    log.write_text(LOG, encoding="utf-8")
    baseline = tmp_path / "baseline.csv"
    baseline.write_text(
        "agent,status,last_seen,days_dormant,sessions,total_tool_uses,recommendation,caveat\n"
        "architect,active,2026-06-24,1,1,5,keep,\n",
        encoding="utf-8",
    )
    rc = ds.main([
        "--telemetry", str(log),
        "--inventory-dir", str(base),
        "--out-dir", str(tmp_path / "a"),
        "--as-of", "2026-06-25",
        "--baseline", str(baseline),
    ])
    assert rc == 0
    assert "diff vs baseline:" in capsys.readouterr().out


def test_parse_as_of_default_is_today():
    d = ds._parse_as_of(None)
    assert isinstance(d, date)


def test_parse_as_of_explicit():
    assert ds._parse_as_of("2026-06-25") == date(2026, 6, 25)
