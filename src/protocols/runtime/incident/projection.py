"""
WQ-UNI-3154 — V110 -> V275 incident projection.

Authoritative architecture: knowledge/docs/architecture/incident_pipeline_canonical_2026-05-02.md

The canonical IncidentRecord lives at runtime.compliance.incident_response.schema
(WQ-UNI-110, HITRUST CSF 12.b). Lightweight consumers (runtime/oncalls/) use the
WQ-275 IncidentRecord shape (runtime.incident.schema). This module provides a
ONE-WAY read-only projection canonical -> V275 so canonical state can be served
to V275 consumers without information loss in the consumed fields.

Direction: V110 -> V275 ONLY. V275 -> V110 is forbidden by the architecture
(information loss; would silently fabricate phase/evidence/binding fields).
"""

from __future__ import annotations

from datetime import datetime, timezone

from src.protocols.runtime.compliance.incident_response.schema import (
    IncidentPhase,
    IncidentRecord as CanonicalIncidentRecord,
    IncidentSeverity as CanonicalSeverity,
)
from src.protocols.runtime.incident.schema import (
    EscalationAction,
    IncidentRecord as V275IncidentRecord,
    IncidentSeverity as V275Severity,
)


_SEVERITY_DOWNMAP: dict[CanonicalSeverity, V275Severity] = {
    CanonicalSeverity.CRITICAL: V275Severity.critical,
    CanonicalSeverity.HIGH: V275Severity.high,
    CanonicalSeverity.MEDIUM: V275Severity.medium,
    CanonicalSeverity.LOW: V275Severity.low,
    CanonicalSeverity.INFORMATIONAL: V275Severity.low,
}


_ESCALATION_BY_SEVERITY: dict[V275Severity, EscalationAction] = {
    V275Severity.critical: EscalationAction.require_approval,
    V275Severity.high: EscalationAction.block,
    V275Severity.medium: EscalationAction.notify,
    V275Severity.low: EscalationAction.notify,
}


def _parse_iso(ts: str) -> datetime:
    """Parse an ISO8601 string to a timezone-aware UTC datetime."""
    # Python's fromisoformat handles "+00:00" and naive forms; coerce to UTC.
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def project_canonical_to_v275(
    canonical: CanonicalIncidentRecord,
) -> V275IncidentRecord:
    """
    Project a canonical V110 IncidentRecord to the lightweight V275 shape.

    Mapping rules per knowledge/docs/architecture/incident_pipeline_canonical_2026-05-02.md.

    Args:
        canonical: a fully constructed canonical V110 IncidentRecord.

    Returns:
        V275 IncidentRecord with deterministic field mapping. Read-only view.
    """
    severity = _SEVERITY_DOWNMAP[canonical.severity]
    action = _ESCALATION_BY_SEVERITY[severity]

    if canonical.detection_inputs:
        first = canonical.detection_inputs[0]
        rule_id = first.control_id or "ucl_unknown"
    else:
        rule_id = "ucl_unknown"

    resolved = canonical.current_phase == IncidentPhase.LESSONS_LEARNED
    resolved_at = _parse_iso(canonical.updated_at) if resolved else None
    resolution_note = "phase=lessons_learned" if resolved else None

    return V275IncidentRecord(
        incident_id=canonical.incident_id,
        rule_id=rule_id,
        decision_id=canonical.ucl_014_binding,
        severity=severity,
        escalation_action=action,
        detail=canonical.description,
        created_at=_parse_iso(canonical.created_at),
        resolved_at=resolved_at,
        resolution_note=resolution_note,
    )
