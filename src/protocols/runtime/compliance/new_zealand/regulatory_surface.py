# coding: utf-8
"""
runtime/compliance/new_zealand/regulatory_surface.py -- WQ-UNI-3079, WQ-UNI-3080

Unified New Zealand Regulatory Query Surface.

Consumes the IPP compliance module and NPB breach module, providing a unified
query interface for the Privacy Act 2020:

  - Information Privacy Principles (IPPs 1-13) [WQ-UNI-3079]
  - Notifiable Privacy Breach (NPB) scheme, Part 7 Subpart 3 [WQ-UNI-3080]

This module EMITs:
  - nz_regulatory_surface_accessed

This module CONSUMES:
  - runtime/compliance/new_zealand/ipps_module.py
  - runtime/compliance/new_zealand/npb_module.py

Emit/consume contract per architect design section 6.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

from src.protocols.runtime.compliance.new_zealand.schema import (
    NZPrivacyFramework,
    IPPComplianceRecord,
)

from src.protocols.runtime.compliance.new_zealand.npb_module import (
    NewZealandRegulatoryFramework as NPBRegulatoryFramework,
    NPBBreachRecord,
)


# ---------------------------------------------------------------------------
# Framework Detection Heuristics
# ---------------------------------------------------------------------------

# Privacy Act 2020 applies to any agency processing personal information in NZ
_PERSONAL_DATA_FRAMEWORKS: Set[NZPrivacyFramework] = {
    NZPrivacyFramework.NZ_PRIVACY_ACT,
}

# Health Information Privacy Code (future / for reference)
_HEALTH_DATA_FRAMEWORKS: Set[NZPrivacyFramework] = set()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def query_new_zealand_regulatory_surface(
    entity_id: str,
    *,
    processes_personal_data: bool = False,
    processes_health_data: bool = False,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "NZ",
    jurisdiction: str = "NZ",
) -> dict:
    """
    Query the unified New Zealand regulatory surface for an entity.

    Retrieves applicable records from the NZ IPP compliance module and
    NPB breach module, returning a unified query result as a dictionary.

    Emits: nz_regulatory_surface_accessed event to ImmutableEventLog.

    Args:
        entity_id:                  Entity identifier
        processes_personal_data:    True if entity processes personal data
        processes_health_data:      True if entity processes health information
        trace_id:                   Trace identifier for event log
        turn_number:                Turn number for event log
        sequence:                   Sequence number for event log
        region:                     Region code (default "NZ")
        jurisdiction:               Jurisdiction code (default "NZ")

    Returns:
        Dictionary with IPP compliance record, NPB breach records,
        and applicable frameworks.
    """
    from src.protocols.runtime.compliance.new_zealand import ipps_module, npb_module

    # Query IPP compliance
    ipp_compliance = ipps_module.get_ipp_compliance_record(entity_id)

    # Query NPB open breaches
    open_breaches = npb_module.get_open_npb_breaches()
    entity_open_breaches = [
        b for b in open_breaches if b.entity_id == entity_id
    ]

    # Determine applicable frameworks
    applicable_frameworks = get_applicable_nz_frameworks(
        processes_personal_data=processes_personal_data,
    )

    result = {
        "entity_id": entity_id,
        "ipp_compliance": ipp_compliance,
        "open_npb_breaches": [
            {
                "notification_id": b.notification_id,
                "status": b.status,
                "breach_description": b.breach_description,
                "serious_harm_likely": b.serious_harm_likely,
                "affected_individuals_notified": b.affected_individuals_notified,
                "notification_date": b.notification_date,
            }
            for b in entity_open_breaches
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


def get_applicable_nz_frameworks(
    *,
    processes_personal_data: bool = False,
    processes_health_data: bool = False,
) -> Tuple[NZPrivacyFramework, ...]:
    """
    Determine which New Zealand regulatory frameworks apply.

    Args:
        processes_personal_data: True if entity processes personal data
        processes_health_data:   True if entity processes health information

    Returns:
        Tuple of applicable NZPrivacyFramework values
    """
    frameworks: List[NZPrivacyFramework] = []

    if processes_personal_data:
        frameworks.extend(_PERSONAL_DATA_FRAMEWORKS)

    if processes_health_data:
        frameworks.extend(_HEALTH_DATA_FRAMEWORKS)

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
    """Emit nz_regulatory_surface_accessed to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "nz_regulatory_surface_accessed"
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
