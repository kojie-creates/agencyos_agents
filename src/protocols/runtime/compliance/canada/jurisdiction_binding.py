# WQ-UNI-390
"""
runtime/compliance/canada/jurisdiction_binding.py -- WQ-UNI-390

Canada CA + CA-ON Jurisdiction Framework Wiring.

Defines:
  - PIPEDA and AIDA framework status records
  - CA jurisdiction binding rules for AIDA + PIPEDA
  - CA-ON jurisdiction binding for PHIPA (coexists with PIPEDA)

AIDA status: AIDA is not yet in force. All AIDA controls emit pending_applicability
until royal assent + transition period. Confirm legislative status and set
effective_from in RegulatoryFramework store before activating enforcement.

PHIPA note: PHIPA (Ontario health privacy) is out of scope for this ticket but
is noted here for future implementation. CA-ON still maps to PHIPA.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - PIPEDA (in force since 2000, amended 2015)
    - AIDA / Bill C-27 (not yet in force as of 2026-04-21)
    - PHIPA (Ontario health privacy — noted for future)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Framework Status
# ---------------------------------------------------------------------------

class FrameworkRegulatoryStatus(str, Enum):
    """
    Regulatory framework status.

    Values:
        IN_FORCE       — Framework is enacted and enforceable
        PROPOSED       — Framework is proposed but not yet in force
        PENDING        — Awaiting royal assent or transition period
    """
    IN_FORCE = "in_force"
    PROPOSED = "proposed"
    PENDING = "pending"


# ---------------------------------------------------------------------------
# Framework Status Records
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PIPEDAStatus:
    """
    PIPEDA regulatory status record.

    PIPEDA is in force and fully enforceable.
    """
    framework_id: str = "PIPEDA"
    status: FrameworkRegulatoryStatus = FrameworkRegulatoryStatus.IN_FORCE
    effective_from: str = "2000-04-01T00:00:00Z"  # Original in-force date
    amended_date: str = "2015-11-01T00:00:00Z"   # 2015 amendments


@dataclass(frozen=True)
class AIDAStatus:
    """
    AIDA regulatory status record.

    AIDA (Bill C-27) is not yet in force as of 2026-04-21. Status is PROPOSED/PENDING.
    Controls should emit pending_applicability until effective_from is confirmed
    in RegulatoryFramework store.
    """
    framework_id: str = "AIDA"
    status: FrameworkRegulatoryStatus = FrameworkRegulatoryStatus.PROPOSED
    effective_from: Optional[str] = None  # To be confirmed upon royal assent
    bill_reference: str = "Bill C-27 (3rd Session, 44th Parliament)"
    notes: str = (
        "AIDA is at committee review stage as of 2026-04-21. "
        "Confirm legislative status and set effective_from before activating enforcement."
    )


# ---------------------------------------------------------------------------
# Jurisdiction Binding Rules
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class JurisdictionFrameworkBinding:
    """
    Immutable record of jurisdiction -> framework binding.

    Fields:
        jurisdiction:    Jurisdiction identifier (e.g., "CA", "CA-ON").
        frameworks:       Tuple of framework IDs that apply.
        binding_notes:    Notes about the binding rationale.
    """
    jurisdiction: str
    frameworks: tuple[str, ...]
    binding_notes: str


# Canada jurisdiction binding rules
CANADA_JURISDICTION_RULES: tuple[JurisdictionFrameworkBinding, ...] = (
    JurisdictionFrameworkBinding(
        jurisdiction="CA",
        frameworks=("PIPEDA", "AIDA"),
        binding_notes=(
            "Canada federal jurisdiction. PIPEDA is in force. "
            "AIDA (Bill C-27) is proposed — not yet in force. "
            "AIDA controls emit pending_applicability until effective_from confirmed."
        ),
    ),
    JurisdictionFrameworkBinding(
        jurisdiction="CA-ON",
        frameworks=("PHIPA", "PIPEDA"),
        binding_notes=(
            "Ontario health privacy. PHIPA coexists with PIPEDA for health data. "
            "PHIPA is out of scope for WQ-UNI-390. "
            "Non-health data falls under PIPEDA."
        ),
    ),
)


# ---------------------------------------------------------------------------
# Canada Jurisdiction Engine Helpers
# ---------------------------------------------------------------------------

def get_canada_frameworks(jurisdiction: str) -> tuple[str, ...]:
    """
    Get the applicable framework IDs for a Canada jurisdiction.

    Args:
        jurisdiction: "CA" or "CA-ON"

    Returns:
        Tuple of framework IDs applicable to the jurisdiction.
    """
    for binding in CANADA_JURISDICTION_RULES:
        if binding.jurisdiction == jurisdiction:
            return binding.frameworks
    return ()


def is_framework_in_force(framework_id: str) -> bool:
    """
    Check if a framework is currently in force.

    Args:
        framework_id: "PIPEDA" or "AIDA"

    Returns:
        True if the framework is in force, False otherwise.
    """
    if framework_id == "PIPEDA":
        return PIPEDAStatus().status == FrameworkRegulatoryStatus.IN_FORCE
    if framework_id == "AIDA":
        return AIDAStatus().status == FrameworkRegulatoryStatus.IN_FORCE
    return False


__all__ = [
    "FrameworkRegulatoryStatus",
    "PIPEDAStatus",
    "AIDAStatus",
    "JurisdictionFrameworkBinding",
    "CANADA_JURISDICTION_RULES",
    "get_canada_frameworks",
    "is_framework_in_force",
]
