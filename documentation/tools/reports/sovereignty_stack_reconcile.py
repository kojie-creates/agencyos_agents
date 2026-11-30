#!/usr/bin/env python3
"""Sovereignty Stack ticket reconciliation report.

WQ-UNI-3385 REQ-3385-005. Pulls live open + deferred tickets from
Supabase and groups them into Sovereignty Stack nodes plus
operational/marketing/fundraising/partnership/meta buckets.

Used to regenerate §7.2 of ``docs/sovereignty_stack_maturity.md``.
Node assignment is heuristic (title keyword matching); manual
overrides go in the doc, not in this script.

Usage:
    python tools/reports/sovereignty_stack_reconcile.py
    python tools/reports/sovereignty_stack_reconcile.py --format json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from typing import Iterable


# Heuristic node-classifier. Order matters: first match wins.
_NODE_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("meta", ("sovereignty stack",)),
    ("operational", (
        "coverage backfill", "monitoring baseline", "handoff persistence",
        "deployment pipeline", "monolithic", "resilience testing",
        "canary", "rollback", "runpack",
    )),
    ("partnership", ("roopa", "indigenous data", "medical app integration")),
    ("fundraising", ("investor", "sbir", "grant path", "community target")),
    ("marketing", (
        "deck", "post", "demo script", "screenshot", "follow-up template",
        "shutdown policy", "comment ", "dm ", "persona post", "proof post",
        "content calendar", "youtube", "image asset", "marketing",
        "positioning", "use cases", "pricing", "adoption tiers",
        "operator mental", "dashboard state", "trust receipts for marketing",
        "evidence + authority", "capture table", "measurement framework",
    )),
    # Sovereignty stack nodes (1-7)
    ("governance", (
        "scope exception", "emergency halt", "compliance", "cbom",
        "framework expansion", "enforcement",
    )),
    ("sovereignty", (
        "sovereign llm", "multi-jurisdiction", "topology",
    )),
    ("agency", ("delegation", "authority chain", "agent registry")),
    ("liability", ("incident", "attribution", "counterfactual proof")),
    ("negotiation", ("negotiation protocol", "message catalog")),
    ("memory", (
        "trust receipt", "drift_alert", "drift detector", "chain rotation",
        "witness chain", "sqlite", "jsonl", "archival",
    )),
    ("reflection", (
        "monitor verification", "second-order", "reflection gate",
        "system integrity assurance",
    )),
]


_BUCKET_LABELS: dict[str, str] = {
    "governance": "Governance (1)",
    "sovereignty": "Sovereignty (2)",
    "agency": "Agency (3)",
    "liability": "Liability (4)",
    "negotiation": "Negotiation (5)",
    "memory": "Memory (6)",
    "reflection": "Reflection (7)",
    "operational": "Operational / infra debt",
    "partnership": "Partnership",
    "fundraising": "Fundraising",
    "marketing": "Marketing / outreach",
    "meta": "Meta (no node)",
    "unassigned": "Unassigned",
}


def classify(title: str) -> str:
    """Return the bucket key for a ticket title using heuristic rules."""
    t = (title or "").lower()
    for bucket, keywords in _NODE_RULES:
        for kw in keywords:
            if kw in t:
                return bucket
    return "unassigned"


def reconcile() -> dict:
    """Pull live open + deferred tickets and group them."""
    from tools.ticketing import default_client  # noqa: PLC0415

    client = default_client()
    rows = client.query_tickets(status="open") + client.query_tickets(
        status="deferred"
    )
    grouped: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        d = r.__dict__
        bucket = classify(d.get("title") or "")
        grouped[bucket].append({
            "wq_id": d["wq_id"],
            "title": d.get("title") or "",
            "status": d.get("status"),
            "stage": d.get("stage"),
            "priority": d.get("priority"),
        })
    return {
        "total": len(rows),
        "buckets": {k: grouped.get(k, []) for k in _BUCKET_LABELS},
    }


def render_text(report: dict) -> str:
    lines: list[str] = []
    lines.append(f"Sovereignty Stack reconciliation — {report['total']} open + deferred tickets")
    lines.append("")
    for bucket, entries in report["buckets"].items():
        if not entries:
            continue
        label = _BUCKET_LABELS[bucket]
        lines.append(f"### {label} ({len(entries)})")
        for e in sorted(entries, key=lambda x: x["wq_id"]):
            pri = e.get("priority") or "-"
            stg = (e.get("stage") or "?")[:14]
            lines.append(f"  {pri:<6} {e['wq_id']:<14} [{e['status'][:3]}/{stg}] {e['title'][:75]}")
        lines.append("")
    return "\n".join(lines)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--format", choices=("text", "json"), default="text"
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    report = reconcile()
    if args.format == "json":
        print(json.dumps(report, indent=2, default=str))
    else:
        print(render_text(report))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
