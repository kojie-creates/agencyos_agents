"""
GDPR Art 5 UnblockingConditions — WQ-UNI-365.

Defines the art5_legitimacy_basis UnblockingCondition consumed by:
  - Art 22 (WQ-UNI-367) — automated decision-making / profiling
  - Art 25 (WQ-UNI-368) — data protection by design and by default

The condition verifies that a valid Art5Attestation exists for the given
processing_activity_id (system_id), with legitimacy_basis == True.

Condition type: ATTESTATION_EXISTS
Parameters:
  - control_id: "art5_legitimacy_basis"
  - system_id: <processing_activity_id>

When evaluated via ConditionEvaluator, the condition looks for:
  attestation_{control_id}_{system_id}.json in attestation_store_path.

Regulatory basis:
  - GDPR Art 5(1)(a) and Art 5(1)(b) — lawfulness and purpose limitation
    together form the legitimacy basis consumed by downstream Articles.
  - GDPR Art 22 — automated decision-making safeguards require compliance
    with Art 5 principles as a pre-condition.
  - GDPR Art 25 — data protection by design requires demonstrable compliance
    with Art 5 principles.
"""

from __future__ import annotations

import uuid

from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionType,
    UnblockingCondition,
)


# ---------------------------------------------------------------------------
# Art5LegitimacyBasisCondition
# ---------------------------------------------------------------------------

class Art5LegitimacyBasisCondition:
    """
    Factory for the art5_legitimacy_basis UnblockingCondition.

    Usage:
      cond = Art5LegitimacyBasisCondition.build(system_id="pa-001")
      # Pass cond to ConditionEvaluator.evaluate(cond, context)
    """

    CONTROL_ID = "art5_legitimacy_basis"

    @classmethod
    def build(cls, system_id: str, condition_id: str | None = None) -> UnblockingCondition:
        """
        Build an art5_legitimacy_basis UnblockingCondition.

        Parameters
        ----------
        system_id:
            The processing_activity_id to check legitimacy basis for.
            Maps to system_id in the ATTESTATION_EXISTS condition.
        condition_id:
            Optional stable identifier. Defaults to a UUID-based string.

        Returns
        -------
        UnblockingCondition
            ATTESTATION_EXISTS condition for art5_legitimacy_basis.
        """
        if condition_id is None:
            condition_id = f"art5-legitimacy-basis-{uuid.uuid4().hex[:8]}"

        return UnblockingCondition(
            condition_id=condition_id,
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={
                "control_id": cls.CONTROL_ID,
                "system_id": system_id,
            },
            description=(
                f"Art 5 legitimacy basis attestation must exist for "
                f"processing activity '{system_id}'"
            ),
        )

    @classmethod
    def condition_type(cls) -> ConditionType:
        """Return the ConditionType for this condition."""
        return ConditionType.ATTESTATION_EXISTS