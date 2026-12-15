# coding: utf-8
"""
runtime/compliance/australia/regulatory_surface.py -- WQ-UNI-3066

Unified Australia Regulatory Query Surface.

Consumes all Australia regulatory modules and provides a unified query interface:
  - APP (Australian Privacy Principles) compliance
  - NDB (Notifiable Data Breaches) scheme
  - AI Ethics Principles assessment (voluntary framework)
  - s13G Civil Penalties assessment (WQ-UNI-3078)

This module EMITs:
  - au_regulatory_surface_accessed

This module CONSUMES:
  - runtime/compliance/australia/app_module.py
  - runtime/compliance/australia/ndb_module.py
  - runtime/compliance/australia/ai_ethics_module.py
  - runtime/compliance/australia/s13g_module.py

Emit/consume contract per architect design §6.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

from src.protocols.runtime.compliance.australia.schema import (
    AustraliaRegulatoryFramework,
    APPComplianceRecord,
    NDBNotificationRecord,
)


# ---------------------------------------------------------------------------
# Framework Detection Heuristics
# ---------------------------------------------------------------------------

# Frameworks that apply when processing personal data
_PERSONAL_DATA_FRAMEWORKS: Set[AustraliaRegulatoryFramework] = {
    AustraliaRegulatoryFramework.PRIVACY_ACT,
}

# Frameworks that apply to high-risk AI systems
_HIGH_RISK_AI_FRAMEWORKS: Set[AustraliaRegulatoryFramework] = {
    AustraliaRegulatoryFramework.AI_ETHICS,
    AustraliaRegulatoryFramework.SAFETY_STANDARD,
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def query_australia_regulatory_surface(
    entity_id: str,
    *,
    processes_personal_data: bool = False,
    is_high_risk_ai: bool = False,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "AU",
    jurisdiction: str = "AU",
) -> dict:
    """
    Query the unified Australia regulatory surface for an entity.

    Retrieves applicable records from all Australia regulatory modules and
    returns a unified query result as a dictionary.

    Emits: au_regulatory_surface_accessed event to ImmutableEventLog.

    Args:
        entity_id:                Entity identifier
        processes_personal_data:  True if entity processes personal data
        is_high_risk_ai:          True if entity deploys high-risk AI
        trace_id:                  Trace identifier for event log
        turn_number:               Turn number for event log
        sequence:                  Sequence number for event log
        region:                    Region code (default "AU")
        jurisdiction:              Jurisdiction code (default "AU")

    Returns:
        Dictionary with APP compliance record, NDB breach records,
        AI Ethics assessments, s13G violations, and applicable frameworks.
    """
    from src.protocols.runtime.compliance.australia import app_module, ndb_module, ai_ethics_module, s13g_module, safety_standard_module

    # Query each module
    app_compliance = app_module.get_app_compliance_record(entity_id)

    open_breaches = ndb_module.get_open_breaches()
    entity_open_breaches = [
        b for b in open_breaches if b.entity_id == entity_id
    ]

    # Query AI Ethics assessments
    ai_ethics_assessments = ai_ethics_module.get_ai_ethics_assessments()

    # Query Safety Standard assessments
    safety_assessments = safety_standard_module.get_safety_standard_assessments()

    # Query s13G civil penalty violations
    s13g_violations = s13g_module.get_s13g_violations(entity_id=entity_id)
    s13g_assessment = s13g_module.get_s13g_assessment(entity_id=entity_id)

    # Determine applicable frameworks
    applicable_frameworks = get_applicable_australian_frameworks(
        processes_personal_data=processes_personal_data,
        is_high_risk_ai=is_high_risk_ai,
    )

    result = {
        "entity_id": entity_id,
        "app_compliance": app_compliance,
        "open_breaches": entity_open_breaches,
        "ai_ethics_assessments": [
            {
                "principle_name": a.principle_name,
                "score": a.score,
                "assessment_notes": a.assessment_notes,
                "assessed_at": a.assessed_at,
            }
            for a in ai_ethics_assessments
        ],
        "s13g_violations": [
            {
                "violation_id": v.violation_id,
                "interference_type": v.interference_type,
                "severity": v.severity,
                "description": v.description,
                "estimated_penalty_aud": v.estimated_penalty_aud,
                "detected_at": v.detected_at,
                "oaic_notified": v.oaic_notified,
                "enforcement_action": v.enforcement_action,
            }
            for v in s13g_violations
        ],
        "s13g_assessment": (
            {
                "total_violations": s13g_assessment.total_violations,
                "total_estimated_penalty_aud": s13g_assessment.total_estimated_penalty_aud,
                "highest_severity": s13g_assessment.highest_severity,
                "oaic_notified": s13g_assessment.oaic_notified,
                "assessed_at": s13g_assessment.assessed_at,
            }
            if s13g_assessment is not None
            else None
        ),
        "safety_standard_assessments": [
            {
                "guardrail_name": a.guardrail_name,
                "score": a.score,
                "assessment_notes": a.assessment_notes,
                "assessed_at": a.assessed_at,
            }
            for a in safety_assessments
        ],
        "applicable_frameworks": [f.value for f in applicable_frameworks],
        "queried_at": datetime.now(timezone.utc).isoformat(),
    }

    # Emit access event
    _emit_surface_access_event(
        result=result,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    return result


def get_applicable_australian_frameworks(
    *,
    processes_personal_data: bool = False,
    is_high_risk_ai: bool = False,
) -> Tuple[AustraliaRegulatoryFramework, ...]:
    """
    Determine which Australia regulatory frameworks apply.

    Args:
        processes_personal_data: True if entity processes personal data
        is_high_risk_ai:          True if entity deploys high-risk AI

    Returns:
        Tuple of applicable AustraliaRegulatoryFramework values
    """
    frameworks: List[AustraliaRegulatoryFramework] = []

    if processes_personal_data:
        frameworks.extend(_PERSONAL_DATA_FRAMEWORKS)

    if is_high_risk_ai:
        frameworks.append(AustraliaRegulatoryFramework.AI_ETHICS)

    return tuple(frameworks) if frameworks else ()


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_surface_access_event(
    result: dict,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit au_regulatory_surface_accessed to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "au_regulatory_surface_accessed"
    payload = {
        "entity_id": result["entity_id"],
        "applicable_frameworks": result["applicable_frameworks"],
        "accessed_at": result["queried_at"],
    }

    return event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=event_type,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )


def _get_event_log():
    """Get the ImmutableEventLog instance if available."""
    try:
        from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

        from pathlib import Path
        import os

        root = os.environ.get("INNERLIGHT_ROOT", "")
        if root:
            log_path = Path(root) / "runtime_state" / "event_log.jsonl"
        else:
            log_path = Path(__file__).resolve().parents[3] / "runtime_state" / "event_log.jsonl"

        if log_path.parent.exists():
            return ImmutableEventLog(log_path, enable_crypto=False)
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None
