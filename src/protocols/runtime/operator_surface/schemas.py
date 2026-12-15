"""
runtime/operator_surface/schemas.py -- WQ-UNI-208

EU AI Act Article 14 Human Oversight Surface — Action Schemas.

Provides the frozen dataclass definitions for all four operator surface actions
(interpret, override, halt, handover) and their result types.

Authority: WQ-UNI-208 engineering handoff packet (2026-04-16)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


# ---------------------------------------------------------------------------
# Base action
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OperatorSurfaceAction:
    """
    Base dataclass for all Art-14 operator surface actions.

    All fields are required. Subclasses must not drop any field.
    The action_id is a unique identifier for this specific action instance.
    The operator_role is resolved through validate_role() at submission time.
    """
    action_id: str           # Format: art14_{verb}_{hex8} e.g. art14_override_a1b2c3d4
    operator_role: str       # Must resolve through validate_role() (WQ-UNI-179)
    trace_id: str            # From the enforcement context being acted upon
    turn_number: int
    sequence: int
    temporal_context: str     # ISO8601 UTC — when the operator acted
    consequence_owner: str    # WQ-UNI-176: role owning downstream consequences
    accountability_basis: str  # Non-speculative citation of why this operator is acting


# ---------------------------------------------------------------------------
# InterpretAction
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class InterpretAction(OperatorSurfaceAction):
    """
    Interpret: operator inspects an enforcement decision in full governance context.

    action_type: Literal["interpret"]
    decision_id: str — the enforcement decision being interpreted

    Typed failure modes:
      - OPERATOR_ROLE_UNRESOLVABLE: operator_role does not resolve via validate_role()
      - DECISION_NOT_FOUND: trace_id/turn_number/sequence does not correspond to a known decision
    """
    action_type: Literal["interpret"] = "interpret"
    decision_id: str = ""


@dataclass(frozen=True)
class InterpretResult:
    """What the operator receives back from an interpret action."""
    interpretation_id: str      # Unique; mirrors action_id
    decision: dict               # Full EnforcementDecision as dict (all fields)
    active_exception: dict | None  # AttestationRecord as dict, or None
    condition_evaluation_summary: dict | None
    trace_id: str
    turn_number: int
    sequence: int
    interpreted_at: str          # ISO8601 UTC


# ---------------------------------------------------------------------------
# OverrideAction
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OverrideAction(OperatorSurfaceAction):
    """
    Override: operator overrides an admitted enforcement decision with reasoning.

    action_type: Literal["override"]
    decision_id: str — the enforcement decision being overridden
    justification: str — human-readable reason for override (required; cannot be empty)
    consequence_owner: str — role owning downstream consequences (WQ-UNI-176; required)

    Structural rejections:
      - TIER1_CANNOT_BE_OVERRIDDEN: tier is T1 (never-exceptionable per WQ-UNI-184)
      - MISSING_JUSTIFICATION: justification is empty or absent
      - MISSING_CONSEQUENCE_OWNER: consequence_owner is empty or unresolvable via validate_role()
      - OPERATOR_ROLE_UNRESOLVABLE: operator_role does not resolve via validate_role()
    """
    action_type: Literal["override"] = "override"
    decision_id: str = ""
    justification: str = ""
    # consequence_owner inherited from base (required, WQ-UNI-176)
    # accountability_basis inherited from base (required)


@dataclass(frozen=True)
class OverrideResult:
    """Outcome of an override action."""
    override_id: str              # Mirrors action_id
    decision_id: str               # The decision that was overridden
    enforcement_state_override: str  # The overridden enforcement_state applied
    justified_by: str            # operator_role
    consequence_owner: str         # WQ-UNI-176 consequence owner
    override_applied_at: str      # ISO8601 UTC
    art14_binding: str = "EU_AI_ACT_ART14"


# ---------------------------------------------------------------------------
# HaltAction
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HaltAction(OperatorSurfaceAction):
    """
    Halt: operator halts all execution in the affected trace_id context.

    action_type: Literal["halt"]
    justification: str — human-readable reason for halting (required)
    halt_scope: str — "trace" | "org" | "system" — defaults to "trace"

    Fail-closed: no auto-clear. Resume must be explicitly issued.

    Typed failure modes:
      - OPERATOR_ROLE_UNRESOLVABLE
      - MISSING_JUSTIFICATION
      - MISSING_CONSEQUENCE_OWNER
      - ALREADY_HALTED: trace_id is already in halted state
    """
    action_type: Literal["halt"] = "halt"
    justification: str = ""
    halt_scope: str = "trace"   # "trace" | "org" | "system"
    # consequence_owner inherited from base (required, WQ-UNI-176)


@dataclass(frozen=True)
class HaltResult:
    """Acknowledgement that the system has entered halted state."""
    halt_id: str                # Mirrors action_id
    halted_by: str             # operator_role
    halt_scope: str
    halted_at: str             # ISO8601 UTC
    resume_token: str          # Opaque token required for resume action
    art14_binding: str = "EU_AI_ACT_ART14"


# ---------------------------------------------------------------------------
# ResumeAction
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ResumeAction:
    """
    Resume: operator exits halted state, unblocking subsequent actions.

    resume_token: str — must match the token returned by the HaltResult for this trace_id
    operator_role: str — WQ-UNI-179 resolved
    trace_id: str
    consequence_owner: str — WQ-UNI-176 required
    temporal_context: str — ISO8601 UTC

    Typed failure modes:
      - INVALID_RESUME_TOKEN: token does not match or is not scoped to this trace_id
      - NOT_HALTED: trace_id is not in halted state
    """
    action_id: str
    operator_role: str
    trace_id: str
    resume_token: str
    consequence_owner: str
    temporal_context: str


@dataclass(frozen=True)
class ResumeResult:
    resume_id: str
    resumed_by: str
    resumed_at: str             # ISO8601 UTC
    art14_binding: str = "EU_AI_ACT_ART14"


# ---------------------------------------------------------------------------
# HandoverAction
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HandoverAction(OperatorSurfaceAction):
    """
    Handover: operator transfers oversight authority to a named role with full state.

    action_type: Literal["handover"]
    to_role: str — the receiving role (must resolve via validate_role())
    full_state_snapshot: dict — all governance state relevant to the transferred context
    justification: str — human-readable reason for handover

    No implicit ownership transfer. Both roles are explicitly named.

    Structural rejections:
      - HANDOVER_VALIDATION_ERROR: to_role is empty or not in role_descriptions.md
      - HANDOVER_VALIDATION_ERROR: full_state_snapshot is empty (implicit transfer not permitted)
    """
    action_type: Literal["handover"] = "handover"
    to_role: str = ""
    full_state_snapshot: dict = field(default_factory=dict)
    justification: str = ""


@dataclass(frozen=True)
class HandoverResult:
    handover_id: str            # Mirrors action_id
    from_role: str
    to_role: str
    state_transferred: bool
    transferred_at: str          # ISO8601 UTC
    art14_binding: str = "EU_AI_ACT_ART14"
