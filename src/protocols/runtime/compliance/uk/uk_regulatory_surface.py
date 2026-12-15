# coding: utf-8
"""
runtime/compliance/uk/uk_regulatory_surface.py -- WQ-UNI-225

Unified UK Regulatory Query Surface.

Consumes all four UK regulatory modules and provides a unified query interface:
  - FCA AI/ML compliance
  - PRA SS1/23 model risk
  - UK GDPR divergence
  - UK AI Safety Institute alignment

This module EMITs:
  - uk_regulatory_surface_accessed

This module CONSUMES:
  - runtime/compliance/uk/fca_module.py
  - runtime/compliance/uk/pra_module.py
  - runtime/compliance/uk/uk_gdpr_module.py
  - runtime/compliance/uk/aisi_module.py

Emit/consume contract per architect design §6.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

from src.protocols.runtime.compliance.uk.schema import (
    UKRegulatoryFramework,
    UKRegulatorySurfaceQueryResult,
    FCAAIRegistrationRecord,
    FCAConsumerDutyAssessment,
    PRAModelInventoryEntry,
    PRAModelValidationRecord,
    UKGDPRDivergenceRecord,
    ICOComplaintRecord,
    UKAISafetyInstituteAlignmentRecord,
    SMFDesignationRecord,
)


# ---------------------------------------------------------------------------
# Framework Detection Heuristics
# ---------------------------------------------------------------------------

# Frameworks that apply to financial services systems
_FINANCIAL_SERVICES_FRAMEWORKS: Set[UKRegulatoryFramework] = {
    UKRegulatoryFramework.FCA,
    UKRegulatoryFramework.PRA,
    UKRegulatoryFramework.UK_SMCR,
}

# Frameworks that apply when processing personal data
_PERSONAL_DATA_FRAMEWORKS: Set[UKRegulatoryFramework] = {
    UKRegulatoryFramework.UK_GDPR,
}

# Frameworks that apply to frontier AI / high-risk systems
_HIGH_RISK_AI_FRAMEWORKS: Set[UKRegulatoryFramework] = {
    UKRegulatoryFramework.UK_AISI,
}

# Frameworks that apply to systems making automated decisions
_AUTOMATED_DECISION_FRAMEWORKS: Set[UKRegulatoryFramework] = {
    UKRegulatoryFramework.UK_DUAA,
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def query_uk_regulatory_surface(
    system_id: str,
    *,
    is_financial_services: bool = False,
    processes_personal_data: bool = False,
    is_high_risk_ai: bool = False,
    has_automated_decisions: bool = False,
    include_smcr: bool = False,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> UKRegulatorySurfaceQueryResult:
    """
    Query the unified UK regulatory surface for a system.

    Retrieves applicable records from all four UK regulatory modules and
    returns a unified query result. When include_smcr=True, also queries
    SMCR designation metadata.

    Emits: uk_regulatory_surface_accessed event to ImmutableEventLog.

    Args:
        system_id:                 AI system identifier
        is_financial_services:    True if system is in financial services sector
        processes_personal_data:  True if system processes personal data
        is_high_risk_ai:          True if system is frontier/high-risk AI
        include_smcr:             True to include SMCR designation metadata
        trace_id:                  Trace identifier for event log
        turn_number:               Turn number for event log
        sequence:                  Sequence number for event log
        region:                    Region code (default "UK")
        jurisdiction:              Jurisdiction code (default "UK")

    Returns:
        UKRegulatorySurfaceQueryResult with all applicable records
    """
    from src.protocols.runtime.compliance.uk import fca_module, pra_module, uk_gdpr_module, aisi_module

    # Query each module
    fca_registration = fca_module.get_fca_registration(system_id)
    fca_consumer_duty = fca_module.get_fca_consumer_duty_assessment(system_id)
    pra_model_inventory = pra_module.get_model_inventory_entry(system_id)

    pra_validations = pra_module.get_model_validations(system_id)
    pra_model_validation = pra_validations[-1] if pra_validations else None

    uk_gdpr_divergence = uk_gdpr_module.get_divergence_by_system(system_id)

    ico_complaints = uk_gdpr_module.get_ico_complaints_by_system(system_id)
    ico_complaint = ico_complaints[-1] if ico_complaints else None

    aisi_alignment = aisi_module.get_alignment_record(system_id)

    # Determine applicable frameworks
    applicable_frameworks = get_applicable_frameworks(
        system_id,
        is_financial_services=is_financial_services,
        processes_personal_data=processes_personal_data,
        is_high_risk_ai=is_high_risk_ai,
        has_automated_decisions=has_automated_decisions,
    )

    # Query SMCR designations if requested
    smcr_designations: tuple[SMFDesignationRecord, ...] = ()
    if include_smcr:
        try:
            from src.protocols.runtime.compliance.uk.smcr_module import get_designations_for_system
            smcr_designations = get_designations_for_system(system_id)
        except ImportError:
            pass

    result = UKRegulatorySurfaceQueryResult(
        system_id=system_id,
        fca_registration=fca_registration,
        fca_consumer_duty=fca_consumer_duty,
        pra_model_inventory=pra_model_inventory,
        pra_model_validation=pra_model_validation,
        uk_gdpr_divergence=uk_gdpr_divergence,
        ico_complaint=ico_complaint,
        aisi_alignment=aisi_alignment,
        applicable_frameworks=applicable_frameworks,
        queried_at=datetime.now(timezone.utc).isoformat(),
        smcr_designations=smcr_designations,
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


def get_applicable_frameworks(
    system_id: str,
    *,
    is_financial_services: bool = False,
    processes_personal_data: bool = False,
    is_high_risk_ai: bool = False,
    has_automated_decisions: bool = False,
) -> Tuple[UKRegulatoryFramework, ...]:
    """
    Determine which UK regulatory frameworks apply to a system.

    Args:
        system_id:                AI system identifier
        is_financial_services:   True if system is in financial services sector
        processes_personal_data: True if system processes personal data
        is_high_risk_ai:          True if system is frontier/high-risk AI
        has_automated_decisions:  True if system makes automated decisions

    Returns:
        Tuple of applicable UKRegulatoryFramework values
    """
    frameworks: List[UKRegulatoryFramework] = []

    if is_financial_services:
        frameworks.extend(_FINANCIAL_SERVICES_FRAMEWORKS)

    if processes_personal_data:
        frameworks.append(UKRegulatoryFramework.UK_GDPR)

    if is_high_risk_ai:
        frameworks.append(UKRegulatoryFramework.UK_AISI)

    if has_automated_decisions:
        frameworks.append(UKRegulatoryFramework.UK_DUAA)

    return tuple(frameworks) if frameworks else ()


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_surface_access_event(
    result: UKRegulatorySurfaceQueryResult,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_regulatory_surface_accessed to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_regulatory_surface_accessed"
    payload = {
        "system_id": result.system_id,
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

        if log_path.parent.exists():  # pragma: no cover
            return ImmutableEventLog(log_path, enable_crypto=False)  # pragma: no cover
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None