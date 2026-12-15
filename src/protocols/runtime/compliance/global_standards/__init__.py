# WQ-UNI-014
"""
Global Standards Mapping package.

Exposes schema types and the GlobalStandardsMapper for mapping internal
controls to global compliance standards (ISO 27001, SOC 2, HITRUST CSF,
ISO 42001).
"""

from .schema import (
    GlobalStandard,
    ControlStatus,
    StandardControlMapping,
    GlobalStandardsReport,
)
from .mapper import GlobalStandardsMapper

__all__ = [
    "GlobalStandard",
    "ControlStatus",
    "StandardControlMapping",
    "GlobalStandardsReport",
    "GlobalStandardsMapper",
]
