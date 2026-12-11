"""
WQ-UNI-002 — Unified Control Layer.

ControlEvaluator — evaluates a registered control against a caller-supplied
context dictionary and returns a ControlResult.

Evaluation rules:
  - If the control_id is not found in the registry the result is failed.
  - Each ControlType requires a minimum set of context keys to be present.
    If any required key is missing the result is failed with a descriptive
    reason listing the missing keys.
  - If all required keys are present the result is passed.

Required context keys per ControlType:
  PREVENTIVE  — ["action", "actor_id"]
  DETECTIVE   — ["event", "timestamp"]
  CORRECTIVE  — ["violation_id", "remediation"]
  DIRECTIVE   — ["policy_id", "actor_id"]
"""

from __future__ import annotations

from typing import Dict, List

from src.protocols.runtime.controls.registry import ControlNotFoundError, ControlRegistry
from src.protocols.runtime.controls.schema import ControlResult, ControlType

# Minimum context keys required for each ControlType.
_REQUIRED_KEYS: Dict[ControlType, List[str]] = {
    ControlType.PREVENTIVE: ["action", "actor_id"],
    ControlType.DETECTIVE: ["event", "timestamp"],
    ControlType.CORRECTIVE: ["violation_id", "remediation"],
    ControlType.DIRECTIVE: ["policy_id", "actor_id"],
}


class ControlEvaluator:
    """
    Evaluates controls from a ControlRegistry against a context dictionary.

    Constructor injection only. No module-level singletons.

    Args:
        registry: A populated ControlRegistry instance.
    """

    def __init__(self, registry: ControlRegistry) -> None:
        self._registry = registry

    def evaluate(self, control_id: str, context: dict) -> ControlResult:
        """
        Evaluate the named control against the supplied context.

        Returns:
            ControlResult with passed=True when:
              1. The control is found in the registry, AND
              2. All required context keys for the control's ControlType are
                 present in context.

            ControlResult with passed=False when either condition is not met,
            with a reason describing the failure.
        """
        try:
            control = self._registry.get(control_id)
        except ControlNotFoundError:
            return ControlResult(
                control_id=control_id,
                passed=False,
                reason=f"Control '{control_id}' is not registered.",
            )

        required_keys = _REQUIRED_KEYS.get(control.control_type, [])
        missing = [k for k in required_keys if k not in context]

        if missing:
            return ControlResult(
                control_id=control_id,
                passed=False,
                reason=(
                    f"Control '{control_id}' ({control.control_type.value}) "
                    f"requires context keys: {missing}."
                ),
            )

        return ControlResult(
            control_id=control_id,
            passed=True,
            reason=(
                f"Control '{control_id}' ({control.control_type.value}) "
                f"passed with all required context keys present."
            ),
        )
