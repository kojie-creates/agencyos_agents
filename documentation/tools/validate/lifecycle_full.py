#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:  # pragma: no cover - script import guard
    sys.path.insert(0, str(REPO_ROOT))


REQUIRED_EDGES = (
    ("product_steward", "architect"),
    ("architect", "engineering"),
    ("engineering", "qa_tester"),
    ("qa_tester", "runtime_truth_keeper"),
    ("runtime_truth_keeper", "product_steward"),
    ("product_steward", "closed"),
)


def _normalize(value: str | None) -> str:
    return (value or "").strip().lower()


def _edge_set(handoffs: list[Any]) -> set[tuple[str, str]]:
    edges: set[tuple[str, str]] = set()
    for h in handoffs or []:
        edges.add((_normalize(getattr(h, "from_stage", None)), _normalize(getattr(h, "to_stage", None))))
    return edges


def check_ticket(wq_id: str, client_factory: Callable[[], Any] | None = None) -> int:
    if client_factory is None:
        from tools.ticketing import default_client
        client_factory = default_client

    try:
        client = client_factory()
        ticket = client.get_ticket(wq_id)
    except Exception:
        return 20

    if ticket is None:
        return 10

    metadata = getattr(ticket, "metadata", None) or {}
    if metadata.get("split_allowed") and not metadata.get("split_approved_by"):
        return 18

    if metadata.get("ticket_type") == "parent_track":
        return _check_parent_track(client, wq_id, metadata)

    try:
        handoffs = client.list_handoffs(wq_id)
    except Exception:
        return 20

    edges = _edge_set(handoffs)
    for index, edge in enumerate(REQUIRED_EDGES, start=12):
        if edge not in edges:
            return index

    return 0


def _check_parent_track(client: Any, wq_id: str, metadata: dict) -> int:
    """Parent-track closure path (WQ-UNI-3547).

    A ticket marked ``metadata.ticket_type == "parent_track"`` is closeable
    when every declared child wq_id passes ``ticket-final-state`` and the
    parent itself carries a ``product_steward -> closed`` handoff. Normal
    implementation tickets are unaffected.
    """
    children = metadata.get("parent_track_children")
    if not isinstance(children, list) or not children:
        return 30
    seen: set[str] = set()
    normalized: list[str] = []
    for raw in children:
        if not isinstance(raw, str):
            return 30
        cid = raw.strip()
        if not cid or cid in seen:
            return 30
        seen.add(cid)
        normalized.append(cid)

    from tools.validate import ticket_final_state

    for cid in normalized:
        fs = ticket_final_state.check_ticket(
            cid, client_factory=lambda c=client: c
        )
        if not fs.ok:
            return 31

    try:
        handoffs = client.list_handoffs(wq_id)
    except Exception:  # pragma: no cover - defensive parity with normal-flow swallow above
        return 20

    if ("product_steward", "closed") not in _edge_set(handoffs):
        return 32

    return 0


def _explain(rc: int, wq_id: str) -> str:
    messages = {
        0: f"PASS: {wq_id} has full canonical lifecycle evidence",
        10: f"FAIL: ticket {wq_id} not found",
        12: "FAIL: missing Product Steward -> Architect handoff",
        13: "FAIL: missing Architect -> Engineering handoff",
        14: "FAIL: missing Engineering -> QA handoff",
        15: "FAIL: missing QA -> Runtime Truth Keeper handoff",
        16: "FAIL: missing Runtime Truth Keeper -> Product Steward handoff",
        17: "FAIL: missing Product Steward -> closed closure handoff",
        18: "FAIL: split_allowed is true without split_approved_by",
        20: f"FAIL: ticket backend unreachable while checking {wq_id}",
        30: (
            "FAIL: parent_track metadata.parent_track_children must be a "
            "non-empty list of unique wq_id strings"
        ),
        31: (
            "FAIL: parent_track child fails ticket-final-state (see "
            "ticket-final-state output per child for detail)"
        ),
        32: "FAIL: parent_track missing Product Steward -> closed handoff",
    }
    return messages.get(rc, f"FAIL: unknown lifecycle-full exit code {rc}")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print("Usage: lifecycle_full.py <WQ-UNI-NNNN>")
        return 1
    wq_id = argv[0].strip()
    rc = check_ticket(wq_id)
    print(_explain(rc, wq_id))
    return rc


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
