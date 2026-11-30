"""Build role handoff packets from ticket row + Supabase context.

Exposes one public function:
    build(ticket, client) -> dict

Architect decision 4:
    packet_builder.build(ticket, client) -> RoleHandoffPacket
    Reads ticket row, ticket.metadata, client.list_links(wq_id, direction='in'),
    client.list_handoffs(wq_id)[-1] if any. Returns dict matching role_handoff_schema.
"""
from __future__ import annotations

from typing import Any

from tools.ticketing.client import Ticket, TicketingClient


def build(ticket: Ticket, client: TicketingClient) -> dict[str, Any]:
    """Build a role handoff packet from *ticket* and its Supabase context.

    The returned dict follows ``role_handoff_schema``:

    .. code-block:: yaml

        signal: <str>
        primary_owner: <str>
        supporting_roles: [<str>, ...]
        task_goal: <str>
        inputs: [<str>, ...]
        constraints: [<str>, ...]
        excluded_scope: [<str>, ...]
        stop_condition: <str>
        handoff_to: <str>

    Parameters
    ----------
    ticket:
        The ticket to build a packet for.
    client:
        A live ``TicketingClient`` instance used to fetch linked context
        (links, latest handoff).

    Returns
    -------
    dict
        A JSON-compatible handoff packet.
    """
    meta = ticket.metadata or {}
    signal = meta.get("signal", "implementation")

    # Fetch inbound links (dependencies)
    try:
        links = client.list_links(ticket.wq_id, direction="in")
        dep_ids = [l.from_id for l in links]
    except Exception:
        dep_ids = []

    # Fetch latest handoff for context carry-over
    try:
        handoffs = client.list_handoffs(ticket.wq_id, limit=1)
        latest_handoff = handoffs[0] if handoffs else None
    except Exception:
        latest_handoff = None

    # Build supporting_roles from metadata or default to [qa_tester, runtime_truth_keeper]
    supporting_roles: list[str] = meta.get("supporting_roles") or [
        "qa_tester",
        "runtime_truth_keeper",
    ]

    packet: dict[str, Any] = {
        "signal": signal,
        "primary_owner": meta.get("current_owner", "product_steward"),
        "supporting_roles": supporting_roles,
        "lifecycle_mode": meta.get("lifecycle_mode", "full"),
        "split_allowed": bool(meta.get("split_allowed", False)),
        "split_approved_by": meta.get("split_approved_by"),
        "closure_requires_qa": meta.get("closure_requires_qa", True),
        "closure_requires_rtk": meta.get("closure_requires_rtk", True),
        "task_goal": ticket.title or "",
        "inputs": [
            f"ticket:{ticket.wq_id}",
            f"priority:{ticket.priority or 'unset'}",
            *(f"depends_on:{d}" for d in dep_ids),
        ],
        "constraints": [
            "Supabase via tools.ticketing.client is the only authority for ticket state",
            "One ticket per iteration",
            "QA + RTK invocations unconditional after Engineering success",
            "Do not create follow-up tickets",
            "Do not create follow-up tickets without explicit Product Steward split approval",
        ],
        "excluded_scope": meta.get("excluded_scope", []),
        "stop_condition": meta.get("closure_requires", "truth_cleared_final_report"),
        "handoff_to": meta.get("current_owner", "product_steward"),
    }

    # Carry over packaging_required flag from latest handoff if present
    if latest_handoff and latest_handoff.packet:
        p_out = latest_handoff.packet.get("packet_out", {})
        if isinstance(p_out, dict) and p_out.get("packaging_required"):
            packet["packaging_required"] = True

    return packet
