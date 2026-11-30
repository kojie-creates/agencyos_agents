#!/usr/bin/env python3
"""Closure-time gate: verify handoff row count for a wq_id meets minimum.

WQ-UNI-3382. Prevents closure when the Supabase handoff trail is
incomplete. Memory anchor: project_handoff_persistence_drift.md.

Usage:
    python tools/validate/handoff_persistence_gate.py --wq-id WQ-UNI-NNNN
    python tools/validate/handoff_persistence_gate.py --wq-id WQ-UNI-NNNN --min 4

Exit codes:
    0 — handoff count >= min (default min=1, i.e. at least one row)
    1 — handoff count < min OR backend error

This is a soft gate: it does NOT enumerate which stages are missing,
only whether the count meets the floor. Use ``--list`` to print the
stage transitions actually persisted for diagnostic purposes.
"""
from __future__ import annotations

import argparse
import sys


def gate(wq_id: str, *, minimum: int = 1, show_list: bool = False) -> int:
    from tools.ticketing import default_client  # noqa: PLC0415

    client = default_client()
    handoffs = client.list_handoffs(wq_id)
    count = len(handoffs)

    if show_list:
        if not handoffs:
            print(f"[handoff-gate] {wq_id}: 0 handoffs persisted")
        else:
            print(f"[handoff-gate] {wq_id}: {count} handoff(s) persisted")
            for h in handoffs:
                print(f"  - id={h.id} {h.from_stage or '-'} -> {h.to_stage} "
                      f"({h.created_at.isoformat()})")

    if count < minimum:
        print(
            f"[handoff-gate] FAIL: {wq_id} has {count} handoff(s); "
            f"required minimum is {minimum}",
            file=sys.stderr,
        )
        return 1
    print(f"[handoff-gate] OK: {wq_id} has {count} handoff(s) (>= {minimum})")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wq-id", required=True, help="Ticket id, e.g. WQ-UNI-3382")
    parser.add_argument(
        "--min",
        type=int,
        default=1,
        help="Minimum required handoff count (default: 1)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="Print persisted handoff stage transitions for diagnostics",
    )
    args = parser.parse_args()
    return gate(args.wq_id, minimum=args.min, show_list=args.list)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
