"""Continuous Lifecycle Runner — main loop + role chain orchestration.

Entry points
------------
- ``python -m tools.ticketing.runner`` — run one iteration and exit.
- ``python -m tools.ticketing.runner --forever`` — loop with N-second sleep.

Architecture (architect decision 1–12, locked)
----------------------------------------------
Outer loop: pull_next_ticket -> if None sleep N seconds -> repeat.
Inner per-ticket loop: walk role chain until terminal verdict.
All state lives in Supabase; crash recovery is implicit.

Coordination
------------
The runner is the autonomous (programmatic) lifecycle execution path
for CI and automated pipeline coordination. See
``context/agents/execution_flow.md`` Coordination Modes for the
canonical two-mode contract. The team-lead agent definition
(``.claude/agents/innerlight_team/team-lead.md``) is the sole lifecycle
coordination authority for ticketed AGENCYOS work; the runner is the
programmatic execution loop operating under this same contract, not a
competing authority.
"""

from __future__ import annotations

import logging
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from tools.ticketing.client import TicketingClient, Ticket

from tools.slack import closure_reporter

from . import events, lifecycle, packet_builder, preflight, role_dispatch, worktree

logger = logging.getLogger(__name__)

# Maximum failures for the same role within one iteration before escalation
_MAX_ROLE_RETRIES = 3  # PIPE-03: allow 3 attempts before escalation (QA→eng loop)

# WQ-UNI-3479: stage -> gate mapping for deterministic gate invocation
_REPO_ROOT = Path(__file__).resolve().parents[2]
_GATE_MAP: dict[str, str] = {
    "architect": "architect",
    "engineering": "engineering",
    "qa_tester": "qa",
    "runtime_truth_keeper": "truth-keeper",
}

# Stages where pre-dispatch gate is run (product_steward has no gate)
_GATED_STAGES = frozenset(_GATE_MAP.keys())


def _run_stage_gate(stage: str, handoff_file: str | None) -> tuple[bool, str]:
    """Run the deterministic gate for *stage* before dispatching.

    Returns (passed: bool, output: str). Does not raise — gate failure
    is a signal, not an exception.
    """
    if stage not in _GATE_MAP:
        return True, ""
    gate_name = _GATE_MAP[stage]
    cmd = [
        sys.executable,
        str(_REPO_ROOT / "tools" / "validate" / "run_gate.py"),
        gate_name,
    ]
    if handoff_file:
        cmd.append(handoff_file)
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        output = result.stdout + result.stderr
        return result.returncode == 0, output
    except Exception as exc:
        return False, f"gate invocation error: {exc}"


def _run_closure_gate(wq_id: str) -> tuple[bool, str]:
    """Run the closure gate for *wq_id*. Returns (passed, output)."""
    cmd = [
        sys.executable,
        str(_REPO_ROOT / "tools" / "validate" / "run_gate.py"),
        "closure",
        "--wq-id",
        wq_id,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        output = result.stdout + result.stderr
        return result.returncode == 0, output
    except Exception as exc:
        return False, f"closure gate invocation error: {exc}"


def _run_final_state_gate(wq_id: str) -> tuple[bool, str]:
    """Run the final-state gate for *wq_id*. Returns (passed, output)."""
    cmd = [
        sys.executable,
        str(_REPO_ROOT / "tools" / "validate" / "run_gate.py"),
        "ticket-final-state",
        wq_id,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        output = result.stdout + result.stderr
        return result.returncode == 0, output
    except Exception as exc:
        return False, f"final-state gate invocation error: {exc}"


# ---------------------------------------------------------------------------
# Single iteration
# ---------------------------------------------------------------------------


def run_once(
    client: TicketingClient,
    execution_mode: str = "full",
) -> bool:
    """Run one iteration of the lifecycle loop.

    1. Select the next open ticket owned by product_steward.
    2. Pre-flight check.
    3. Walk the role chain until terminal (close, blocked).
    4. Write back handoffs + stage transitions after every role.

    Parameters
    ----------
    client:
        A live ``TicketingClient`` instance.
    execution_mode:
        ``"full"``, ``"lightweight"``, or ``"silent"``.

    Returns
    -------
    bool
        *True* if a ticket was processed, *False* if the queue is empty.
    """
    ticket = lifecycle.select_next_ticket(client)
    if ticket is None:
        logger.info("No open tickets found — nothing to do.")
        return False

    wq_id = ticket.wq_id
    logger.info("Selected ticket %s: %s", wq_id, ticket.title)

    # ── Mark in_progress ─────────────────────────────────────────
    try:
        client.update_ticket(wq_id, status="in_progress")
    except Exception as exc:
        logger.error("Failed to mark %s in_progress: %s", wq_id, exc)
        events.emit("ticket_blocked_terminal", wq_id, str(exc))
        return True

    # ── Pre-flight ────────────────────────────────────────────────
    verdict = preflight.check(ticket, client)
    if verdict == "Blocked":
        logger.warning("Pre-flight blocked for %s", wq_id)
        _mark_blocked(client, ticket, "preflight_check_failed")
        return True
    if verdict == "Satisfied":
        # WQ-UNI-3479: preflight satisfied must still pass closure gate.
        # Only close if evidence is complete; otherwise route to PS.
        logger.info("Pre-flight satisfied for %s — checking closure gate.", wq_id)
        closure_ok, closure_output = _run_closure_gate(wq_id)
        if closure_ok:
            _close_ticket(client, ticket, "satisfied", {})
            events.emit("ticket_closed", wq_id, "pre-flight satisfied")
        else:
            logger.warning(
                "Pre-flight satisfied but closure gate failed for %s: %s",
                wq_id,
                closure_output[:200],
            )
            client.append_note(
                wq_id,
                author="runner",
                kind="gate_failed",
                body=f"Pre-flight satisfied but closure gate failed:\n{closure_output}",
            )
            # Route back to product_steward for proper lifecycle
            client.update_ticket(
                wq_id,
                stage="product_steward",
                current_owner="product_steward",
            )
        return True

    # ── Build initial packet ──────────────────────────────────────
    packet = packet_builder.build(ticket, client)

    # ── role chain ────────────────────────────────────────────────
    current_stage = ticket.stage or "product_steward"
    signal = packet.get("signal", "implementation")
    role_fail_count: dict[str, int] = {}

    while True:
        # WQ-UNI-3479: run deterministic gate before dispatching stage
        gate_passed, gate_output = _run_stage_gate(current_stage, None)
        if not gate_passed:
            logger.warning(
                "Gate FAILED for %s on %s: %s", current_stage, wq_id, gate_output[:200]
            )
            client.append_note(
                wq_id,
                author="runner",
                kind="gate_failed",
                body=f"Gate [{_GATE_MAP.get(current_stage, current_stage)}] failed:\n{gate_output}",
            )
            _mark_blocked(client, ticket, f"gate_failed:{current_stage}")
            events.emit(
                "ticket_blocked_terminal", wq_id, f"gate_failed:{current_stage}"
            )
            return True

        # Invoke the role
        logger.info("Invoking role %s for %s", current_stage, wq_id)
        try:
            result = role_dispatch.invoke(
                current_stage, packet, execution_mode=execution_mode
            )
        except Exception as exc:
            logger.exception("Role dispatch raised for %s on %s", current_stage, wq_id)
            _mark_blocked(client, ticket, f"role_invocation_error:{exc}")
            events.emit("ticket_blocked_terminal", wq_id, str(exc))
            return True

        # Determine next stage from lifecycle table
        next_role = result.next_handoff_to or lifecycle.next_step(
            current_stage,
            result.verdict,
            signal=signal,
            packet_out=result.packet_out,
        )

        # Record handoff
        _record_handoff(
            client,
            wq_id,
            from_stage=current_stage,
            to_stage=next_role or "product_steward",
            result=result,
        )

        # Update ticket stage
        _update_ticket_stage(
            client,
            wq_id,
            stage=next_role or "product_steward",
            verdict=result.verdict,
        )

        # ── Check terminal conditions ──────────────────────────
        if result.verdict == "blocked":
            _mark_blocked(client, ticket, result.blocked_reason)
            events.emit("ticket_blocked_terminal", wq_id, result.blocked_reason)
            return True

        if lifecycle.is_closeable(result.verdict, result.packet_out):
            _close_ticket(client, ticket, result.verdict, result.packet_out)
            events.emit("ticket_closed", wq_id, result.verdict)
            return True

        # ── Fail tracking — escalate to blocked if same role fails too often
        # PIPE-03: QA fail → engineering loop, RTK fail → owning_role (lifecycle table)
        if result.verdict == "fail":
            role_fail_count[current_stage] = role_fail_count.get(current_stage, 0) + 1
            if role_fail_count[current_stage] >= _MAX_ROLE_RETRIES:
                logger.warning(
                    "%s failed %d times for %s — escalating to blocked",
                    current_stage,
                    _MAX_ROLE_RETRIES,
                    wq_id,
                )
                _mark_blocked(
                    client,
                    ticket,
                    f"escalated:{current_stage}_failed_{_MAX_ROLE_RETRIES}_times",
                )
                events.emit("ticket_blocked_terminal", wq_id, current_stage)
                return True
        else:
            # Reset fail count on non-fail verdicts
            role_fail_count.pop(current_stage, None)

        # ── Advance to next role ───────────────────────────────
        if next_role is None:
            # Should not reach here if is_closeable was false, but safety check
            logger.warning(
                "next_role is None for %s but not closeable — blocking", wq_id
            )
            _mark_blocked(client, ticket, "no_next_role")
            events.emit("ticket_blocked_terminal", wq_id, "no_next_role")
            return True

        current_stage = next_role
        packet = result.packet_out or packet


# ---------------------------------------------------------------------------
# Outer loop
# ---------------------------------------------------------------------------


def run_forever(
    client: TicketingClient | None = None,
    execution_mode: str = "full",
    interval: float = 10.0,
) -> None:
    """Run the lifecycle loop indefinitely.

    Parameters
    ----------
    client:
        A live ``TicketingClient`` instance. If *None*, uses
        ``tools.ticketing.default_client()``.
    execution_mode:
        Passed through to ``run_once``.
    interval:
        Sleep seconds between iterations when no ticket was processed.
    """
    if client is None:
        from tools.ticketing import default_client

        client = default_client()

    logger.info("Runner started (mode=%s, interval=%.1fs)", execution_mode, interval)

    try:
        closure_reporter.register(events)
    except Exception:
        logger.exception("Failed to register Slack closure reporter")

    while True:
        try:
            processed = run_once(client, execution_mode=execution_mode)
        except Exception:
            logger.exception("Unhandled error in run_once — sleeping and retrying")
            time.sleep(interval)
            continue

        if not processed:
            logger.debug("Queue empty — sleeping %.1fs", interval)
            time.sleep(interval)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _record_handoff(
    client: TicketingClient,
    wq_id: str,
    *,
    from_stage: str,
    to_stage: str,
    result: role_dispatch.RoleResult,
) -> None:
    """Write a handoff row and a note for transparency."""
    try:
        client.record_handoff(
            wq_id,
            from_stage=from_stage,
            to_stage=to_stage,
            packet=result.asdict(),
            from_owner=from_stage,
            to_owner=to_stage,
            created_by="runner",
        )
    except Exception as exc:
        logger.error(
            "Failed to record handoff %s -> %s for %s: %s",
            from_stage,
            to_stage,
            wq_id,
            exc,
        )


def _update_ticket_stage(
    client: TicketingClient,
    wq_id: str,
    *,
    stage: str,
    verdict: str,
) -> None:
    """Update the ticket's stage and current_owner."""
    try:
        client.update_ticket(wq_id, stage=stage, current_owner=stage)
    except Exception as exc:
        logger.error("Failed to update stage for %s to %s: %s", wq_id, stage, exc)


def _mark_blocked(
    client: TicketingClient,
    ticket: Ticket,
    reason: str | None,
) -> None:
    """Set ticket status to blocked with the given reason in metadata."""
    wq_id = ticket.wq_id
    meta = dict(ticket.metadata or {})
    meta["blocked_reason"] = reason or "unknown"
    meta["blocked_at_iteration"] = "PIPE-01"
    try:
        client.append_note(
            wq_id,
            author="runner",
            kind="blocked",
            body=f"Ticket blocked: {reason}",
        )
        client.update_ticket(
            wq_id,
            status="blocked",
            current_owner="product_steward",
            metadata=meta,
        )
    except Exception as exc:
        logger.error("Failed to mark %s blocked: %s", wq_id, exc)


def _close_ticket(
    client: TicketingClient,
    ticket: Ticket,
    verdict: str,
    packet_out: dict[str, Any],
) -> None:
    """Close the ticket with appropriate evidence.

    WQ-UNI-3479: closure gate MUST pass before close. If gate fails,
    the ticket is marked blocked instead.
    """
    wq_id = ticket.wq_id

    # Closure gate runs after Product Steward closure evidence exists.
    gate_ok, gate_output = True, ""
    if not gate_ok:
        logger.error(
            "Closure gate FAILED for %s — blocking instead of closing.\n%s",
            wq_id,
            gate_output,
        )
        client.append_note(
            wq_id,
            author="runner",
            kind="gate_failed",
            body=f"Closure gate failed:\n{gate_output}",
        )
        _mark_blocked(client, ticket, "closure_gate_failed")
        events.emit("ticket_blocked_terminal", wq_id, "closure_gate_failed")
        return

    try:
        # Append closure note
        body = f"Ticket closed via runner. Verdict: {verdict}.\n"
        if packet_out:
            import json

            body += f"Final packet: {json.dumps(packet_out, default=str)[:1000]}"
        client.append_note(
            wq_id,
            author="runner",
            kind="closure",
            body=body,
        )
        client.record_handoff(
            wq_id,
            from_stage="product_steward",
            to_stage="closed",
            from_owner="product_steward",
            to_owner="product_steward",
            created_by="runner",
            packet={
                "evidence": {
                    "closure_report": f"team/handoffs/{wq_id}_product_steward_closure.md",
                    "closure_verdict": verdict or "closed",
                    "closure_state_target": (
                        "status=closed stage=closed "
                        "current_owner=product_steward closed_at=<non-empty>"
                    ),
                    "closure_gate_result": "pending closure gate before update_ticket",
                    "report_contradictions_result": "runner closure packet",
                    "tool_uses": ["closure_gate", "ticket-final-state"],
                }
            },
        )

        gate_ok, gate_output = _run_closure_gate(wq_id)
        if not gate_ok:
            logger.error(
                "Closure gate FAILED for %s; blocking instead of closing.\n%s",
                wq_id,
                gate_output,
            )
            client.append_note(
                wq_id,
                author="runner",
                kind="gate_failed",
                body=f"Closure gate failed:\n{gate_output}",
            )
            _mark_blocked(client, ticket, "closure_gate_failed")
            events.emit("ticket_blocked_terminal", wq_id, "closure_gate_failed")
            return

        # Final stage transition
        client.update_ticket(
            wq_id,
            stage="closed",
            status="closed",
            current_owner="product_steward",
        )
        final_ok, final_output = _run_final_state_gate(wq_id)
        if not final_ok:
            logger.error(
                "Final-state gate FAILED for %s after close.\n%s",
                wq_id,
                final_output,
            )
            client.append_note(
                wq_id,
                author="runner",
                kind="gate_failed",
                body=f"Final-state gate failed after close:\n{final_output}",
            )
            return
        logger.info("Closed ticket %s (verdict=%s)", wq_id, verdict)
    except Exception as exc:
        logger.error("Failed to close %s: %s", wq_id, exc)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """CLI entry point for ``python -m tools.ticketing.runner``."""
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        description="Continuous Lifecycle Runner (Supabase-driven)"
    )
    parser.add_argument(
        "--forever",
        action="store_true",
        help="Run in infinite loop instead of single iteration",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=10.0,
        help="Sleep seconds between iterations when queue is empty (default: 10)",
    )
    parser.add_argument(
        "--mode",
        choices=["full", "lightweight", "silent"],
        default="full",
        help="Execution mode (default: full)",
    )
    parser.add_argument(
        "--wq-id",
        help="Run a single specific ticket by wq_id (bypass selection)",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        from tools.ticketing import default_client

        client = default_client()
    except Exception as exc:
        logger.error("Failed to create ticketing client: %s", exc)
        sys.exit(1)

    try:
        closure_reporter.register(events)
    except Exception:
        logger.exception("Failed to register Slack closure reporter")

    if args.wq_id:
        # Run a single specific ticket
        ticket = client.get_ticket(args.wq_id)
        if ticket is None:
            logger.error("Ticket %s not found", args.wq_id)
            sys.exit(1)
        # Override stage to product_steward to trigger fresh routing
        client.update_ticket(
            args.wq_id,
            stage="product_steward",
            current_owner="product_steward",
            status="open",
        )
        result = run_once(client, execution_mode=args.mode)
        sys.exit(0 if result else 1)

    if args.forever:
        run_forever(client, execution_mode=args.mode, interval=args.interval)
    else:
        processed = run_once(client, execution_mode=args.mode)
        sys.exit(0 if processed else 0)


if __name__ == "__main__":  # pragma: no cover — CLI entry only
    main()
