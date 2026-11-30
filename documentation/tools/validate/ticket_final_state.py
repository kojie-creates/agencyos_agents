#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:  # pragma: no cover - script import guard
    sys.path.insert(0, str(REPO_ROOT))


@dataclass(frozen=True)
class FinalStateResult:
    ok: bool
    readback: str
    issues: list[str]


def _norm(value: Any) -> str:
    return str(value or "").strip().lower()


def _has_edge(handoffs: list[Any], from_stage: str, to_stage: str) -> bool:
    for handoff in handoffs or []:
        if (
            _norm(getattr(handoff, "from_stage", None)) == from_stage
            and _norm(getattr(handoff, "to_stage", None)) == to_stage
        ):
            return True
    return False


def check_ticket(
    wq_id: str,
    *,
    client_factory: Callable[[], Any] | None = None,
) -> FinalStateResult:
    if client_factory is None:
        from tools.ticketing import default_client

        client_factory = default_client

    try:
        client = client_factory()
        ticket = client.get_ticket(wq_id)
    except Exception as exc:
        return FinalStateResult(False, f"ticket {wq_id} readback failed", [str(exc)])

    if ticket is None:
        return FinalStateResult(False, f"ticket {wq_id} not found", ["ticket not found"])

    status = getattr(ticket, "status", None)
    stage = getattr(ticket, "stage", None)
    current_owner = getattr(ticket, "current_owner", None)
    closed_at = getattr(ticket, "closed_at", None)
    readback = (
        f"ticket {wq_id} status={status} stage={stage} "
        f"current_owner={current_owner} closed_at={closed_at}"
    )

    issues: list[str] = []
    if _norm(status) != "closed":
        issues.append("status must be closed")
    if _norm(stage) != "closed":
        issues.append("stage must be closed")
    if _norm(current_owner) != "product_steward":
        issues.append("current_owner must be product_steward")
    if not closed_at:
        issues.append("closed_at must be non-empty")

    try:
        handoffs = client.list_handoffs(wq_id)
    except Exception as exc:
        issues.append(f"handoffs unreadable: {exc}")
        handoffs = []

    if not _has_edge(handoffs, "product_steward", "closed"):
        issues.append("missing Product Steward -> closed handoff")

    return FinalStateResult(not issues, readback, issues)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate final closed ticket state.")
    parser.add_argument("wq_id", help="Ticket id, e.g. WQ-UNI-3521")
    args = parser.parse_args(argv)

    result = check_ticket(args.wq_id)
    print(result.readback)
    if result.ok:
        print("[ticket-final-state] PASS")
        return 0

    print("[ticket-final-state] FAIL")
    for issue in result.issues:
        print(f"  - {issue}")
    return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
