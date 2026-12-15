from __future__ import annotations


class RendererThemeGuardianAgent:
    """
    Quality-lane support agent.

    Role:
    - identifies when PDF theme compliance ownership is active
    - does not render PDFs
    - does not mutate runtime state
    - does not absorb execution or capability lanes
    """

    name = "Renderer / Theme Guardian"
    friction_type = "quality"

    def handles(
        self,
        *,
        status: str = "",
        blocked_stage: str = "",
        missing_inputs: list[str] | None = None,
        diagnostics_available: bool = True,
    ) -> bool:
        return status == "blocked" and blocked_stage == "pdf_theme_compliance"
