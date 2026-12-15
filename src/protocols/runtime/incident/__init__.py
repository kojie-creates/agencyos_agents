"""
runtime.incident — Governance Incident Classification & Escalation (WQ-275).

Public surface
--------------
Schema:
    IncidentSeverity        — low / medium / high / critical
    EscalationAction        — notify / block / require_approval
    IncidentRecord          — frozen dataclass; full incident lifecycle record

Classifier:
    ClassificationRule      — injected mapping entry (severity + action)
    IncidentClassifier      — classify(rule_id, violation_context) -> IncidentRecord

Escalator:
    Notifier                — protocol; callers inject concrete implementation
    IncidentEscalator       — escalate(incident) -> None; raises on block/require_approval
    IncidentBlockedError    — raised when action == block
    IncidentApprovalRequiredError — raised when action == require_approval

Log writer:
    ImmutableEventLog       — protocol; matches runtime.state.causal_trace_log surface
    IncidentLogWriter       — write_opened / write_resolved lifecycle events

Do not import from sub-modules directly in production callers — use this surface.
"""

from src.protocols.runtime.incident.schema import (
    EscalationAction,
    IncidentRecord,
    IncidentSeverity,
)
from src.protocols.runtime.incident.classifier import (
    ClassificationRule,
    IncidentClassifier,
)
from src.protocols.runtime.incident.escalator import (
    IncidentApprovalRequiredError,
    IncidentBlockedError,
    IncidentEscalator,
    Notifier,
)
from src.protocols.runtime.incident.log_writer import (
    ImmutableEventLog,
    IncidentLogWriter,
)

__all__ = [
    # schema
    "IncidentSeverity",
    "EscalationAction",
    "IncidentRecord",
    # classifier
    "ClassificationRule",
    "IncidentClassifier",
    # escalator
    "Notifier",
    "IncidentEscalator",
    "IncidentBlockedError",
    "IncidentApprovalRequiredError",
    # log writer
    "ImmutableEventLog",
    "IncidentLogWriter",
]
