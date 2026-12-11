# coding: utf-8
"""
SOC 2 TSC Mapper — WQ-UNI-227.

Programmatically derives TSC->OBEXGATE control mappings from the UCL
criticality registry and the rule_framework_mappings_tsc.json mapping file.

Provides:
  - TSC criterion to UCL control lookup
  - UCL control to TSC criterion lookup (bidirectional mapping)
  - Coverage reporting (per criterion, per control)
  - Evidence location lookup

Design contract: team/handoffs/WQ-UNI-227_architect_design.md
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    UCL_CRITICALITY_REGISTRY,
    get_tier,
    validate_control_id,
)


# ---------------------------------------------------------------------------
# Path constants
# ---------------------------------------------------------------------------

_REPO_ROOT = Path(__file__).resolve().parents[3]
_TSC_MAPPING_PATH = _REPO_ROOT / "context" / "governance" / "rule_framework_mappings_tsc.json"


# ---------------------------------------------------------------------------
# TSC criteria catalog (standard AICPA baseline)
# ---------------------------------------------------------------------------

#: Standard AICPA TSC criteria — Security (Common Criteria + Control Activities),
#: Availability, Processing Integrity, Confidentiality, Privacy.
TSC_CRITERIA: FrozenSet[str] = frozenset({
    # Security — Common Criteria (CC1–CC5)
    "CC1.1", "CC1.2",
    "CC2.1", "CC2.2",
    "CC3.1", "CC3.2",
    "CC4.1", "CC4.2",
    "CC5.1", "CC5.2", "CC5.3",
    # Security — Control Activities (CC6)
    "CC6.1", "CC6.2", "CC6.3", "CC6.4", "CC6.5", "CC6.6", "CC6.7", "CC6.8", "CC6.9",
    # Availability
    "A1.1", "A1.2", "A1.3",
    # Processing Integrity
    "PI1.1", "PI1.2", "PI1.3",
    # Confidentiality
    "C1.1", "C1.2",
    # Privacy — Notice/Communication (P1)
    "P1.1", "P1.2", "P1.3", "P1.4", "P1.5", "P1.6", "P1.7", "P1.8", "P1.9",
    # Privacy — Use/Retention/Disposal (P5)
    "P5.1", "P5.2", "P5.3",
    # Privacy — Other (P3/P4/P6 from baseline)
    "P3.1", "P4.1", "P6.1",
})


# ---------------------------------------------------------------------------
# Evidence location types
# ---------------------------------------------------------------------------

class EvidenceLocationType:
    """TSC evidence location type labels."""
    EVENT_LOG = "event_log"
    REPORT = "report"
    API_ENDPOINT = "api_endpoint"


# ---------------------------------------------------------------------------
# Cached mapping data
# ---------------------------------------------------------------------------

_mapping_data: Optional[dict] = None


def _load_mapping_data() -> dict:
    """Load and cache the TSC mapping JSON."""
    global _mapping_data
    if _mapping_data is None:
        with open(_TSC_MAPPING_PATH, "r", encoding="utf-8") as f:
            _mapping_data = json.load(f)
    return _mapping_data


# ---------------------------------------------------------------------------
# Forward mapping: TSC criterion -> UCL controls
# ---------------------------------------------------------------------------

def get_tsc_to_ucl_mapping() -> Dict[str, List[str]]:
    """
    Return the forward mapping: TSC criterion -> list of UCL control IDs.

    Example:
        get_tsc_to_ucl_mapping()["CC6.1"]
        # -> ["UCL-011", "UCL-013"]
    """
    data = _load_mapping_data()
    result: Dict[str, List[str]] = {criterion: [] for criterion in TSC_CRITERIA}
    for mapping in data["mappings"]:
        criterion = mapping["control_id"]
        control_id = mapping["rule_id"]
        if criterion in result:
            result[criterion].append(control_id)
    return result


def get_privacy_controls_for_tsc_criterion(criterion_id: str) -> List[str]:
    """
    Return UCL control IDs mapped to a given P1.x or P5.x privacy criterion.

    Args:
        criterion_id — TSC privacy criterion ID (e.g. "P1.1", "P5.2")

    Returns:
        List of UCL control IDs

    Raises:
        KeyError — If criterion_id is not a privacy criterion (P1.x/P5.x)
    """
    if criterion_id not in TSC_CRITERIA:
        raise KeyError(f"Unknown TSC criterion: {criterion_id!r}")  # pragma: no cover
    if not criterion_id.startswith("P1") and not criterion_id.startswith("P5"):
        raise KeyError(f"Not a privacy criterion: {criterion_id!r}")  # pragma: no cover
    return get_tsc_to_ucl_mapping()[criterion_id]


def get_ucl_controls_for_tsc_criterion(criterion: str) -> List[str]:
    """
    Return the UCL control IDs mapped to a given TSC criterion.

    Args:
        criterion — TSC criterion ID (e.g. "CC6.1")

    Returns:
        List of UCL control IDs

    Raises:
        KeyError — If criterion is not in TSC_CRITERIA
    """
    if criterion not in TSC_CRITERIA:
        raise KeyError(f"Unknown TSC criterion: {criterion!r}")  # pragma: no cover
    return get_tsc_to_ucl_mapping()[criterion]


# ---------------------------------------------------------------------------
# Reverse mapping: UCL control -> TSC criteria
# ---------------------------------------------------------------------------

def get_ucl_to_tsc_mapping() -> Dict[str, List[str]]:
    """
    Return the reverse mapping: UCL control -> list of TSC criterion IDs.

    Example:
        get_ucl_to_tsc_mapping()["UCL-011"]
        # -> ["CC6.1", "CC1.1"]
    """
    data = _load_mapping_data()
    result: Dict[str, List[str]] = {entry.control_id: [] for entry in UCL_CRITICALITY_REGISTRY}
    for mapping in data["mappings"]:
        criterion = mapping["control_id"]
        control_id = mapping["rule_id"]
        if control_id in result:
            result[control_id].append(criterion)
    return result


def get_tsc_criteria_for_ucl_control(control_id: str) -> List[str]:
    """
    Return the TSC criteria mapped to a given UCL control.

    Args:
        control_id — UCL control ID (e.g. "UCL-011")

    Returns:
        List of TSC criterion IDs

    Raises:
        ValueError — If control_id is not a valid UCL ID or not in the TSC mapping
    """
    if not validate_control_id(control_id):
        raise ValueError(f"Invalid UCL control ID: {control_id!r}")  # pragma: no cover
    reverse = get_ucl_to_tsc_mapping()
    if control_id not in reverse:
        raise ValueError(f"UCL control {control_id!r} is not in the TSC mapping")  # pragma: no cover
    return reverse[control_id]


# ---------------------------------------------------------------------------
# Bidirectional lookup (invariant 3: bidirectional)
# ---------------------------------------------------------------------------

def lookup_by_tsc_criterion(criterion: str) -> Dict[str, Any]:
    """
    Lookup all information for a TSC criterion.

    Returns a dict with:
      - criterion_id: TSC criterion ID
      - ucl_controls: list of UCL control IDs
      - coverage: "full" if all required controls are present
    """
    controls = get_ucl_controls_for_tsc_criterion(criterion)
    return {
        "criterion_id": criterion,
        "ucl_controls": controls,
        "coverage": "full" if controls else "none",
    }


def lookup_by_ucl_control(control_id: str) -> Dict[str, Any]:
    """
    Lookup all information for a UCL control.

    Returns a dict with:
      - control_id: UCL control ID
      - tsc_criteria: list of TSC criterion IDs
      - tier: CriticalityTier from the registry
    """
    criteria = get_tsc_criteria_for_ucl_control(control_id)
    tier = get_tier(control_id)
    return {
        "control_id": control_id,
        "tsc_criteria": criteria,
        "tier": tier.value if tier else None,
    }


# ---------------------------------------------------------------------------
# Coverage reporting
# ---------------------------------------------------------------------------

def get_unmapped_tsc_criteria() -> Set[str]:
    """Return TSC criteria with no UCL control mapping."""
    forward = get_tsc_to_ucl_mapping()
    return {c for c, controls in forward.items() if not controls}


def get_unmapped_ucl_controls() -> Set[str]:
    """Return UCL controls with no TSC criterion mapping."""
    reverse = get_ucl_to_tsc_mapping()
    all_ucl = {entry.control_id for entry in UCL_CRITICALITY_REGISTRY}
    return all_ucl - set(reverse.keys())


def get_coverage_summary() -> Dict[str, Any]:
    """
    Return a coverage summary for the TSC mapping.

    Includes:
      - total_tsc_criteria: count
      - mapped_tsc_criteria: count
      - unmapped_tsc_criteria: set
      - total_ucl_controls: count
      - mapped_ucl_controls: count
    """
    unmapped_tsc = get_unmapped_tsc_criteria()
    unmapped_ucl = get_unmapped_ucl_controls()
    return {
        "total_tsc_criteria": len(TSC_CRITERIA),
        "mapped_tsc_criteria": len(TSC_CRITERIA) - len(unmapped_tsc),
        "unmapped_tsc_criteria": sorted(unmapped_tsc),
        "total_ucl_controls": len(UCL_CRITICALITY_REGISTRY),
        "mapped_ucl_controls": len(UCL_CRITICALITY_REGISTRY) - len(unmapped_ucl),
        "unmapped_ucl_controls": sorted(unmapped_ucl),
        "all_tsc_mapped": len(unmapped_tsc) == 0,
        "all_controls_mapped": len(unmapped_ucl) == 0,
    }


# ---------------------------------------------------------------------------
# Evidence location lookup
# ---------------------------------------------------------------------------

#: Standard event type -> evidence location type mapping.
#: Derived from the Emit/Consume table in the architect design.
EVENT_TYPE_EVIDENCE_LOCATIONS: Dict[str, str] = {
    "determinism_check_passed": EvidenceLocationType.EVENT_LOG,
    "determinism_violation": EvidenceLocationType.EVENT_LOG,
    "governance_decision": EvidenceLocationType.EVENT_LOG,
    "enforcement_decision": EvidenceLocationType.EVENT_LOG,
    "ucl_control_violation": EvidenceLocationType.EVENT_LOG,
    "sod_violation": EvidenceLocationType.EVENT_LOG,
    "rule_applied": EvidenceLocationType.EVENT_LOG,
    "override_applied": EvidenceLocationType.EVENT_LOG,
    "human_override": EvidenceLocationType.EVENT_LOG,
    "boundary_check": EvidenceLocationType.EVENT_LOG,
    "actor_attribution": EvidenceLocationType.EVENT_LOG,
    "state_snapshot": EvidenceLocationType.EVENT_LOG,
    "audit_export": EvidenceLocationType.EVENT_LOG,
    "escalation_trigger_sent": EvidenceLocationType.EVENT_LOG,
    "alert_dispatched": EvidenceLocationType.EVENT_LOG,
    "alert_confirmed": EvidenceLocationType.EVENT_LOG,
    "alert_delivery_failed": EvidenceLocationType.EVENT_LOG,
    "governance_incident": EvidenceLocationType.EVENT_LOG,
    "rtk_cross_framework_violation": EvidenceLocationType.EVENT_LOG,
    # Shadow-mode only (not in TSC Emit/Consume)
    "shadow_decision_recorded": EvidenceLocationType.EVENT_LOG,
    "shadow_mode_transition": EvidenceLocationType.EVENT_LOG,
}

#: Report types and their evidence location.
REPORT_TYPE_LOCATIONS: Dict[str, str] = {
    "compliance_posture": EvidenceLocationType.REPORT,
    "violation_summary": EvidenceLocationType.REPORT,
    "exception_activity": EvidenceLocationType.REPORT,
    "ownership_coverage": EvidenceLocationType.REPORT,
}


def get_evidence_location_type(evidence_ref: str) -> str:
    """
    Classify an evidence reference string into its evidence location type.

    Args:
        evidence_ref — An evidence reference string (event type, report name, or API path)

    Returns:
        One of: "event_log", "report", "api_endpoint"

    Heuristic:
        - If it contains "/" and starts with "/api" → api_endpoint
        - If it's in EVENT_TYPE_EVIDENCE_LOCATIONS → event_log
        - If it's in REPORT_TYPE_LOCATIONS → report
        - Otherwise → "unknown"
    """
    if isinstance(evidence_ref, str):
        if evidence_ref.startswith("/api"):
            return EvidenceLocationType.API_ENDPOINT
        if evidence_ref in EVENT_TYPE_EVIDENCE_LOCATIONS:
            return EvidenceLocationType.EVENT_LOG
        if evidence_ref in REPORT_TYPE_LOCATIONS:
            return EvidenceLocationType.REPORT
    return "unknown"


# ---------------------------------------------------------------------------
# Public exports
# ---------------------------------------------------------------------------

__all__ = [
    "TSC_CRITERIA",
    "EvidenceLocationType",
    "get_tsc_to_ucl_mapping",
    "get_ucl_controls_for_tsc_criterion",
    "get_privacy_controls_for_tsc_criterion",
    "get_ucl_to_tsc_mapping",
    "get_tsc_criteria_for_ucl_control",
    "lookup_by_tsc_criterion",
    "lookup_by_ucl_control",
    "get_unmapped_tsc_criteria",
    "get_unmapped_ucl_controls",
    "get_coverage_summary",
    "get_evidence_location_type",
    "EVENT_TYPE_EVIDENCE_LOCATIONS",
    "REPORT_TYPE_LOCATIONS",
]
