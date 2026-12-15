# profile_resolver_agent.py

from __future__ import annotations


class ProfileResolverAgent:
    name = "Profile Resolver"
    friction_type = "readiness"

    INCOMPLETE_SIGNALS = {
        "target_client_identifier",
        "build_eligible_profile",
        "profession_md",
        "reflection_md",
        "prompts_dir",
    }

    def handles(
        self,
        *,
        status: str = "",
        blocked_stage: str = "",
        missing_inputs: list[str] | None = None,
        diagnostics_available: bool = True,
    ) -> bool:
        if status != "incomplete":
            return False

        missing_inputs = missing_inputs or []
        return any(signal in self.INCOMPLETE_SIGNALS for signal in missing_inputs)
