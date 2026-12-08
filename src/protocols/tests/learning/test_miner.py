"""Tests for tools/learning/miner.py (WQ-INTEL-A1). Target: 100% coverage."""
from __future__ import annotations

import json
from dataclasses import dataclass

from tools.learning import miner as M


@dataclass
class FakeTicket:
    wq_id: str
    title: str = "t"
    metadata: dict | None = None
    updated_at: str = "2026-05-01T00:00:00"


# --- dataclasses ---------------------------------------------------------------

def test_evidence_to_dict():
    assert M.Evidence("s", "r", "q").to_dict() == {"source": "s", "ref": "r", "quote": "q"}


def test_pattern_id_stable_and_to_dict():
    p = M.Pattern(kind="k", signature="sig", occurrences=1, confidence="high",
                  evidence=[M.Evidence("s", "r", "q")])
    assert p.pattern_id == M.Pattern(kind="k", signature="sig", occurrences=9,
                                     confidence="low").pattern_id  # id ignores occ/conf
    d = p.to_dict()
    assert d["pattern_id"] == p.pattern_id
    assert d["evidence"] == [{"source": "s", "ref": "r", "quote": "q"}]


# --- ts / window helpers -------------------------------------------------------

def test_ts_match_and_none():
    assert M._ts("[2026-05-29T16:24:08] x") == "2026-05-29T16:24:08"
    assert M._ts("no timestamp here") is None


def test_in_window():
    assert M._in_window("anything", None) is True                       # since None
    assert M._in_window("no-ts line", "2026-05-01") is True             # ts None -> keep
    assert M._in_window("[2026-05-10] x", "2026-05-01") is True         # ts >= since
    assert M._in_window("[2026-04-01] x", "2026-05-01") is False        # ts < since


def test_lines_skips_blank_and_filters_window():
    text = "[2026-05-10] keep\n\n[2026-04-01] drop\n"
    assert M._lines(text, "2026-05-05") == ["[2026-05-10] keep"]


# --- stop audit ----------------------------------------------------------------

def test_parse_stop_audit_empty():
    assert M.parse_stop_audit("nothing here") == []


def test_parse_stop_audit_patterns():
    text = ("[2026-05-29T22:14:25] STOP_HOOK mode=warn claim-without-evidence blocked\n"
            "[2026-05-29T22:17:50] STOP_HOOK mode=block claim-without-evidence blocked\n")
    [p] = M.parse_stop_audit(text)
    assert p.kind == "stop_hook_flag" and p.occurrences == 2 and p.confidence == "high"
    assert p.first_seen == "2026-05-29T22:14:25" and p.last_seen == "2026-05-29T22:17:50"
    assert len(p.evidence) == 2


# --- hallucination warnings ----------------------------------------------------

def test_parse_hallucination_empty():
    assert M.parse_hallucination_warnings("---") == []


def test_parse_hallucination_patterns():
    text = "[2026-05-21T20:49:22] HALLUCINATION SUSPECT - Agent tool_uses=100 with completion claims\n"
    [p] = M.parse_hallucination_warnings(text)
    assert p.kind == "fabrication_signal" and p.occurrences == 1
    assert p.first_seen == "2026-05-21T20:49:22"


# --- completion log / dormancy -------------------------------------------------

def test_completion_log_dormant_unnamed():
    text = ("[2026-05-29T16:24:08] SubagentStop subagent= tool_uses=0 result_len=0\n"
            "[2026-05-29T16:27:10] SubagentStop subagent= tool_uses=0 result_len=0\n")
    [p] = M.parse_completion_log(text)
    assert p.kind == "subagent_dormancy" and p.confidence == "low"
    assert "<unnamed>" in p.signature and p.occurrences == 2


def test_completion_log_named_nonzero_not_dormant():
    text = ("[2026-05-29T10:00:00] SubagentStop subagent=architect tool_uses=5 result_len=10\n"
            "[2026-05-29T11:00:00] SubagentStop subagent=qa tool_uses=0 result_len=0\n")
    pats = M.parse_completion_log(text)
    # architect did work -> dropped; qa all-zero -> dormant
    kinds = {p.signature.split("'")[1]: p for p in pats}
    assert "architect" not in kinds
    assert "qa" in kinds


def test_completion_log_no_matches():
    assert M.parse_completion_log("garbage line\n") == []


# --- tickets -------------------------------------------------------------------

def test_mine_tickets_recurring_category():
    ts = [FakeTicket("WQ-1", metadata={"category": "feature"}),
          FakeTicket("WQ-2", metadata={"category": "feature"}),
          FakeTicket("WQ-3", metadata={"category": "solo"}),     # <2 -> dropped
          FakeTicket("WQ-4", metadata={})]                        # no category -> skip
    [p] = M.mine_tickets(ts)
    assert p.kind == "ticket_pattern" and p.occurrences == 2 and "feature" in p.signature


def test_mine_tickets_since_filter():
    ts = [FakeTicket("WQ-1", metadata={"category": "x"}, updated_at="2026-01-01T00:00:00"),
          FakeTicket("WQ-2", metadata={"category": "x"}, updated_at="2026-09-01T00:00:00")]
    # since after WQ-1 -> only WQ-2 remains -> <2 -> no pattern
    assert M.mine_tickets(ts, since="2026-06-01T00:00:00") == []


def test_mine_tickets_empty_updated_kept():
    ts = [FakeTicket("WQ-1", metadata={"category": "x"}, updated_at=""),
          FakeTicket("WQ-2", metadata={"category": "x"}, updated_at="")]
    [p] = M.mine_tickets(ts, since="2026-06-01T00:00:00")
    assert p.occurrences == 2


# --- finalize ------------------------------------------------------------------

def test_finalize_drops_evidenceless():
    keep = M.Pattern("k", "s", 1, "high", evidence=[M.Evidence("a", "b", "c")])
    drop = M.Pattern("k", "s2", 1, "high", evidence=[])
    assert M.finalize([keep, drop]) == [keep]


# --- watermark / read ----------------------------------------------------------

def test_watermark_roundtrip(tmp_path):
    wm = tmp_path / "sub" / ".watermark"
    assert M.read_watermark(wm) is None                 # missing
    M.write_watermark(wm, "2026-05-30")                 # creates parent
    assert M.read_watermark(wm) == "2026-05-30"


def test_watermark_empty_file_returns_none(tmp_path):
    wm = tmp_path / ".watermark"
    wm.write_text("  ", encoding="utf-8")
    assert M.read_watermark(wm) is None


def test_read_missing(tmp_path):
    assert M._read(tmp_path / "nope.txt") == ""


# --- render / emit -------------------------------------------------------------

def test_render_markdown():
    p = M.Pattern("stop_hook_flag", "sig", 3, "high", evidence=[M.Evidence("s", "r", "q")])
    out = M.render_markdown([p], 69)
    assert "Proof-gate metric (hallucination_counter): 69" in out
    assert "[stop_hook_flag] sig" in out and "`s` (r): q" in out


def test_emit_writes_files(tmp_path):
    p = M.Pattern("k", "s", 1, "high", evidence=[M.Evidence("a", "b", "c")])
    jp, mp = M.emit([p], tmp_path, "2026-05-30", 7)
    assert jp.exists() and mp.exists()
    data = json.loads(jp.read_text(encoding="utf-8"))
    assert data["proof_gate_metric"] == 7 and len(data["patterns"]) == 1


# --- run -----------------------------------------------------------------------

def _seed_memory(d):
    (d / "stop_hook_audit.txt").write_text(
        "[2026-05-29T22:14:25] STOP_HOOK mode=warn claim-without-evidence blocked\n", encoding="utf-8")
    (d / "hallucination_warnings.txt").write_text(
        "[2026-05-21T20:49:22] HALLUCINATION SUSPECT - Agent tool_uses=100 with completion claims\n",
        encoding="utf-8")
    (d / "subagent_completion_log.txt").write_text(
        "[2026-05-29T16:24:08] SubagentStop subagent= tool_uses=0 result_len=0\n", encoding="utf-8")


def test_run_with_tickets_and_metric(tmp_path):
    mem = tmp_path / "mem"; mem.mkdir()
    out = tmp_path / "out"
    _seed_memory(mem)
    (mem / "hallucination_counter.txt").write_text("69", encoding="utf-8")
    tickets = [FakeTicket("WQ-1", metadata={"category": "feature"}),
               FakeTicket("WQ-2", metadata={"category": "feature"})]
    res = M.run(mem, out, "2026-05-30", tickets=tickets, since=None)
    assert res["metric"] == 69
    assert res["patterns"] == 4   # stop + fab + dormancy + ticket
    assert (out / ".watermark").read_text(encoding="utf-8") == "2026-05-30"


def test_run_without_tickets_and_bad_metric(tmp_path):
    mem = tmp_path / "mem"; mem.mkdir()
    out = tmp_path / "out"
    _seed_memory(mem)
    (mem / "hallucination_counter.txt").write_text("not-a-number", encoding="utf-8")
    res = M.run(mem, out, "2026-05-30", tickets=None, since=None)
    assert res["metric"] is None
    assert res["patterns"] == 3   # no ticket adapter


# --- main ----------------------------------------------------------------------

def test_main_with_since(tmp_path, capsys):
    mem = tmp_path / "mem"; mem.mkdir()
    out = tmp_path / "out"
    _seed_memory(mem)
    rc = M.main(["--since", "2026-01-01", "--memory-dir", str(mem),
                 "--out-dir", str(out), "--date", "run1"])
    assert rc == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["patterns"] == 3
    assert (out / "run1.json").exists()


def test_main_since_from_watermark(tmp_path, capsys):
    mem = tmp_path / "mem"; mem.mkdir()
    out = tmp_path / "out"; out.mkdir()
    _seed_memory(mem)
    (out / ".watermark").write_text("2026-01-01", encoding="utf-8")  # since read from here
    rc = M.main(["--memory-dir", str(mem), "--out-dir", str(out)])   # default date 'latest'
    assert rc == 0
    assert (out / "latest.json").exists()
