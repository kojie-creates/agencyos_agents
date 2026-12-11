"""
WQ-UNI-3081 — ISO/IEC 27001:2022 Cross-Reference Framework.

Provides a cross-reference engine for ISO/IEC 27001:2022 Annex A ISMS controls,
mapping 93 controls across 4 domains (organizational, people, physical,
technological) to SOC 2 / NIST CSF controls with gap detection and
ControlViolationWriter integration.

This module is distinct from src.protocols.runtime.compliance.frameworks.iso_27001 which
provides GDPR Art 32-specific ISO 27001 mapping (WQ-UNI-351).
"""

from src.protocols.runtime.compliance.iso_27001.mapper import ISO27001Mapper
from src.protocols.runtime.compliance.iso_27001.schema import (
    ISMSAssessmentResult,
    ISMSControl,
    ISO27001Framework,
)

__all__ = [
    "ISMSControl",
    "ISMSAssessmentResult",
    "ISO27001Framework",
    "ISO27001Mapper",
]
