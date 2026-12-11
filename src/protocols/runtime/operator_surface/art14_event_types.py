"""
runtime/operator_surface/art14_event_types.py -- WQ-UNI-208

EU AI Act Article 14 Human Oversight Surface — ImmutableEventLog EventType Additions.

Adds the five Art-14 operator-surface event types to the EventType enum
and updates the category() method accordingly.

Authority: WQ-UNI-208 engineering handoff packet (2026-04-16)
WQ-UNI-191: ImmutableEventLog
WQ-UNI-204: region/jurisdiction binding
"""

from __future__ import annotations

from src.protocols.runtime.state.immutable_event_log import EventType


# ---------------------------------------------------------------------------
# WQ-UNI-208: EU AI Act Art-14 human oversight event type additions
# ---------------------------------------------------------------------------

# --- category: action ---
art14_interpret = "art14_interpret"       # operator inspects a decision in context
art14_halt = "art14_halt"                 # operator halts execution
art14_resume = "art14_resume"             # operator exits halted state
art14_handover = "art14_handover"         # operator transfers oversight to another role

# --- category: override ---
art14_override = "art14_override"         # operator overrides an admitted decision

# --- category: violation ---
art14_oversight_violation = "art14_oversight_violation"  # no operator bound to high-risk AI system


# ---------------------------------------------------------------------------
# Category assignment helper
# ---------------------------------------------------------------------------

def art14_category(event_type: str) -> str:
    """
    Return the category for a WQ-UNI-208 Art-14 event type.

    Returns one of: "action", "override", "violation", "unknown".
    """
    _action = {
        art14_interpret,
        art14_halt,
        art14_resume,
        art14_handover,
    }
    _override = {art14_override}
    _violation = {art14_oversight_violation}

    if event_type in _action:
        return "action"
    if event_type in _override:
        return "override"
    if event_type in _violation:
        return "violation"
    return "unknown"


# ---------------------------------------------------------------------------
# Required payload fields per event type
# ---------------------------------------------------------------------------

ART14_INTERPRET_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "interpretation_id",
    "operator_role",
    "decision_id",
    "decision_snapshot",
    "art14_binding",
    "trace_id",
    "turn_number",
    "sequence",
    "interpreted_at",
})

ART14_OVERRIDE_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "override_id",
    "operator_role",
    "decision_id",
    "control_id",
    "tier",
    "justification",
    "consequence_owner",
    "accountability_basis",
    "override_applied_at",
    "art14_binding",
})

ART14_HALT_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "halt_id",
    "operator_role",
    "halt_scope",
    "justification",
    "consequence_owner",
    "halted_at",
    "resume_token",
    "art14_binding",
})

ART14_RESUME_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "resume_id",
    "operator_role",
    "halt_id",
    "consequence_owner",
    "resumed_at",
    "art14_binding",
})

ART14_HANDOVER_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "handover_id",
    "from_role",
    "to_role",
    "full_state_snapshot",
    "justification",
    "consequence_owner",
    "transferred_at",
    "art14_binding",
})

ART14_OVERSIGHT_VIOLATION_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "violation_id",
    "violation_type",
    "trace_id",
    "control_id",
    "violated_at",
    "art14_binding",
})
