#!/usr/bin/env python3
"""Pre-commit lifecycle gate core.

Used by `tools/validate/run_gate.py pre-commit <wq_id>` and (indirectly)
by `tools/git-hooks/pre_commit_lifecycle.py`. Verifies that a cited
WQ ticket has progressed far enough through the lifecycle to legitimize
code commits on gated paths.

Exit code contract (REQ-3430-004), per design §3.3:
  0   PASS — stage in accepted set AND both required handoff rows exist
  10  ticket not found
  11  stage too early
  12  architect handoff row missing
  13  engineering handoff row missing
  20  Supabase unreachable / transient error
"""
from __future__ import annotations

import sys
import time
from typing import Any, Callable

# Stages that legitimize a commit on gated paths.
# Closed is accepted because re-opens / doc follow-ups may commit after closure.
ACCEPTED_STAGES = {"engineering", "qa", "truth-keeper", "truth_keeper", "closed"}


def _normalize_stage(stage: str | None) -> str:
    if not stage:
        return ""
    return stage.strip().lower().replace("_", "-")


def check_ticket(
    wq_id: str,
    client_factory: Callable[[], Any] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Return an exit code per the contract above.

    ``client_factory`` is injectable for tests. ``sleep`` is injectable for
    the single re-fetch race-window handling (§3.7).
    """
    if client_factory is None:
        from tools.ticketing import default_client
        client_factory = default_client

    try:
        client = client_factory()
    except Exception:
        return 20

    try:
        ticket = client.get_ticket(wq_id)
    except Exception:
        return 20
    if ticket is None:
        return 10

    stage = _normalize_stage(getattr(ticket, "stage", None))
    if stage not in ACCEPTED_STAGES:
        return 11

    try:
        handoffs = client.list_handoffs(wq_id)
    except Exception:
        return 20

    rc = _evaluate_handoffs(handoffs)
    if rc == 0:
        return 0

    # Race window (§3.7): single re-fetch with 250ms sleep.
    sleep(0.25)
    try:
        handoffs = client.list_handoffs(wq_id)
    except Exception:
        return 20
    return _evaluate_handoffs(handoffs)


def _evaluate_handoffs(handoffs: list[Any]) -> int:
    """Return 0 if both architect and engineering rows exist, else 12 or 13."""
    architect_seen = False
    engineering_seen = False
    for h in handoffs or []:
        from_stage = _normalize_stage(getattr(h, "from_stage", None))
        to_stage = _normalize_stage(getattr(h, "to_stage", None))
        if from_stage == "architect" or to_stage == "engineering":
            architect_seen = True
        if from_stage == "engineering" or to_stage == "qa":
            engineering_seen = True
    if not architect_seen:
        return 12
    if not engineering_seen:
        return 13
    return 0


def _explain(rc: int, wq_id: str) -> str:
    table = {
        0:  f"PASS: {wq_id} has architect + engineering handoffs and stage is accepted",
        10: f"FAIL: ticket {wq_id} not found in work queue",
        11: f"FAIL: ticket {wq_id} stage is too early (need engineering/qa/truth-keeper/closed)",
        12: f"FAIL: ticket {wq_id} is missing the architect handoff row",
        13: f"FAIL: ticket {wq_id} is missing the engineering handoff row",
        20: f"FAIL: Supabase unreachable while checking {wq_id} (transient)",
    }
    return table.get(rc, f"FAIL: unknown exit code {rc} for {wq_id}")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print("Usage: pre_commit_lifecycle.py <WQ-UNI-NNNN>")
        return 1
    wq_id = argv[0].strip()
    rc = check_ticket(wq_id)
    print(_explain(rc, wq_id))
    return rc


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
