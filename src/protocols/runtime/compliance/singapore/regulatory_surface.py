# coding: utf-8
"""
runtime/compliance/singapore/regulatory_surface.py -- WQ-UNI-3068

Unified Singapore Regulatory Query Surface.

Consumes all three Singapore regulatory modules and provides a unified query interface:
  - PDPA (Personal Data Protection Act)
  - MAS AI Governance (FEAT principles)
  - AI Verify testing framework

This module EMITs:
  - sg_regulatory_surface_accessed

This module CONSUMES:
  - runtime/compliance/singapore/pdpa_module.py
  - runtime/compliance/singapore/mas_module.py
  - runtime/compliance/singapore/ai_verify_module.py

Emit/consume contract per architect design.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

from src.protocols.runtime.compliance.singapore.schema import (
    SingaporeRegulatoryFramework,
    PDPAComplianceRecord,
    MASGovernanceRecord,
    AIVerifyTestResult,
)


# ---------------------------------------------------------------------------
# Framework Detection Heuristics
# ---------------------------------------------------------------------------

# PDPA applies to any entity processing personal data in Singapore
_PDPA_FRAMEWORKS: Set[SingaporeRegulatoryFramework] = {
    SingaporeRegulatoryFramework.PDPA,
}

# MAS AI Governance only applies to financial services sector
_FINANCIAL_SERVICES_FRAMEWORKS: Set[SingaporeRegulatoryFramework] = {
    SingaporeRegulatoryFramework.MAS_AI,
}

# AI Verify applies to any AI system (voluntary unless sector mandates)
_AI_SYSTEM_FRAMEWORKS: Set[SingaporeRegulatoryFramework] = {
    SingaporeRegulatoryFramework.AI_VERIFY,
}


# ---------------------------------------------------------------------------
# Singapore Regulatory Surface Query Result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SingaporeRegulatorySurfaceQueryResult:
    """
    Unified query result across all Singapore regulatory instruments.

    Fields:
        entity_id:                Entity identifier
        pdpa_compliance:          PDPA compliance record if exists
        mas_governance:           MAS governance record if exists
        ai_verify_results:        AI Verify test results (most recent)
        applicable_frameworks:    Which frameworks apply to this entity
        queried_at:               ISO8601 UTC
    """
    entity_id: str
    pdpa_compliance: Optional[PDPAComplianceRecord]
    mas_governance: Optional[MASGovernanceRecord]
    ai_verify_results: Optional[List[AIVerifyTestResult]]
    applicable_frameworks: Tuple[SingaporeRegulatoryFramework, ...]
    queried_at: str


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def query_singapore_regulatory_surface(
    entity_id: str,
    *,
    processes_personal_data: bool = False,
    is_financial_services: bool = False,
    has_ai_system: bool = False,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "SG",
    jurisdiction: str = "SG",
) -> SingaporeRegulatorySurfaceQueryResult:
    """
    Query the unified Singapore regulatory surface for an entity.

    Retrieves applicable records from all three Singapore regulatory modules
    and returns a unified query result.

    Emits: sg_regulatory_surface_accessed event to ImmutableEventLog.

    Args:
        entity_id:                Entity identifier
        processes_personal_data: True if entity processes personal data
        is_financial_services:   True if entity is in financial services sector
        has_ai_system:           True if entity deploys AI systems
        trace_id:                Trace identifier for event log
        turn_number:             Turn number for event log
        sequence:                Sequence number for event log
        region:                  Region code (default "SG")
        jurisdiction:            Jurisdiction code (default "SG")

    Returns:
        SingaporeRegulatorySurfaceQueryResult with all applicable records
    """
    from src.protocols.runtime.compliance.singapore import pdpa_module, mas_module, ai_verify_module

    # Query each module
    pdpa_compliance = pdpa_module.get_pdpa_compliance_record(entity_id)
    mas_governance = mas_module.get_mas_governance_record(entity_id)
    ai_verify_results = ai_verify_module.get_test_history(entity_id)

    # Determine applicable frameworks
    applicable_frameworks = get_applicable_singapore_frameworks(
        entity_id,
        processes_personal_data=processes_personal_data,
        is_financial_services=is_financial_services,
        has_ai_system=has_ai_system,
    )

    result = SingaporeRegulatorySurfaceQueryResult(
        entity_id=entity_id,
        pdpa_compliance=pdpa_compliance,
        mas_governance=mas_governance,
        ai_verify_results=ai_verify_results if ai_verify_results else None,
        applicable_frameworks=applicable_frameworks,
        queried_at=datetime.now(timezone.utc).isoformat(),
    )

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


def get_applicable_singapore_frameworks(
    entity_id: str,
    *,
    processes_personal_data: bool = False,
    is_financial_services: bool = False,
    has_ai_system: bool = False,
) -> Tuple[SingaporeRegulatoryFramework, ...]:
    """
    Determine which Singapore regulatory frameworks apply to an entity.

    Args:
        entity_id:                Entity identifier
        processes_personal_data: True if entity processes personal data
        is_financial_services:   True if entity is in financial services sector
        has_ai_system:           True if entity deploys AI systems

    Returns:
        Tuple of applicable SingaporeRegulatoryFramework values
    """
    frameworks: List[SingaporeRegulatoryFramework] = []

    if processes_personal_data:
        frameworks.extend(_PDPA_FRAMEWORKS)

    if is_financial_services:
        frameworks.extend(_FINANCIAL_SERVICES_FRAMEWORKS)

    if has_ai_system:
        frameworks.extend(_AI_SYSTEM_FRAMEWORKS)

    return tuple(frameworks)


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_surface_access_event(
    result: SingaporeRegulatorySurfaceQueryResult,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit sg_regulatory_surface_accessed to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "sg_regulatory_surface_accessed"
    payload = {
        "entity_id": result.entity_id,
        "regulatory_framework": [f.value for f in result.applicable_frameworks],
        "accessed_at": result.queried_at,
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
