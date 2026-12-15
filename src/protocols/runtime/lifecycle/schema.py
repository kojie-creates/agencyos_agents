"""
WQ-UNI-104 — ISO 42001 A.8.4 AI System Lifecycle Documentation.

Schema definitions for lifecycle phase documentation:
  - LifecyclePhase: all AI system lifecycle phases per ISO 42001 A.8.4.
  - PhaseControlMapping: maps a phase to its controlling UCL control IDs.
  - LifecycleDocumentationArtifact: top-level artifact for a single model.

All dataclasses are frozen (immutable after construction).
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import List


class LifecyclePhase(str, enum.Enum):
    """
    AI system lifecycle phases defined by ISO 42001 Annex A, control A.8.4.

      DESIGN        — requirements, architecture decisions, data selection.
      DEVELOPMENT   — model training, fine-tuning, validation, testing.
      DEPLOYMENT    — production release, integration, rollout.
      OPERATION     — live inference, monitoring, performance management.
      DECOMMISSION  — model retirement, data disposal, successor transition.
    """

    DESIGN = "design"
    DEVELOPMENT = "development"
    DEPLOYMENT = "deployment"
    OPERATION = "operation"
    DECOMMISSION = "decommission"


@dataclass(frozen=True)
class PhaseControlMapping:
    """
    Maps a single lifecycle phase to its controlling UCL control IDs and
    the ISO 42001 references that mandate those controls.

    Fields:
        phase:            The lifecycle phase this mapping describes.
        ucl_control_ids:  UCL control IDs (from ControlRegistry) that govern
                          this phase.
        iso_42001_refs:   ISO 42001 Annex A references (e.g. "ISO-42001-A.8.4")
                          that apply to this phase.
        coverage_status:  One of "covered", "partial", or "gap", reflecting
                          whether sufficient UCL controls exist for this phase.
    """

    phase: LifecyclePhase
    ucl_control_ids: List[str]
    iso_42001_refs: List[str]
    coverage_status: str


@dataclass(frozen=True)
class LifecycleDocumentationArtifact:
    """
    Top-level lifecycle documentation artifact for a single AI model.

    Fields:
        model_id:       The model identifier from the Model Inventory.
        generated_at:   ISO 8601 datetime string recording when this artifact
                        was produced.
        phase_mappings: One PhaseControlMapping per lifecycle phase.
        gap_ids:        Identifiers for open gaps (e.g. "GAP-014-003") detected
                        during documentation assessment.
    """

    model_id: str
    generated_at: str
    phase_mappings: List[PhaseControlMapping]
    gap_ids: List[str]
