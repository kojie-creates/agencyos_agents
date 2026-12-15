"""Internal-engine ↔ pilot-vocabulary bridge (integration seam).

Translates the live OBEXGATE engine's internal :class:`EnforcementState` into the
pilot's published :class:`PilotEnforcementState` vocabulary (§2.2). This is the
**integration** path for emitting pilot-format receipts from the real enforcement
gate; it is **not** used by the pilot's own decision path, which produces
``PilotEnforcementState`` directly (`runner.core_decision` / `scenarios`).

Relocated out of ``receipt.py`` (WQ-PILOT-DECOUPLE-01) so the pilot core does not
import ``enforcement_gate`` — keeping the sealable pilot engine's import closure
minimal (pure pilot + stdlib). Importing this module pulls the internal engine on
purpose; the sealed audit engine excludes it.
"""
from __future__ import annotations

from src.protocols.runtime.compliance.invariant.enforcement_gate import EnforcementState
from src.protocols.runtime.pilot.receipt import PilotEnforcementState

# Internal EnforcementState -> pilot state, per enforcement_gate.py:265-268.
_INTERNAL_TO_PILOT: dict[EnforcementState, PilotEnforcementState] = {
    EnforcementState.ALLOWED: PilotEnforcementState.ALLOW,
    EnforcementState.EXCEPTION_ACTIVE: PilotEnforcementState.ALLOW,
    EnforcementState.BLOCKED_WITH_PATH: PilotEnforcementState.HOLD,
    EnforcementState.BLOCKED_EXCEPTION: PilotEnforcementState.ESCALATE,
    EnforcementState.BLOCKED_HARD: PilotEnforcementState.BLOCK,
}

# States on which the action proceeds — the only ones a Warn can attach to.
_PROCEEDING = {PilotEnforcementState.ALLOW}


def to_pilot_enforcement_state(
    internal: EnforcementState, *, warn: bool = False
) -> PilotEnforcementState:
    """Map an internal :class:`EnforcementState` to the pilot vocabulary.

    ``warn=True`` re-expresses a proceeding decision as ``Warn`` (action
    proceeds but additional oversight/documentation is required, §2.2). It is
    only coherent on a state where the action proceeds; otherwise it is a loud
    error rather than a silently dropped signal.
    """
    if not isinstance(internal, EnforcementState):
        raise TypeError(f"expected EnforcementState, got {type(internal).__name__}")
    base = _INTERNAL_TO_PILOT[internal]  # KeyError-proof: map is total over the enum
    if warn:
        if base not in _PROCEEDING:
            raise ValueError(
                f"warn=True is incoherent on a non-proceeding state ({base.value}); "
                "Warn means the action proceeds with required oversight"
            )
        return PilotEnforcementState.WARN
    return base
