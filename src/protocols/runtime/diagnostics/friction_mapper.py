# friction_mapper.py

from __future__ import annotations


BLOCKED_STAGE_MAP = {
    "schema_binding": ("routing", "Router / Dispatcher"),
    "execution_bridge": ("execution", "Build Orchestrator"),
    "renderer_discovery": ("execution", "Build Orchestrator"),
    "pdf_render_or_delivery": ("execution", "Build Orchestrator"),
    "delivery_bundle_packaging": ("execution", "Build Orchestrator"),
    "pdf_theme_compliance": ("quality", "Renderer / Theme Guardian"),
    "artifact_handoff": ("capability", "Capability / Handoff Agent"),
    "outcome_validation": ("release", "Runtime Truth Keeper"),
    "verifier_layer": ("truth", "Verifier"),
}

INCOMPLETE_INPUT_MAP = {
    "target_client_identifier": ("readiness", "Profile Resolver"),
    "build_eligible_profile": ("readiness", "Profile Resolver"),
    "profession_md": ("readiness", "Profile Resolver"),
    "reflection_md": ("readiness", "Profile Resolver"),
    "prompts_dir": ("readiness", "Profile Resolver"),
}


def map_friction(
    *,
    status: str,
    blocked_stage: str = "",
    missing_inputs: list[str] | None = None,
    reason: str = "",
    diagnostics_available: bool = True,
) -> dict[str, str]:
    if not diagnostics_available:
        return {
            "friction_type": "visibility",
            "friction_owner": "Kernel Observer",
            "friction_signal": "missing_diagnostics",
        }

    # Idle / empty status — system is between turns, not in an error state.
    # Empty string, "none", "idle", and "conversation" all mean the same thing:
    # the runtime is at rest. This must resolve before the executed/blocked
    # checks so idle state is never misclassified as unknown.
    if not status or status in {"none", "idle", "conversation"}:
        return {
            "friction_type": "none",
            "friction_owner": "none",
            "friction_signal": "idle",
        }

    if status == "executed":
        return {
            "friction_type": "none",
            "friction_owner": "none",
            "friction_signal": "complete",
        }

    if status == "invalid_command":
        return {
            "friction_type": "routing",
            "friction_owner": "Router / Dispatcher",
            "friction_signal": "invalid_command",
        }

    if status == "incomplete":
        signal = (missing_inputs or ["unresolved_input"])[0]
        friction_type, friction_owner = INCOMPLETE_INPUT_MAP.get(
            signal,
            ("readiness", "Profile Resolver"),
        )
        return {
            "friction_type": friction_type,
            "friction_owner": friction_owner,
            "friction_signal": signal,
        }

    if status == "blocked":
        friction_type, friction_owner = BLOCKED_STAGE_MAP.get(
            blocked_stage,
            ("execution", "Build Orchestrator"),
        )
        return {
            "friction_type": friction_type,
            "friction_owner": friction_owner,
            "friction_signal": blocked_stage or reason or "blocked",
        }

    return {
        "friction_type": "visibility",
        "friction_owner": "Kernel Observer",
        "friction_signal": "unknown_status",
    }
