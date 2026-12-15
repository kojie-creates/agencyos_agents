from __future__ import annotations


class CapabilityHandoffAgent:
    """
    Capability-lane support agent.

    Role:
    - identifies when artifact visibility / host handoff ownership is active
    - does not create artifacts
    - does not mutate runtime state
    - does not absorb execution or renderer lanes
    """

    name = "Capability / Handoff Agent"
    friction_type = "capability"

    CAPABILITY_BLOCKED_STAGES = {
        "artifact_handoff",
    }

    CAPABILITY_SIGNALS = {
        "delivery_bundle_not_user_visible",
        "host_handoff_unavailable",
        "artifact_delivery_not_confirmed",
    }

    def handles(
        self,
        *,
        status: str = "",
        blocked_stage: str = "",
        missing_inputs: list[str] | None = None,
        friction_signal: str = "",
    ) -> bool:
        if status != "blocked":
            return False

        if blocked_stage in self.CAPABILITY_BLOCKED_STAGES:
            return True

        return friction_signal in self.CAPABILITY_SIGNALS
