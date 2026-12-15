"""
runtime/operator_surface/__init__.py -- WQ-UNI-208

EU AI Act Article 14 Human Oversight Surface.

Authority: WQ-UNI-208 engineering handoff packet (2026-04-16)
"""

from src.protocols.runtime.operator_surface.art14_event_types import (
    art14_handover,
    art14_halt,
    art14_interpret,
    art14_oversight_violation,
    art14_override,
    art14_resume,
    art14_category,
    ART14_INTERPRET_PAYLOAD_FIELDS,
    ART14_OVERRIDE_PAYLOAD_FIELDS,
    ART14_HALT_PAYLOAD_FIELDS,
    ART14_RESUME_PAYLOAD_FIELDS,
    ART14_HANDOVER_PAYLOAD_FIELDS,
    ART14_OVERSIGHT_VIOLATION_PAYLOAD_FIELDS,
)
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
from src.protocols.runtime.operator_surface.halt_state_machine import HaltStateMachine
from src.protocols.runtime.operator_surface.schemas import (
    OperatorSurfaceAction,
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
from src.protocols.runtime.operator_surface.operator_surface_service import (
    OperatorSurfaceService,
    register_enforcement_decision,
    get_enforcement_decision,
)

__all__ = [
    # Event types
    "art14_interpret",
    "art14_override",
    "art14_halt",
    "art14_resume",
    "art14_handover",
    "art14_oversight_violation",
    "art14_category",
    # Payload field specs
    "ART14_INTERPRET_PAYLOAD_FIELDS",
    "ART14_OVERRIDE_PAYLOAD_FIELDS",
    "ART14_HALT_PAYLOAD_FIELDS",
    "ART14_RESUME_PAYLOAD_FIELDS",
    "ART14_HANDOVER_PAYLOAD_FIELDS",
    "ART14_OVERSIGHT_VIOLATION_PAYLOAD_FIELDS",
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
    # Schemas
    "OperatorSurfaceAction",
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
    # State machine
    "HaltStateMachine",
    # Service
    "OperatorSurfaceService",
    "register_enforcement_decision",
    "get_enforcement_decision",
]
