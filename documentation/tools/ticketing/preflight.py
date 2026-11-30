"""Pre-flight check seam for WQ-PIPE-02.

Seam contract (architect review, locked):
    preflight.check(ticket, client) -> Continue | Satisfied | Blocked

Consumed by:
    runner.py  -- calls check() before entering the role chain.
"""
from __future__ import annotations

from typing import Any, Literal

from tools.ticketing.client import Ticket, TicketingClient

PreflightVerdict = Literal["Continue", "Satisfied", "Blocked"]

_REQUIRED_PACKET_FIELDS = frozenset({"signal", "task_goal", "stop_condition", "constraints"})


def check(ticket: Ticket, client: TicketingClient, **kwargs: Any) -> PreflightVerdict:
    """Run pre-flight checks on *ticket* before entering the role chain.

    Parameters
    ----------
    ticket:
        The ticket selected for this iteration.
    client:
        A live ``TicketingClient`` instance.
    **kwargs:
        Reserved for PIPE-02 extensions.

    Returns
    -------
    PreflightVerdict
        ``"Continue"`` -- proceed with role chain.
        ``"Satisfied"`` -- ticket's end state already satisfied; route to close.
        ``"Blocked"`` -- ticket cannot proceed; mark blocked.
    """
    # ── Already-satisfied check ─────────────────────────────────────────
    # WQ-UNI-3479: Satisfied path no longer bypasses lifecycle evidence.
    # Runner will run closure_gate.py before closing. If the ticket was
    # manually marked closed without going through QA/RTK/handoffs, the
    # closure gate will fail and the ticket will be routed back to
    # product_steward instead of being closed.
    #
    # Log a warning so operators can see when this path fires — it
    # should be rare (re-opened tickets, admin corrections).
    if ticket.status == "closed" or ticket.stage == "closed":
        import logging
        logging.warning(
            "preflight: ticket %s status=%s stage=%s — returning Satisfied "
            "(closure gate will validate before actual close).",
            ticket.wq_id, ticket.status, ticket.stage,
        )
        return "Satisfied"

    # ── Brief completeness check ────────────────────────────────────────
    from tools.ticketing.packet_builder import build as build_packet

    packet = build_packet(ticket, client)
    missing = _REQUIRED_PACKET_FIELDS - set(packet.keys())
    if missing:
        meta = dict(ticket.metadata or {})
        meta["blocked_reason"] = "incomplete_brief"
        client.update_ticket(ticket.wq_id, metadata=meta)
        return "Blocked"

    # ── Everything looks good ───────────────────────────────────────────
    return "Continue"
