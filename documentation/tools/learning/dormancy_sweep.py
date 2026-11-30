"""WQ-CC-007 subagent dormancy sweep (read-only analysis).

Parses the SubagentStop completion log, attributes invocations to the registered
agent inventory, computes per-agent dormancy, and emits an auditable report plus
a decision matrix. Deletes nothing — retirement is a *recommendation*.

History/scope honesty:
- The WQ-CC-007 brief referenced an original sweep script, a CC-006 baseline
  report, and two named gates. None exist on disk (verified 2026-06-03). So the
  first real run (calendar-gated to 2026-06-25) is the *baseline*; a later run
  may pass --baseline to diff movement.
- Built-in agent types (Explore, Plan, general-purpose) appear in telemetry but
  are NOT registered agents; they are surfaced separately and never retired.
- Records with an empty `subagent=` field are 'unattributed' (pre-A1b-fix
  telemetry, or a stop with no agent_type). Counted, never attributed.
- 'never_seen' recommendations are only trustworthy once the telemetry window is
  itself >= the retire threshold; otherwise absence means "no data yet", not
  "dormant". The report states the window explicitly so the reader can judge.
"""
from __future__ import annotations

import argparse
import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Sequence

# Same line shape the miner consumes: "[ISO-ts] SubagentStop subagent=X tool_uses=N result_len=N".
_LINE = re.compile(
    r"^\[(?P<ts>[0-9T:\-]+)\] SubagentStop "
    r"subagent=(?P<agent>\S*) tool_uses=(?P<tu>\d+) result_len=(?P<rl>\d+)"
)
_FRONTMATTER_NAME = re.compile(r"^name:\s*(?P<name>\S+)\s*$", re.MULTILINE)

DEFAULT_THRESHOLD_DAYS = 30   # dormant flag
DEFAULT_RETIRE_DAYS = 90      # hard retire-candidate flag
DEFAULT_INVENTORY_DIRS = (
    ".claude/agents/agencyos",
    ".claude/agents/innerlight_team",
    ".claude/agents/marketing",
)


@dataclass(frozen=True)
class Record:
    ts: datetime
    agent: str          # "" == unattributed
    tool_uses: int
    result_len: int


@dataclass(frozen=True)
class AgentDormancy:
    name: str
    status: str             # active | dormant | stale | never_seen
    last_seen: date | None
    days_dormant: int | None
    sessions: int
    total_tool_uses: int
    recommendation: str     # keep | conditional | retire-candidate
    caveat: str             # "" unless the recommendation needs qualifying


def _parse_ts(raw: str) -> datetime | None:
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def parse_completion_log(text: str) -> tuple[list[Record], int]:
    """Return (records, malformed_count). Empty-agent rows are kept as unattributed."""
    records: list[Record] = []
    malformed = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = _LINE.match(line)
        if not m:
            malformed += 1
            continue
        ts = _parse_ts(m.group("ts"))
        if ts is None:
            malformed += 1
            continue
        records.append(
            Record(
                ts=ts,
                agent=m.group("agent"),
                tool_uses=int(m.group("tu")),
                result_len=int(m.group("rl")),
            )
        )
    return records, malformed


def load_agent_inventory(dirs: Sequence[str | Path]) -> dict[str, str]:
    """Map registered agent name (frontmatter `name:`) -> source path."""
    inventory: dict[str, str] = {}
    for d in dirs:
        p = Path(d)
        if not p.exists():
            continue
        for md in sorted(p.glob("*.md")):
            if md.name == "CLAUDE.md":
                continue
            m = _FRONTMATTER_NAME.search(md.read_text(encoding="utf-8", errors="replace"))
            name = m.group("name") if m else md.stem
            inventory[name] = str(md)
    return inventory


@dataclass(frozen=True)
class Attribution:
    sessions: int
    last_seen: datetime
    first_seen: datetime
    total_tool_uses: int


def attribute(records: Iterable[Record]) -> dict[str, Attribution]:
    """Group attributed (non-empty agent) records by agent name."""
    acc: dict[str, list[Record]] = {}
    for r in records:
        if not r.agent:
            continue
        acc.setdefault(r.agent, []).append(r)
    out: dict[str, Attribution] = {}
    for name, rows in acc.items():
        ts = [r.ts for r in rows]
        out[name] = Attribution(
            sessions=len(rows),
            last_seen=max(ts),
            first_seen=min(ts),
            total_tool_uses=sum(r.tool_uses for r in rows),
        )
    return out


def telemetry_window_days(records: Sequence[Record], as_of: date) -> int:
    """Days from earliest *attributed* record to as_of. 0 if none attributed."""
    attributed = [r for r in records if r.agent]
    if not attributed:
        return 0
    earliest = min(r.ts for r in attributed).date()
    return (as_of - earliest).days


def compute_dormancy(
    inventory: dict[str, str],
    attributions: dict[str, Attribution],
    as_of: date,
    *,
    threshold_days: int = DEFAULT_THRESHOLD_DAYS,
    retire_days: int = DEFAULT_RETIRE_DAYS,
    window_days: int = 0,
) -> list[AgentDormancy]:
    rows: list[AgentDormancy] = []
    window_trustworthy = window_days >= retire_days
    for name in sorted(inventory):
        attr = attributions.get(name)
        if attr is None:
            caveat = "" if window_trustworthy else (
                f"telemetry window {window_days}d < retire threshold {retire_days}d "
                "— absence is 'no data yet', not confirmed dormant"
            )
            rows.append(
                AgentDormancy(
                    name=name, status="never_seen", last_seen=None, days_dormant=None,
                    sessions=0, total_tool_uses=0,
                    recommendation="retire-candidate", caveat=caveat,
                )
            )
            continue
        last = attr.last_seen.date()
        days = (as_of - last).days
        if days >= retire_days:
            status, rec = "stale", "retire-candidate"
        elif days >= threshold_days:
            status, rec = "dormant", "conditional"
        else:
            status, rec = "active", "keep"
        rows.append(
            AgentDormancy(
                name=name, status=status, last_seen=last, days_dormant=days,
                sessions=attr.sessions, total_tool_uses=attr.total_tool_uses,
                recommendation=rec, caveat="",
            )
        )
    return rows


def render_matrix_csv(rows: Sequence[AgentDormancy]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([
        "agent", "status", "last_seen", "days_dormant",
        "sessions", "total_tool_uses", "recommendation", "caveat",
    ])
    for r in rows:
        w.writerow([
            r.name, r.status,
            r.last_seen.isoformat() if r.last_seen else "",
            "" if r.days_dormant is None else r.days_dormant,
            r.sessions, r.total_tool_uses, r.recommendation, r.caveat,
        ])
    return buf.getvalue()


def render_report(
    rows: Sequence[AgentDormancy],
    *,
    as_of: date,
    threshold_days: int,
    retire_days: int,
    window_days: int,
    total_records: int,
    attributed_records: int,
    unattributed_records: int,
    malformed: int,
    builtin_types: dict[str, int],
) -> str:
    by_status: dict[str, int] = {}
    for r in rows:
        by_status[r.status] = by_status.get(r.status, 0) + 1
    lines: list[str] = []
    lines.append(f"# Subagent Dormancy Sweep — {as_of.isoformat()}")
    lines.append("")
    lines.append(f"- Telemetry records: {total_records} "
                 f"(attributed {attributed_records}, unattributed {unattributed_records}, "
                 f"malformed {malformed})")
    lines.append(f"- Telemetry window (attributed): {window_days} days")
    lines.append(f"- Thresholds: dormant >= {threshold_days}d, retire-candidate >= {retire_days}d")
    if window_days < retire_days:
        lines.append(f"- **Window caveat:** {window_days}d < {retire_days}d retire threshold. "
                     "`never_seen` rows mean 'no data yet', not confirmed dormant.")
    lines.append("")
    lines.append("## Inventory status")
    for status in ("active", "dormant", "stale", "never_seen"):
        if status in by_status:
            lines.append(f"- {status}: {by_status[status]}")
    lines.append("")
    if builtin_types:
        lines.append("## Built-in agent types (not registered — never retired)")
        for name, n in sorted(builtin_types.items()):
            lines.append(f"- {name or '(unattributed)'}: {n} record(s)")
        lines.append("")
    lines.append("## Per-agent")
    lines.append("| agent | status | last_seen | days_dormant | sessions | tool_uses | recommendation |")
    lines.append("|---|---|---|---|---|---|---|")
    for r in rows:
        lines.append(
            f"| {r.name} | {r.status} | {r.last_seen.isoformat() if r.last_seen else '—'} "
            f"| {'—' if r.days_dormant is None else r.days_dormant} | {r.sessions} "
            f"| {r.total_tool_uses} | {r.recommendation} |"
        )
    lines.append("")
    return "\n".join(lines)


def diff_baseline(prev_csv: str, current: Sequence[AgentDormancy]) -> dict[str, list[str]]:
    """Compare a prior matrix CSV to current rows. Reports movement only."""
    prev: dict[str, str] = {}
    reader = csv.DictReader(io.StringIO(prev_csv))
    for row in reader:
        prev[row["agent"]] = row["status"]
    newly_dormant, returned_to_use = [], []
    for r in current:
        was = prev.get(r.name)
        if was is None:
            continue
        was_active = was == "active"
        now_active = r.status == "active"
        if was_active and not now_active:
            newly_dormant.append(r.name)
        elif not was_active and now_active:
            returned_to_use.append(r.name)
    return {"newly_dormant": sorted(newly_dormant), "returned_to_use": sorted(returned_to_use)}


def run(
    *,
    telemetry_path: str | Path,
    inventory_dirs: Sequence[str | Path] = DEFAULT_INVENTORY_DIRS,
    out_dir: str | Path = "team/dormancy_audit",
    as_of: date,
    threshold_days: int = DEFAULT_THRESHOLD_DAYS,
    retire_days: int = DEFAULT_RETIRE_DAYS,
    baseline_path: str | Path | None = None,
    dry_run: bool = False,
) -> dict:
    text = Path(telemetry_path).read_text(encoding="utf-8", errors="replace")
    records, malformed = parse_completion_log(text)
    inventory = load_agent_inventory(inventory_dirs)
    attributions = attribute(records)
    window = telemetry_window_days(records, as_of)
    rows = compute_dormancy(
        inventory, attributions, as_of,
        threshold_days=threshold_days, retire_days=retire_days, window_days=window,
    )

    # Built-in / unregistered types seen in telemetry (not in inventory).
    builtin: dict[str, int] = {}
    for name, attr in attributions.items():
        if name not in inventory:
            builtin[name] = attr.sessions
    unattributed = sum(1 for r in records if not r.agent)
    attributed = len(records) - unattributed

    report = render_report(
        rows, as_of=as_of, threshold_days=threshold_days, retire_days=retire_days,
        window_days=window, total_records=len(records), attributed_records=attributed,
        unattributed_records=unattributed, malformed=malformed, builtin_types=builtin,
    )
    matrix = render_matrix_csv(rows)

    diff = None
    if baseline_path and Path(baseline_path).exists():
        diff = diff_baseline(Path(baseline_path).read_text(encoding="utf-8"), rows)

    result = {
        "as_of": as_of.isoformat(),
        "window_days": window,
        "records": len(records),
        "attributed": attributed,
        "unattributed": unattributed,
        "malformed": malformed,
        "inventory": len(inventory),
        "rows": rows,
        "report": report,
        "matrix": matrix,
        "builtin": builtin,
        "diff": diff,
        "written": [],
    }
    if dry_run:
        return result

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = as_of.isoformat()
    report_path = out / f"WQ-CC-007_dormancy_report_{stamp}.md"
    matrix_path = out / f"WQ-CC-007_retirement_decisions_{stamp}.csv"
    report_path.write_text(report, encoding="utf-8")
    matrix_path.write_text(matrix, encoding="utf-8")
    result["written"] = [str(report_path), str(matrix_path)]
    return result


def _parse_as_of(raw: str | None) -> date:
    if not raw:
        return datetime.now().date()
    return date.fromisoformat(raw)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Subagent dormancy sweep (WQ-CC-007).")
    ap.add_argument("--telemetry", required=True, help="path to subagent_completion_log.txt")
    ap.add_argument("--inventory-dir", action="append", dest="inventory_dirs",
                    help="agent inventory dir (repeatable); defaults to the three agent dirs")
    ap.add_argument("--out-dir", default="team/dormancy_audit")
    ap.add_argument("--as-of", default=None, help="YYYY-MM-DD; defaults to today")
    ap.add_argument("--threshold-days", type=int, default=DEFAULT_THRESHOLD_DAYS)
    ap.add_argument("--retire-days", type=int, default=DEFAULT_RETIRE_DAYS)
    ap.add_argument("--baseline", default=None, help="prior matrix CSV to diff against")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    res = run(
        telemetry_path=args.telemetry,
        inventory_dirs=args.inventory_dirs or DEFAULT_INVENTORY_DIRS,
        out_dir=args.out_dir,
        as_of=_parse_as_of(args.as_of),
        threshold_days=args.threshold_days,
        retire_days=args.retire_days,
        baseline_path=args.baseline,
        dry_run=args.dry_run,
    )
    print(f"as_of={res['as_of']} window={res['window_days']}d records={res['records']} "
          f"(attributed={res['attributed']} unattributed={res['unattributed']} "
          f"malformed={res['malformed']}) inventory={res['inventory']}")
    counts: dict[str, int] = {}
    for r in res["rows"]:
        counts[r.status] = counts.get(r.status, 0) + 1
    print("status:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    if res["builtin"]:
        print("builtin/unregistered:", ", ".join(f"{k or '(blank)'}={v}" for k, v in sorted(res["builtin"].items())))
    if res["diff"] is not None:
        print("diff vs baseline:", res["diff"])
    if res["written"]:
        print("written:", *res["written"])
    else:
        print("dry-run — no files written")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
