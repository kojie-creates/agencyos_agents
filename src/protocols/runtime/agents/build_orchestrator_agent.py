from __future__ import annotations


class BuildOrchestratorAgent:
    """
    Execution-lane support agent.

    Role:
    - identifies when build execution ownership is active
    - does not run builds
    - does not mutate runtime state
    - does not absorb renderer/theme or handoff lanes
    """

    name = "Build Orchestrator"
    friction_type = "execution"

    EXECUTION_BLOCKED_STAGES = {
        "execution_bridge",
        "renderer_discovery",
        "pdf_render_or_delivery",
        "delivery_bundle_packaging",
    }

    def handles(
        self,
        *,
        status: str = "",
        blocked_stage: str = "",
        missing_inputs: list[str] | None = None,
    ) -> bool:
        return status == "blocked" and blocked_stage in self.EXECUTION_BLOCKED_STAGES
