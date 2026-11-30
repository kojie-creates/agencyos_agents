from __future__ import annotations

from textwrap import dedent


CANONICAL_PATH = (
    "Product Steward -> Architect -> Engineering -> QA Tester -> "
    "Runtime Truth Keeper -> Product Steward -> closed"
)


def build_lifecycle_brief(
    ticket: str,
    *,
    title: str | None = None,
    lifecycle_mode: str = "full",
) -> str:
    """Build a canonical full-lifecycle dispatch brief for one WQ ticket."""
    ticket_title = title or "Use live ticket title from tools.ticketing.default_client()"
    return dedent(
        f"""\
        # Canonical Lifecycle Brief: {ticket}

        ticket: {ticket}
        title: {ticket_title}
        execution_mode: {lifecycle_mode}
        current_ticket_only: true
        no_child_tickets_without_ps_approval: true
        split_allowed: false
        stop_condition: closure_or_blocker_only
        required_path: {CANONICAL_PATH}

        ## Required First Actions

        1. Query the live ticket by WQ id using tools.ticketing.default_client().
        2. Determine the current stage from the live ticket, not from chat history.
        3. Route to the next required canonical role only.
        4. Before dispatch, run:
           python tools/validate/validate_dispatch_brief.py <this_brief>

        ## Product Steward Rail

        Product Steward may route the current ticket forward, close it after all
        gates pass, or mark it blocked with evidence. Product Steward must not
        create follow-up tickets, child tickets, or split tickets unless an
        explicit split approval artifact exists.

        ## Architect Rail

        Architect must produce requirement traceability, excluded scope, design
        decisions, and an Engineering Handoff Packet for this current ticket.
        Architecture must hand off to Engineering when feasible in-scope work
        remains.

        ## Engineering Rail

        Engineering must implement feasible in-scope work under this WQ ticket.
        Engineering may return blocked only with concrete evidence showing why
        the current ticket cannot be implemented as scoped. Engineering review
        only is forbidden unless the ticket is explicitly review-only,
        architecture-only, or blocked.

        ## QA And Truth Rail

        QA Tester is required before closure.
        Runtime Truth Keeper is required before closure.
        Both roles must quote actual verification evidence.

        ## No-Sprawl Rule

        Do not create follow-up tickets.
        Do not split this ticket.
        Do not close this ticket because future child tickets are proposed.
        Known limitations are recorded in the current ticket closure/handoff.
        Deferred gaps require explicit Product Steward split approval before
        any work item creation.

        ## Closure Rail

        Closure requires all canonical handoffs, QA evidence, Runtime Truth
        Keeper evidence, Product Steward closure, and final-state verification.
        Stop only at closure or a documented blocker.

        The final live ticket state must be exactly:

        status=closed
        stage=closed
        current_owner=product_steward
        closed_at=<non-empty>

        ## Final Report Truthfulness Rail

        The final lifecycle report MUST include these machine-readable fields:

        bypass_used: true|false
        bypass_detail: none OR exact bypass flag, transition, and reason

        If any force flag, bypass flag, override, skip gate, or advisory bypass
        is used anywhere, set bypass_used: true and describe it in
        bypass_detail. Never summarize as "no bypass" when an artifact, command,
        exception, or environment variable shows a bypass token such as
        LIFECYCLE_EVIDENCE_GATE_ENFORCE=0.

        Before final response, run:

            python tools/validate/run_gate.py report-contradictions <final_report>

            python tools/validate/run_gate.py ticket-final-state {ticket}
        """
    )
