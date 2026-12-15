"""
On-Call System & SLA Enforcement — WQ-379.

Module for on-call rotation scheduling, SLA target tracking,
response time measurement, and SLA violation escalation.

Exports
-------
OnCallRotation     — on-call shift rotation scheduler
SLATarget          — SLA target dataclass
SLATargetStore     — persistent SLA target registry
ResponseTimeRecord — per-incident response time record
ResponseTracker    — tracks response times against SLA targets
SLAViolationEscalator — escalates SLA violations via Notifier protocol
OnCallEvidenceRecorder — produces evidence records for on-call events
"""

from src.protocols.runtime.oncalls.rotation import OnCallRotation, OnCallShift
from src.protocols.runtime.oncalls.schema import (
    SLATarget,
    SLATargetStore,
    ResponseTimeRecord,
    IncidentSLA,
    OnCallRole,
    SLAPriority,
)
from src.protocols.runtime.oncalls.tracker import ResponseTracker
from src.protocols.runtime.oncalls.escalation import SLAViolationEscalator
from src.protocols.runtime.oncalls.evidence import OnCallEvidenceRecorder

__all__ = [
    "OnCallRotation",
    "OnCallShift",
    "SLATarget",
    "SLATargetStore",
    "ResponseTimeRecord",
    "ResponseTracker",
    "SLAViolationEscalator",
    "OnCallEvidenceRecorder",
]
