"""Read-only observability dashboard against the Supabase tickets table.

Shows mid-flight tickets: wq_id, stage, current_owner, and duration in
stage.  Refreshes on a configurable interval.  No mutations.

Usage:
  python -m tools.watch_tickets                  # dashboard (default)
  python -m tools.watch_tickets --limit 10       # limit to 10 tickets
  python -m tools.watch_tickets --poll 30        # refresh every 30s (default 5)
  python -m tools.watch_tickets WQ-UNI-018       # watch specific tickets
  python -m tools.watch_tickets --diff            # show state changes (original behaviour)

Environment:
  WATCH_POLL_SECONDS    default poll interval (overridden by --poll)
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from datetime import datetime, timezone

from tools.ticketing import default_client

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

_DURATION_UNITS: list[tuple[str, int]] = [
    ("d", 86400),
    ("h", 3600),
    ("m", 60),
    ("s", 1),
]


def _duration_str(seconds: int) -> str:
    """Format ``seconds`` as a human-readable duration string.

    Examples
    --------
    >>> _duration_str(0)
    '0s'
    >>> _duration_str(3723)
    '1h 2m 3s'
    """
    parts: list[str] = []
    remaining = seconds
    for label, size in _DURATION_UNITS:
        if remaining >= size:
            count = remaining // size
            remaining -= count * size
            parts.append(f"{count}{label}")
    return " ".join(parts) if parts else "0s"


def _stage_duration(ticket) -> str:
    """Return duration the ticket has been in its current stage.

    Uses ``updated_at`` as a proxy for "last stage transition time".
    """
    if ticket.updated_at is None:
        return "?"
    now = datetime.now(timezone.utc)
    delta = now - ticket.updated_at
    return _duration_str(int(delta.total_seconds()))


# ---------------------------------------------------------------------------
# dashboard renderer
# ---------------------------------------------------------------------------

_DASHBOARD_HEADER = (
    f"{'wq_id':<16}  {'stage':<24}  {'owner':<20}  {'duration':<10}  status"
)
_DASHBOARD_RULE = "-" * len(_DASHBOARD_HEADER)


def _dashboard_line(ticket) -> str:
    dur = _stage_duration(ticket)
    stage = ticket.stage or "-"
    owner = ticket.current_owner or "-"
    status = ticket.status or "-"
    return (
        f"{ticket.wq_id:<16}  {stage:<24}  {owner:<20}  {dur:<10}  {status}"
    )


def render_dashboard(tickets: list) -> list[str]:
    """Return a list of lines suitable for printing as a dashboard table."""
    lines = [
        _DASHBOARD_HEADER,
        _DASHBOARD_RULE,
    ]
    for t in sorted(tickets, key=lambda x: x.wq_id or ""):
        lines.append(_dashboard_line(t))
    return lines


def print_dashboard(tickets: list) -> None:
    """Print the dashboard table, clearing the terminal first."""
    lines = render_dashboard(tickets)
    ncols = shutil.get_terminal_size((80, 20)).columns
    banner = f" WQ-PIPE-06 Dashboard ".center(ncols, "=")
    print(f"\n{banner}", flush=True)
    for line in lines:
        print(line, flush=True)


# ---------------------------------------------------------------------------
# resolve watched tickets
# ---------------------------------------------------------------------------


def resolve_watched(client, explicit_ids, limit):
    if explicit_ids:
        return list(explicit_ids)
    tickets = client.query_tickets(status="open", limit=limit)
    return sorted(t.wq_id for t in tickets)


# ---------------------------------------------------------------------------
# snapshot / diff (original diff-watcher mode)
# ---------------------------------------------------------------------------


def snapshot(client, watched):
    result = {}
    for wq_id in watched:
        t = client.get_ticket(wq_id)
        if t is None:
            result[wq_id] = None
        else:
            result[wq_id] = (t.stage, t.current_owner, t.status)
    return result


def ts():
    return datetime.now().strftime("%H:%M:%S")


def print_initial(state):
    print(f"[{ts()}] initial state ({len(state)} tickets):")
    print(f"  {'wq_id':<12}  {'stage':<22}  {'owner':<24}  status")
    print(f"  {'-'*12}  {'-'*22}  {'-'*24}  {'-'*6}")
    for wq_id, v in state.items():
        if v is None:
            print(f"  {wq_id:<12}  <missing>")
        else:
            stage, owner, status = v
            print(f"  {wq_id:<12}  {stage:<22}  {(owner or '-'):<24}  {status}")
    print()


def diff(prev, curr, watched):
    changes = []
    for wq_id in watched:
        p, c = prev.get(wq_id), curr.get(wq_id)
        if p == c:
            continue
        if p is None:
            changes.append(f"{wq_id}: appeared -> {c}")
        elif c is None:
            changes.append(f"{wq_id}: disappeared (was {p})")
        else:
            (ps, po, pst), (cs, co, cst) = p, c
            fields = []
            if ps != cs:
                fields.append(f"stage {ps} -> {cs}")
            if po != co:
                fields.append(f"owner {po or '-'} -> {co or '-'}")
            if pst != cst:
                fields.append(f"status {pst} -> {cst}")
            changes.append(f"{wq_id}: " + "; ".join(fields))
    return changes


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def _get_poll_interval(args) -> int:
    """Resolve poll interval: CLI flag > env var > default (5)."""
    if args.poll != 5:
        return args.poll
    env_val = os.environ.get("WATCH_POLL_SECONDS")
    if env_val is not None:
        try:
            return int(env_val)
        except (ValueError, TypeError):
            pass
    return 5


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Watch ticket lifecycle transitions.")
    parser.add_argument(
        "wq_ids",
        nargs="*",
        help="Specific wq_ids to watch. If omitted, watches all open tickets.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max number of open tickets to watch (only when no wq_ids given).",
    )
    parser.add_argument(
        "--poll",
        type=int,
        default=5,
        help="Poll interval in seconds (default 5, overridable via WATCH_POLL_SECONDS).",
    )
    parser.add_argument(
        "--diff",
        action="store_true",
        default=False,
        help="Show state-change diffs (original watch mode) instead of dashboard.",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    poll_secs = _get_poll_interval(args)

    client = default_client()
    watched = resolve_watched(client, args.wq_ids, args.limit)
    if not watched:
        print("no tickets to watch.")
        return

    if args.diff:
        _run_diff_mode(client, watched, poll_secs)
    else:
        _run_dashboard_mode(client, watched, poll_secs)


def _run_dashboard_mode(client, watched, poll_secs: int) -> None:
    """Poll interval and re-print the dashboard."""
    try:
        while True:
            tickets = []
            for wq_id in watched:
                t = client.get_ticket(wq_id)
                if t is not None:
                    tickets.append(t)
            if tickets:
                print_dashboard(tickets)
            else:
                print("no open tickets found.")
            time.sleep(poll_secs)
    except KeyboardInterrupt:
        print("\nstopped.")


def _run_diff_mode(client, watched, poll_secs: int) -> None:
    """Original mode: snapshot then print state-change diffs."""
    prev = snapshot(client, watched)
    print_initial(prev)
    print(f"polling every {poll_secs}s. Ctrl+C to stop.\n")
    try:
        while True:
            time.sleep(poll_secs)
            curr = snapshot(client, watched)
            for line in diff(prev, curr, watched):
                print(f"[{ts()}] {line}")
            prev = curr
    except KeyboardInterrupt:
        print("\nstopped.")


if __name__ == "__main__":  # pragma: no cover — unreachable from pytest
    main()
