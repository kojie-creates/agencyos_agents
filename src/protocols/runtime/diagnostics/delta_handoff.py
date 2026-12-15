from __future__ import annotations

from typing import Any


def build_delta_packet(
    *,
    command_name: str = "",
    status: str = "",
    blocked_stage: str = "",
    missing_inputs: list[str] | None = None,
    reason: str = "",
    target_slug: str = "",
) -> dict[str, Any]:
    missing_inputs = list(missing_inputs or [])

    owner = "none"
    trigger = "none"
    delta = "none"
    next_owner = ""

    if status == "incomplete":
        owner = "Profile Resolver"
        trigger = missing_inputs[0] if missing_inputs else "unresolved_input"
        delta = "missing_required_input"

    elif status == "blocked":
        trigger = blocked_stage or reason or "blocked"

        if blocked_stage in {
            "execution_bridge",
            "renderer_discovery",
            "pdf_render_or_delivery",
            "delivery_bundle_packaging",
        }:
            owner = "Build Orchestrator"
            delta = trigger

            if blocked_stage in {
                "pdf_render_or_delivery",
                "delivery_bundle_packaging",
            }:
                next_owner = "Capability / Handoff Agent"

        elif blocked_stage == "pdf_theme_compliance":
            owner = "Renderer / Theme Guardian"
            delta = trigger

        elif blocked_stage == "outcome_validation":
            owner = "Runtime Truth Keeper"
            delta = trigger
            next_owner = "Capability / Handoff Agent"

        elif blocked_stage == "artifact_handoff":
            owner = "Capability / Handoff Agent"
            delta = trigger

        elif blocked_stage == "verifier_layer":
            owner = "Verifier"
            delta = trigger

        else:
            owner = "Build Orchestrator"
            delta = trigger

    elif status == "invalid_command":
        owner = "Router / Dispatcher"
        trigger = "invalid_command"
        delta = "invalid_command"

    elif not status or status in {"none", "idle", "conversation"}:
        # Idle / empty — system is at rest between turns.
        # Not an error state. Owner, trigger, and delta remain none.
        owner = "none"
        trigger = "idle"
        delta = "idle"

    elif status == "executed":
        owner = "none"
        trigger = "complete"
        delta = "complete"

    return {
        "owner": owner,
        "trigger": trigger,
        "delta": delta,
        "target_slug": target_slug,
        "missing_inputs": missing_inputs,
        "next_owner": next_owner,
        "command_name": command_name,
        "status": status,
        "blocked_stage": blocked_stage,
    }
