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

from runtime.oncalls.rotation import OnCallRotation, OnCallShift
from runtime.oncalls.schema import (
    SLATarget,
    SLATargetStore,
    ResponseTimeRecord,
    IncidentSLA,
    OnCallRole,
    SLAPriority,
)
from runtime.oncalls.tracker import ResponseTracker
from runtime.oncalls.escalation import SLAViolationEscalator
from runtime.oncalls.evidence import OnCallEvidenceRecorder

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
