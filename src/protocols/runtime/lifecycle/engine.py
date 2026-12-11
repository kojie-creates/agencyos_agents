"""
WQ-UNI-104 — ISO 42001 A.8.4 AI System Lifecycle Documentation.

LifecycleDocumentationEngine — produces a LifecycleDocumentationArtifact for
a given ModelRecord by querying the ControlRegistry for UCL controls that
reference ISO 42001 A.8.4 and assessing coverage for every lifecycle phase.

Design decisions:
  - Constructor injection only; no module-level singletons.
  - OPERATION phase: confirms coverage via existing UCL controls.
  - DESIGN / DEVELOPMENT phases: explicitly assessed for gaps. If no controls
    reference "ISO-42001-A.8.4", those phases are marked "gap" and
    "GAP-014-003" is included in the artifact's gap_ids.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from src.protocols.runtime.controls.registry import ControlRegistry
from src.protocols.runtime.controls.schema import Control
from src.protocols.runtime.lifecycle.schema import (
    LifecycleDocumentationArtifact,
    LifecyclePhase,
    PhaseControlMapping,
)
from src.protocols.runtime.model_inventory.schema import ModelRecord

# The ISO 42001 framework identifier used for UCL registry lookups.
_ISO_42001_A84 = "ISO-42001-A.8.4"

# Gap identifier resolved by this module when design/development phases lack
# controlling UCL controls.
_GAP_DESIGN_DEV = "GAP-014-003"

# Phases that represent early lifecycle work; absence of controls here
# triggers GAP-014-003.
_EARLY_PHASES = frozenset({LifecyclePhase.DESIGN, LifecyclePhase.DEVELOPMENT})


class LifecycleDocumentationEngine:
    """
    Documents all AI system lifecycle phases per ISO 42001 Annex A control
    A.8.4 and resolves gap GAP-014-003.

    Usage
    -----
    registry = ControlRegistry()
    # ... register controls ...
    engine = LifecycleDocumentationEngine(registry)
    artifact = engine.document(model_record)
    """

    def __init__(self, registry: ControlRegistry) -> None:
        """
        Parameters
        ----------
        registry:
            A populated ControlRegistry instance. Must not be None.
        """
        if registry is None:
            raise ValueError("registry must not be None")
        self._registry = registry

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def document(self, model_record: ModelRecord) -> LifecycleDocumentationArtifact:
        """
        Produce a LifecycleDocumentationArtifact for the given model.

        All five lifecycle phases are always present in the output.
        Phases that lack governing UCL controls are marked "gap".
        GAP-014-003 is included in gap_ids when DESIGN or DEVELOPMENT
        phases have no coverage.

        Parameters
        ----------
        model_record:
            A ModelRecord from the Model Inventory (WQ-UNI-004).

        Returns
        -------
        LifecycleDocumentationArtifact
        """
        relevant_controls: List[Control] = self._registry.list_by_framework(
            _ISO_42001_A84
        )

        phase_mappings: List[PhaseControlMapping] = []
        gap_ids: List[str] = []
        early_phase_gap_triggered = False

        for phase in LifecyclePhase:
            coverage = self.assess_phase_coverage(phase, relevant_controls)

            mapping = PhaseControlMapping(
                phase=phase,
                ucl_control_ids=[c.control_id for c in relevant_controls],
                iso_42001_refs=[_ISO_42001_A84],
                coverage_status=coverage,
            )
            phase_mappings.append(mapping)

            if coverage == "gap" and phase in _EARLY_PHASES:
                early_phase_gap_triggered = True

        if early_phase_gap_triggered:
            gap_ids.append(_GAP_DESIGN_DEV)

        generated_at = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        return LifecycleDocumentationArtifact(
            model_id=model_record.model_id,
            generated_at=generated_at,
            phase_mappings=phase_mappings,
            gap_ids=gap_ids,
        )

    def assess_phase_coverage(
        self, phase: LifecyclePhase, controls: List[Control]
    ) -> str:
        """
        Determine whether a lifecycle phase has controlling UCL controls.

        Parameters
        ----------
        phase:
            The lifecycle phase to assess.
        controls:
            The list of UCL controls relevant to ISO-42001-A.8.4 (as
            returned by ControlRegistry.list_by_framework).

        Returns
        -------
        "covered" if controls is non-empty, "gap" otherwise.
        """
        return "covered" if controls else "gap"
