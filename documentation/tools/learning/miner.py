"""WQ-INTEL-A1 telemetry miner (read-only).

Extracts recurring patterns from dev-team telemetry and emits an evidence-quoted
pattern list (the A1->A2 contract). Read-only: writes only under the output dir.

Binding contract rule: every emitted Pattern carries >=1 evidence quote; rows
without evidence are dropped (`finalize`). Truth=evidence is a property of the
interface, not a guideline.

Pattern kinds: fabrication_signal | stop_hook_flag | subagent_dormancy | ticket_pattern.
`subagent_dormancy` is tagged confidence=low until the SubagentStop capture fix
(WQ-INTEL-A1b) lands.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

# Leading "[ISO-ts]" present on every telemetry line.
_TS = re.compile(r"^\[([0-9T:\-]+)\]")
_COMPLETION = re.compile(r"SubagentStop subagent=(?P<name>\S*) tool_uses=(?P<tu>\d+) result_len=(?P<rl>\d+)")
_STOP_AUDIT = re.compile(r"STOP_HOOK mode=(?P<mode>\w+) claim-without-evidence blocked")
_SUSPECT = re.compile(r"HALLUCINATION SUSPECT - Agent tool_uses=(?P<tu>\d+) with completion claims")
_TRANSITION_FAIL = re.compile(
    r"TRANSITION_FAIL wq=\S+ from=(?P<from>\S+) to=(?P<to>\S+) error=(?P<err>\S+)")

_MAX_EVIDENCE = 5  # cap quotes per pattern to bound output size


@dataclass(frozen=True)
class Evidence:
    source: str
    ref: str
    quote: str

    def to_dict(self) -> dict:
        return {"source": self.source, "ref": self.ref, "quote": self.quote}


@dataclass
class Pattern:
    kind: str
    signature: str
    occurrences: int
    confidence: str
    evidence: list[Evidence] = field(default_factory=list)
    first_seen: str | None = None
    last_seen: str | None = None
    proposed_layer_hint: str = "none"

    @property
    def pattern_id(self) -> str:
        return hashlib.sha1(f"{self.kind}|{self.signature}".encode()).hexdigest()[:12]

    def to_dict(self) -> dict:
        return {
            "pattern_id": self.pattern_id,
            "kind": self.kind,
            "signature": self.signature,
            "occurrences": self.occurrences,
            "confidence": self.confidence,
            "evidence": [e.to_dict() for e in self.evidence],
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "proposed_layer_hint": self.proposed_layer_hint,
        }


def _ts(line: str) -> str | None:
    m = _TS.match(line)
    return m.group(1) if m else None


def _in_window(line: str, since: str | None) -> bool:
    """Keep a line if it has no timestamp, or its ts >= since (lexical ISO compare)."""
    if since is None:
        return True
    t = _ts(line)
    return t is None or t >= since


def _lines(text: str, since: str | None) -> list[str]:
    return [ln for ln in text.splitlines() if ln.strip() and _in_window(ln, since)]


def parse_stop_audit(text: str, since: str | None = None) -> list[Pattern]:
    rows = [ln for ln in _lines(text, since) if _STOP_AUDIT.search(ln)]
    if not rows:
        return []
    ts = [_ts(r) for r in rows if _ts(r)]
    ev = [Evidence("memory/stop_hook_audit.txt", f"line {i+1}", r) for i, r in enumerate(rows[:_MAX_EVIDENCE])]
    return [Pattern(
        kind="stop_hook_flag",
        signature="stop-hook claim-without-evidence blocked",
        occurrences=len(rows), confidence="high", evidence=ev,
        first_seen=min(ts) if ts else None, last_seen=max(ts) if ts else None,
        proposed_layer_hint="hook",
    )]


def parse_hallucination_warnings(text: str, since: str | None = None) -> list[Pattern]:
    rows = [ln for ln in _lines(text, since) if _SUSPECT.search(ln)]
    if not rows:
        return []
    ts = [_ts(r) for r in rows if _ts(r)]
    ev = [Evidence("memory/hallucination_warnings.txt", f"suspect {i+1}", r) for i, r in enumerate(rows[:_MAX_EVIDENCE])]
    return [Pattern(
        kind="fabrication_signal",
        signature="agent completion-claims flagged as fabrication suspect",
        occurrences=len(rows), confidence="high", evidence=ev,
        first_seen=min(ts) if ts else None, last_seen=max(ts) if ts else None,
        proposed_layer_hint="memory",
    )]


def parse_completion_log(text: str, since: str | None = None) -> list[Pattern]:
    """One subagent_dormancy pattern per subagent that only ever logged tool_uses=0."""
    groups: dict[str, list[str]] = {}
    for ln in _lines(text, since):
        m = _COMPLETION.search(ln)
        if not m:
            continue
        groups.setdefault(m.group("name"), []).append(ln)
    patterns: list[Pattern] = []
    for name, rows in sorted(groups.items()):
        nonzero = [r for r in rows if _COMPLETION.search(r).group("tu") != "0"]
        if nonzero:
            continue  # the subagent did real work at least once -> not dormant
        label = name if name else "<unnamed>"
        ts = [_ts(r) for r in rows if _ts(r)]
        ev = [Evidence("memory/subagent_completion_log.txt", f"run {i+1}", r) for i, r in enumerate(rows[:_MAX_EVIDENCE])]
        patterns.append(Pattern(
            kind="subagent_dormancy",
            signature=f"subagent '{label}' only ever logged tool_uses=0 ({len(rows)} runs)",
            occurrences=len(rows), confidence="low", evidence=ev,
            first_seen=min(ts) if ts else None, last_seen=max(ts) if ts else None,
            proposed_layer_hint="none",
        ))
    return patterns


def parse_transition_audit(text: str, since: str | None = None) -> list[Pattern]:
    """One lifecycle_transition_friction pattern per (from->to, error class).

    WQ-INTEL-A5: the client logs failed stage transitions here; recurring transition
    mistakes are the mineable friction whose remedy is a codified cheatsheet (memory)."""
    groups: dict[tuple[str, str, str], list[str]] = {}
    for ln in _lines(text, since):
        m = _TRANSITION_FAIL.search(ln)
        if not m:
            continue
        key = (m.group("from"), m.group("to"), m.group("err"))
        groups.setdefault(key, []).append(ln)
    patterns: list[Pattern] = []
    for (frm, to, err), rows in sorted(groups.items()):
        ts = [_ts(r) for r in rows if _ts(r)]
        ev = [Evidence("memory/lifecycle_transition_audit.txt", f"fail {i+1}", r)
              for i, r in enumerate(rows[:_MAX_EVIDENCE])]
        patterns.append(Pattern(
            kind="lifecycle_transition_friction",
            signature=f"stage transition {frm}->{to} rejected ({err})",
            occurrences=len(rows), confidence="high", evidence=ev,
            first_seen=min(ts) if ts else None, last_seen=max(ts) if ts else None,
            proposed_layer_hint="memory",
        ))
    return patterns


def mine_tickets(tickets: Iterable, since: str | None = None) -> list[Pattern]:
    """Group closed tickets by metadata category; recurring category (>=2) is a pattern."""
    groups: dict[str, list] = {}
    for t in tickets:
        updated = str(getattr(t, "updated_at", "") or "")
        if since is not None and updated and updated < since:
            continue
        cat = (getattr(t, "metadata", None) or {}).get("category")
        if not cat:
            continue
        groups.setdefault(cat, []).append(t)
    patterns: list[Pattern] = []
    for cat, items in sorted(groups.items()):
        if len(items) < 2:
            continue
        ev = [Evidence("supabase:tickets", getattr(t, "wq_id", "?"), str(getattr(t, "title", "")))
              for t in items[:_MAX_EVIDENCE]]
        patterns.append(Pattern(
            kind="ticket_pattern",
            signature=f"recurring closed-ticket category '{cat}'",
            occurrences=len(items), confidence="high", evidence=ev,
            proposed_layer_hint="none",
        ))
    return patterns


def finalize(patterns: Sequence[Pattern]) -> list[Pattern]:
    """Evidence-or-drop: a pattern without evidence is not a pattern."""
    return [p for p in patterns if p.evidence]


def read_watermark(path: Path) -> str | None:
    if path.exists():
        v = path.read_text(encoding="utf-8").strip()
        return v or None
    return None


def write_watermark(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def render_markdown(patterns: Sequence[Pattern], metric: int | None) -> str:
    out = ["# Learning patterns", "", f"Proof-gate metric (hallucination_counter): {metric}", "",
           f"Patterns: {len(patterns)}", ""]
    for p in patterns:
        out.append(f"## [{p.kind}] {p.signature}")
        out.append(f"- id={p.pattern_id} occurrences={p.occurrences} confidence={p.confidence} "
                   f"hint={p.proposed_layer_hint}")
        for e in p.evidence:
            out.append(f"  - `{e.source}` ({e.ref}): {e.quote}")
        out.append("")
    return "\n".join(out)


def emit(patterns: Sequence[Pattern], out_dir: Path, date_str: str, metric: int | None) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {"date": date_str, "proof_gate_metric": metric,
               "patterns": [p.to_dict() for p in patterns]}
    json_path = out_dir / f"{date_str}.json"
    md_path = out_dir / f"{date_str}.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(patterns, metric), encoding="utf-8")
    return json_path, md_path


def run(memory_dir: Path, out_dir: Path, date_str: str, *,
        tickets: Iterable | None = None, since: str | None = None) -> dict:
    """Core orchestration. Read-only except writes under out_dir + watermark."""
    md = Path(memory_dir)
    patterns: list[Pattern] = []
    patterns += parse_stop_audit(_read(md / "stop_hook_audit.txt"), since)
    patterns += parse_hallucination_warnings(_read(md / "hallucination_warnings.txt"), since)
    patterns += parse_completion_log(_read(md / "subagent_completion_log.txt"), since)
    patterns += parse_transition_audit(_read(md / "lifecycle_transition_audit.txt"), since)
    if tickets is not None:
        patterns += mine_tickets(tickets, since)
    patterns = finalize(patterns)

    counter_raw = _read(md / "hallucination_counter.txt").strip()
    metric = int(counter_raw) if counter_raw.isdigit() else None

    json_path, md_path = emit(patterns, Path(out_dir), date_str, metric)
    write_watermark(Path(out_dir) / ".watermark", date_str)
    return {"patterns": len(patterns), "json": str(json_path), "md": str(md_path), "metric": metric}


def _load_closed_tickets(limit: int = 1000) -> list:  # pragma: no cover - live Supabase I/O
    """Live closed-ticket source for the CLI. Unreachable in unit tests (real DB);
    watermark filtering happens client-side in `mine_tickets`."""
    from tools.ticketing import default_client
    return default_client().query_tickets(status="closed", limit=limit)


def main(argv: Sequence[str] | None = None) -> int:
    repo = Path(__file__).resolve().parents[2]
    default_mem = Path.home() / ".claude" / "projects" / "c--Users-felix-Desktop-Orin" / "memory"
    ap = argparse.ArgumentParser(description="WQ-INTEL-A1 telemetry miner (read-only)")
    ap.add_argument("--since", default=None, help="ISO timestamp; mine entries at/after this")
    ap.add_argument("--memory-dir", default=str(default_mem))
    ap.add_argument("--out-dir", default=str(repo / "team" / "learning" / "patterns"))
    ap.add_argument("--date", default=None, help="output basename (default: max ts or 'latest')")
    ap.add_argument("--mine-tickets", action="store_true",
                    help="also mine live closed tickets (hits Supabase)")
    args = ap.parse_args(argv)

    since = args.since or read_watermark(Path(args.out_dir) / ".watermark")
    date_str = args.date or "latest"
    tickets = _load_closed_tickets() if args.mine_tickets else None  # pragma: no cover - flag glue
    result = run(Path(args.memory_dir), Path(args.out_dir), date_str, tickets=tickets, since=since)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
