"""
Accessibility compliance — VPAT 2.5 / ACR (Accessibility Conformance Report).

Modules:
    vpat_engine: VpatEngine — frozen dataclass for VPAT 2.5 conformance evaluation.
"""

from src.protocols.runtime.compliance.accessibility.vpat_engine import (
    VpatEngine,
    VpatCriterion,
    VpatSection,
    VpatResult,
    VpatMetaField,
    VpatMetaResult,
    VpatOverview,
)

__all__ = [
    "VpatEngine",
    "VpatCriterion",
    "VpatSection",
    "VpatResult",
    "VpatMetaField",
    "VpatMetaResult",
    "VpatOverview",
]
