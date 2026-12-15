"""Stage transition table + valid next-roles map for the Continuous Lifecycle Runner.

Exposes three public functions consumed by runner.py and tested independently:
    select_next_ticket(client) -> Ticket | None
    next_step(current_stage, verdict, ...) -> str | None
    is_closeable(verdict, packet_out) -> bool

Seam contract (architect design, locked):
    lifecycle.select_next_ticket  — consumed by runner.py
    lifecycle.next_step           — consumed by runner.py
"""
from __future__ import annotations

from typing import Any, Literal

from tools.ticketing.client import TicketingClient, Ticket

Verdict = Literal[
    "success",
    "fail",
    "blocked",
    "truth_cleared_final_report",
    "satisfied",
]

# ---------------------------------------------------------------------------
# Ticket selection
# ---------------------------------------------------------------------------


def select_next_ticket(client: TicketingClient) -> Ticket | None:
    """Select the next open ticket owned by product_steward.

    Calls ``client.query_tickets(status='open', current_owner='product_steward')``,
    sorts by priority (P1 < P2 < …) then wq_id, returns the first match.
    Returns *None* when the queue is empty.
    """
    tickets = client.query_tickets(status="open", current_owner="product_steward")
    if not tickets:
        return None

    def _sort_key(t: Ticket) -> tuple[int, str]:
        prio = t.priority or "P99"
        num = int(prio[1:]) if prio.startswith("P") and prio[1:].isdigit() else 99
        return (num, t.wq_id or "")

    tickets.sort(key=_sort_key)
    return tickets[0]


# ---------------------------------------------------------------------------
# Role-chain step table
# ---------------------------------------------------------------------------

_NEXT_STEP_TABLE: dict[str, dict[Verdict, str | None]] = {
    "product_steward": {
        "success": None,  # resolved inside next_step() via signal
        "satisfied": None,  # close
        "blocked": "product_steward",
        "fail": "product_steward",
        "truth_cleared_final_report": None,  # close (forgiveness)
    },
    "architect": {
        "success": None,  # resolved inside next_step() via packet_out
        "blocked": "product_steward",
        "fail": "product_steward",
        "truth_cleared_final_report": None,
        "satisfied": None,
    },
    "engineering": {
        "success": "qa_tester",
        "blocked": "product_steward",
        "fail": "engineering",
        "truth_cleared_final_report": None,
        "satisfied": None,
    },
    "qa_tester": {
        "success": "runtime_truth_keeper",
        "fail": "engineering",
        "blocked": "product_steward",
        "truth_cleared_final_report": None,
        "satisfied": None,
    },
    "runtime_truth_keeper": {
        "success": None,  # resolved in next_step() based on packaging_required
        "truth_cleared_final_report": None,  # close
        "fail": None,  # resolved in next_step() via packet_out.owning_role
        "blocked": "product_steward",
        "satisfied": None,
    },
    "distribution_packager": {
        "success": "runtime_truth_keeper",
        "fail": "runtime_truth_keeper",
        "blocked": "product_steward",
        "truth_cleared_final_report": None,
        "satisfied": None,
    },
}


def next_step(
    current_stage: str,
    verdict: Verdict,
    *,
    signal: str | None = None,
    packet_out: dict[str, Any] | None = None,
) -> str | None:
    """Determine the next role given the current stage and verdict.

    Parameters
    ----------
    current_stage:
        The role that just completed (e.g. ``"engineering"``).
    verdict:
        The outcome of that role.
    signal:
        Canonical signal from the originating packet (used by product_steward
        to decide which role follows).
    packet_out:
        The output packet from the completed role. Used for fine-grained
        routing (e.g. ``single_recommendation``, ``packaging_required``).

    Returns
    -------
    str | None
        The name of the next role, or *None* to signal that the ticket is
        ready for closure.
    """
    p = packet_out or {}
    sig = signal or p.get("signal") or "implementation"

    # -- blocked is always terminal for this iteration --
    if verdict == "blocked":
        return "product_steward"

    # -- product_steward routes by signal --
    if current_stage == "product_steward":
        if verdict == "satisfied":
            return None  # close
        if verdict == "success":
            if sig == "structural_design":
                return "architect"
            if sig == "validation":
                return "qa_tester"
            # implementation or unknown → engineering
            return "engineering"
        # fail or other → product_steward stays
        return "product_steward"

    # -- architect routes based on recommendation type --
    if current_stage == "architect":
        if verdict == "success":
            if p.get("single_recommendation"):
                return "product_steward"
            # direct_constraint or default → engineering
            return "engineering"
        return "product_steward"

    # -- engineering always routes to qa_tester on success --
    if current_stage == "engineering":
        if verdict == "success":
            return "qa_tester"  # UNCONDITIONAL
        if verdict == "fail":
            return "engineering"  # retry
        return "product_steward"

    # -- qa_tester routes to truth_keeper or back to engineering --
    if current_stage == "qa_tester":
        if verdict == "success":
            return "runtime_truth_keeper"  # UNCONDITIONAL
        if verdict == "fail":
            return "engineering"
        return "product_steward"

    # -- runtime_truth_keeper routes to close or distribution --
    if current_stage == "runtime_truth_keeper":
        if verdict == "truth_cleared_final_report":
            return None  # close
        if verdict == "success":
            return "distribution_packager" if p.get("packaging_required") else "product_steward"
        if verdict == "fail":
            return p.get("owning_role", "product_steward")
        return "product_steward"

    # -- distribution_packager always returns to truth_keeper --
    if current_stage == "distribution_packager":
        if verdict == "success":
            return "runtime_truth_keeper"
        return "runtime_truth_keeper"

    # -- unknown stage → safe default --
    return "product_steward"


# ---------------------------------------------------------------------------
# Closeability
# ---------------------------------------------------------------------------


def is_closeable(verdict: Verdict, packet_out: dict[str, Any] | None = None) -> bool:
    """Return *True* if the verdict indicates the ticket can be closed.

    Closeable verdicts:
    - ``truth_cleared_final_report`` — RTK has confirmed all claims.
    - ``satisfied`` — pre-flight or steward determined work already done.
    """
    return verdict in ("truth_cleared_final_report", "satisfied")
