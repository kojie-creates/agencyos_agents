"""
runtime/compliance/eu_ai_act/art14_operator_surface.py -- WQ-UNI-208

EU AI Act Article 14 Human Oversight Surface — Art-14 Module Entry Point.

Provides the official Art-14 surface wrapper / integration shim for the EU AI Act
human oversight obligations. This module is the designated entry point for
enforcement gate and other runtime components that need Art-14 surface access.

The operator surface is headless — customer-side UI is out of scope.

Authority: WQ-UNI-208 engineering handoff packet (2026-04-16)
WQ-UNI-191: ImmutableEventLog
WQ-UNI-204: region/jurisdiction binding
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.protocols.runtime.operator_surface.operator_surface_service import OperatorSurfaceService
    from src.protocols.runtime.operator_surface.schemas import (
        InterpretAction,
        InterpretResult,
        OverrideAction,
        OverrideResult,
        HaltAction,
        HaltResult,
        ResumeAction,
        ResumeResult,
        HandoverAction,
        HandoverResult,
    )
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Module-level service instance (lazy initialization)
# ---------------------------------------------------------------------------

_ART14_SERVICE: Optional["OperatorSurfaceService"] = None


def get_art14_surface(
    event_log: "ImmutableEventLog",
    region: str,
    jurisdiction: str,
    annex_classifier=None,
) -> "OperatorSurfaceService":
    """
    Get the singleton Art-14 operator surface service instance.

    Parameters
    ----------
    event_log:
        ImmutableEventLog instance for Art-14 event emission.
    region:
        WQ-UNI-204 region binding (e.g. "EU"). Required.
    jurisdiction:
        WQ-UNI-204 jurisdiction binding (e.g. "EU"). Required.
    annex_classifier:
        Optional AnnexIIIClassificationEngine for Annex III high-risk gate.
    """
    global _ART14_SERVICE
    if _ART14_SERVICE is None:
        from src.protocols.runtime.operator_surface.operator_surface_service import OperatorSurfaceService
        _ART14_SERVICE = OperatorSurfaceService(
            event_log=event_log,
            region=region,
            jurisdiction=jurisdiction,
            annex_classifier=annex_classifier,
        )
    return _ART14_SERVICE


def reset_art14_surface() -> None:
    """Reset the singleton service instance (for testing only)."""
    global _ART14_SERVICE
    _ART14_SERVICE = None


# ---------------------------------------------------------------------------
# Re-export all public types for convenience
# ---------------------------------------------------------------------------

from src.protocols.runtime.operator_surface.exceptions import (
    OperatorSurfaceError,
    OperatorRoleUnresolvableError,
    Tier1OverrideRejection,
    MissingJustificationError,
    MissingConsequenceOwnerError,
    SystemHaltedError,
    AlreadyHaltedError,
    NotHaltedError,
    InvalidResumeTokenError,
    Art14SurfaceNotApplicableError,
    HandoverValidationError,
    DecisionNotFoundError,
)

from src.protocols.runtime.operator_surface.schemas import (
    InterpretAction,
    InterpretResult,
    OverrideAction,
    OverrideResult,
    HaltAction,
    HaltResult,
    ResumeAction,
    ResumeResult,
    HandoverAction,
    HandoverResult,
)

from src.protocols.runtime.operator_surface.art14_event_types import (
    art14_interpret,
    art14_override,
    art14_halt,
    art14_resume,
    art14_handover,
    art14_oversight_violation,
)

__all__ = [
    # Service factory
    "get_art14_surface",
    "reset_art14_surface",
    # Exceptions
    "OperatorSurfaceError",
    "OperatorRoleUnresolvableError",
    "Tier1OverrideRejection",
    "MissingJustificationError",
    "MissingConsequenceOwnerError",
    "SystemHaltedError",
    "AlreadyHaltedError",
    "NotHaltedError",
    "InvalidResumeTokenError",
    "Art14SurfaceNotApplicableError",
    "HandoverValidationError",
    "DecisionNotFoundError",
    # Action schemas
    "InterpretAction",
    "InterpretResult",
    "OverrideAction",
    "OverrideResult",
    "HaltAction",
    "HaltResult",
    "ResumeAction",
    "ResumeResult",
    "HandoverAction",
    "HandoverResult",
    # Event types
    "art14_interpret",
    "art14_override",
    "art14_halt",
    "art14_resume",
    "art14_handover",
    "art14_oversight_violation",
]
