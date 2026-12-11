"""OBEXGATE Local onboarding modes (WQ-UNI-3304)."""

from src.protocols.runtime.agencyos_local.onboarding.modes import (
    Mode,
    StrengthProfile,
    ConsentLevel,
    PreflightTolerance,
    MODE_BINDINGS,
    ModeBinding,
)
from src.protocols.runtime.agencyos_local.onboarding.eligibility import (
    eligible_rule_packs,
    default_authority_layer,
    is_mode_change_allowed,
)
from src.protocols.runtime.agencyos_local.onboarding.selection import (
    current_mode,
    record_selection,
    reset_selection,
)

__all__ = [
    "Mode",
    "StrengthProfile",
    "ConsentLevel",
    "PreflightTolerance",
    "MODE_BINDINGS",
    "ModeBinding",
    "eligible_rule_packs",
    "default_authority_layer",
    "is_mode_change_allowed",
    "current_mode",
    "record_selection",
    "reset_selection",
]
