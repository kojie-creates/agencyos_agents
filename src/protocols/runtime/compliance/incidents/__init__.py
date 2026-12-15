"""Incident record classes for OBEXGATE compliance layer.

Currently exports:
- ExecutedAgainstPolicyIncident (WQ-UNI-3277) and its enums/exceptions.
"""
from src.protocols.runtime.compliance.incidents.exceptions import (
    BypassStateDowngradeError,
    SelfVerificationError,
)
from src.protocols.runtime.compliance.incidents.executed_against_policy import (
    AccountabilityOwner,
    BypassState,
    DetectionTrigger,
    ExecutedAgainstPolicyIncident,
    RemediationLink,
)
from src.protocols.runtime.compliance.incidents.state_machine import (
    IncidentState,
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
