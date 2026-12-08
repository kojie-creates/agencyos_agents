"""
WQ-UNI-064 — Autonomy Ladder Enforcement

Enforces staged autonomy progression based on proven performance and safety evidence.

Ensures:
  - No skipping of autonomy levels without explicit justification
  - Evidence-based transitions (safety, performance thresholds)
  - Safe regression (emergency fallback always allowed)
  - Human authorization required for progression
"""

from .autonomy_ladder_schema import (
    AutonomyLevel,
    TransitionType,
    LadderState,
    TransitionRecord,
    LadderTransitionReport,
    TransitionRejection,
    AUTONOMY_LEVELS,
    TRANSITION_TYPES,
    LEVEL_ORDER,
)
from .autonomy_ladder_store import (
    AutonomyLadderStore,
    get_autonomy_ladder_store,
    reset_store,
)
from .autonomy_ladder_engine import (
    AutonomyLadderEngine,
    AutonomyEnforcementError,
    create_autonomy_ladder_engine,
)

__all__ = [
    # Schema
    "AutonomyLevel",
    "TransitionType",
    "LadderState",
    "TransitionRecord",
    "LadderTransitionReport",
    "TransitionRejection",
    "AUTONOMY_LEVELS",
    "TRANSITION_TYPES",
    "LEVEL_ORDER",
    # Store
    "AutonomyLadderStore",
    "get_autonomy_ladder_store",
    "reset_store",
    # Engine
    "AutonomyLadderEngine",
    "AutonomyEnforcementError",
    "create_autonomy_ladder_engine",
]
