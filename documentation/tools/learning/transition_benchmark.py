"""WQ-INTEL-A5 transition benchmark — measures lifecycle gate friction.

Counts the gate rejections a caller hits taking the product_steward -> architect
transition the NAIVE way (discover each prerequisite by trial-and-error) vs the
CHEATSHEET way (correct note -> record_handoff with full evidence -> update_ticket).

The codified cheatsheet rule moves this metric to 0. Reproducible against the live gates
(the rejections are real); the live `main()` uses throwaway tickets. The counting core is
pure and unit-tested with a fake client.
"""
from __future__ import annotations

import argparse
import json

# Full, correct ps->architect handoff evidence (the cheatsheet content, in code form).
FULL_EVIDENCE = {
    "evidence": {
        "handoff_doc": "team/handoffs/BENCH_architect_design.md",
        "routing_summary": "benchmark",
        "target_files": ["bench.py"],
        "tool_uses": 1,
    }
}


def naive_attempt(client, wq_id: str) -> int:
    """Drive ps->architect by trial-and-error; return the number of gate rejections.

    A naive caller discovers the 3 prerequisites one rejection at a time, in order:
    (1) required note, (2) handoffs row, (3) handoff evidence schema."""
    rejections = 0
    # gate 1: bare update -> "no ps_routing note"
    try:
        client.update_ticket(wq_id, stage="architect", current_owner="architect")
        return rejections
    except Exception:
        rejections += 1
    client.append_note(wq_id, body="auto", author="bench", kind="ps_routing")
    # gate 2: update -> "no handoffs row"
    try:
        client.update_ticket(wq_id, stage="architect", current_owner="architect")
        return rejections
    except Exception:
        rejections += 1
    # gate 3: naive tries a bare handoff -> "evidence missing"
    try:
        client.record_handoff(wq_id, from_stage="product_steward", to_stage="architect",
                              packet={}, created_by="bench")
    except Exception:
        rejections += 1
    # now informed: full evidence handoff, then the transition succeeds
    client.record_handoff(wq_id, from_stage="product_steward", to_stage="architect",
                          packet=FULL_EVIDENCE, from_owner="ps", to_owner="architect",
                          created_by="bench")
    try:
        client.update_ticket(wq_id, stage="architect", current_owner="architect")
    except Exception:
        rejections += 1
    return rejections


def cheatsheet_attempt(client, wq_id: str) -> int:
    """Front-load every prerequisite in the correct order; expect 0 rejections."""
    rejections = 0
    client.append_note(wq_id, body="routing", author="bench", kind="ps_routing")
    client.record_handoff(wq_id, from_stage="product_steward", to_stage="architect",
                          packet=FULL_EVIDENCE, from_owner="ps", to_owner="architect",
                          created_by="bench")
    try:
        client.update_ticket(wq_id, stage="architect", current_owner="architect")
    except Exception:
        rejections += 1
    return rejections


def main(argv=None) -> int:  # pragma: no cover - live Supabase I/O
    ap = argparse.ArgumentParser(description="WQ-INTEL-A5 transition friction benchmark")
    ap.add_argument("--naive-id", default="MOCK-A5BENCH-NAIVE")
    ap.add_argument("--cheat-id", default="MOCK-A5BENCH-CHEAT")
    args = ap.parse_args(argv)
    from tools.ticketing import default_client
    c = default_client()
    for wq in (args.naive_id, args.cheat_id):
        try:
            c.create_ticket(wq, "A5 benchmark throwaway", stage="product_steward",
                            status="open", current_owner="product-steward")
        except Exception:
            pass
    naive = naive_attempt(c, args.naive_id)
    cheat = cheatsheet_attempt(c, args.cheat_id)
    print(json.dumps({"naive_rejections": naive, "cheatsheet_rejections": cheat}, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
