"""
Cross-Framework Boundary Mismatch Detector — WQ-UNI-008
========================================================
Compares source_framework control output vs target_framework requirement
for a given control_id. Emits MismatchResult objects for any divergence.

Design constraints:
- Operates on NormalizedControl objects (from FrameworkBridge).
- All outputs deterministic — no inferred states.
- UNVERIFIABLE frameworks are skipped (not compared).
- A mismatch is detected when two frameworks disagree on the same control's
  required_state for the same control_id.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from .framework_bridge import NormalizedControl


@dataclass(frozen=True)
class MismatchResult:
    """
    A detected cross-framework control state mismatch.

    Fields:
        control_id:        The UCL control being compared.
        source_framework:  The framework that originated the rule.
        target_framework:  The framework whose requirement was violated.
        source_state:      The control state as declared by source_framework.
        target_state:      The control state required by target_framework.
        description:       Human-readable description of the conflict.
    """
    control_id: str
    source_framework: str
    target_framework: str
    source_state: str
    target_state: str
    description: str


class MismatchDetector:
    """
    Detects cross-framework control state mismatches.

    Given a dict of normalized controls (framework_name → NormalizedControl),
    compares each pair of frameworks for the same control_id. If two frameworks
    declare different required_state values, a MismatchResult is emitted.

    Frameworks with status == "unverifiable" are skipped — they cannot be
    used to establish a baseline for comparison.

    Usage::

        detector = MismatchDetector()
        mismatches = detector.detect(
            control_id="UCL-001",
            normalized_controls={"ucl": norm_ucl, "iso27001": norm_iso},
        )
    """

    def detect(
        self,
        control_id: str,
        normalized_controls: Dict[str, Optional[NormalizedControl]],
    ) -> List[MismatchResult]:
        """
        Compare all framework pairs for the given control_id.

        Parameters
        ----------
        control_id:
            The UCL control being evaluated.
        normalized_controls:
            Mapping of framework_name → NormalizedControl (or None if unverifiable).

        Returns
        -------
        List[MismatchResult]
            All detected mismatches. Empty list means all frameworks agree.
        """
        # Filter out None and unverifiable entries.
        verifiable: Dict[str, NormalizedControl] = {
            name: ctrl
            for name, ctrl in normalized_controls.items()
            if ctrl is not None and ctrl.status != "unverifiable"
        }

        mismatches: List[MismatchResult] = []
        framework_names = sorted(verifiable.keys())

        # Compare every ordered pair (source, target) for divergence.
        for i, source_name in enumerate(framework_names):
            source_ctrl = verifiable[source_name]
            for target_name in framework_names[i + 1:]:
                target_ctrl = verifiable[target_name]
                if source_ctrl.required_state != target_ctrl.required_state:
                    mismatches.append(
                        MismatchResult(
                            control_id=control_id,
                            source_framework=source_name,
                            target_framework=target_name,
                            source_state=source_ctrl.required_state,
                            target_state=target_ctrl.required_state,
                            description=(
                                f"Control '{control_id}': '{source_name}' requires "
                                f"'{source_ctrl.required_state}' but '{target_name}' "
                                f"requires '{target_ctrl.required_state}'."
                            ),
                        )
                    )

        return mismatches
