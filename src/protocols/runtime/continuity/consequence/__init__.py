"""continuity.consequence — facade re-export of executed-against-policy incidents.

REQ-3412-006. Re-exports the incident primitives from the existing
implementation at ``runtime/compliance/incidents/`` (WQ-UNI-3277), so
consumers can import the Memory-node consequence surface via
``from src.protocols.runtime.continuity import consequence``.

Incident records ARE the consequence-side of institutional memory: they
record what was executed against policy and become the durable
precedent that the Liability node (node 4) and the replay /
counterfactual surface (WQ-UNI-3363) read from.

Design/code naming reconciliation
---------------------------------
The architect design (WQ-UNI-3412 §4.4) speculatively named the class
``IncidentRecord``, a handle type ``IncidentHandle``, and a function
``record_incident`` that do not exist on disk. The actual on-disk
surface uses ``ExecutedAgainstPolicyIncident`` (the record dataclass),
``IncidentState`` (the state machine enum), and ``transition`` /
``can_transition`` (lifecycle helpers); there is no separate
``record_incident`` factory — construction is via the dataclass
constructor per the WQ-UNI-3277 design. This facade re-exports the
actual symbols. The design-vs-code naming drift is flagged in
team/handoffs/WQ-UNI-3412_implementation_report.md and should be
reconciled by the per-family engineering ticket WQ-UNI-3417.

Source package: runtime/compliance/incidents/
"""
from __future__ import annotations

from src.protocols.runtime.compliance.incidents import (  # noqa: F401
    AccountabilityOwner,
    BypassState,
    BypassStateDowngradeError,
    DetectionTrigger,
    ExecutedAgainstPolicyIncident,
    IncidentState,
    RemediationLink,
    SelfVerificationError,
    can_transition,
    transition,
)

__all__ = [
    "AccountabilityOwner",
    "BypassState",
    "BypassStateDowngradeError",
    "DetectionTrigger",
    "ExecutedAgainstPolicyIncident",
    "IncidentState",
    "RemediationLink",
    "SelfVerificationError",
    "can_transition",
    "transition",
]
