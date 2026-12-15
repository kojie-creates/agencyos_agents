"""
WQ-UNI-3083 — FedRAMP Cross-Reference Compliance Module.

Provides a FedRAMP assessment engine for NIST SP 800-53 rev5 control compliance
with Low/Moderate/High baseline selection, cross-references to SOC 2,
ISO 27001, and NIST CSF, and ControlViolationWriter integration.

This module is distinct from src.protocols.runtime.compliance.frameworks.fedramp which
was the Phase 2 stub (WQ-UNI-351). The stub now delegates to this engine.

Exports:
    FedRAMPAssessmentEngine      — Assessment engine with violation emission
    FedRAMPCrossReferenceEngine  — Cross-reference lookup engine
    FedRAMPControl               — NIST SP 800-53 control dataclass
    FedRAMPCrossReference        — Cross-reference to external framework
    FedRAMPBaselineProfile       — Baseline control set
    FedRAMPAssessmentResult      — Assessment result dataclass
    FedRAMPPackageType           — Enum of authorization package types
    FedRAMPBaseline              — Enum of impact baselines
    FedRAMPControlStatus         — Enum of control assessment statuses
    FedRAMPControlFamily         — Enum of NIST control families
"""

from src.protocols.runtime.compliance.fedramp.controls import (
    CONTROLS_BY_ID,
    FEDRAMP_ENHANCEMENTS,
    get_control,
    get_control_families,
    get_controls_for_baseline,
)
from src.protocols.runtime.compliance.fedramp.cross_reference import (
    ALL_CROSS_REFERENCES,
    FedRAMPCrossReferenceEngine,
)
from src.protocols.runtime.compliance.fedramp.engine import FedRAMPAssessmentEngine
from src.protocols.runtime.compliance.fedramp.schema import (
    FedRAMPAssessmentResult,
    FedRAMPBaseline,
    FedRAMPBaselineProfile,
    FedRAMPControl,
    FedRAMPControlFamily,
    FedRAMPControlStatus,
    FedRAMPCrossReference,
    FedRAMPPackageType,
)

__all__ = [
    "FedRAMPAssessmentEngine",
    "FedRAMPCrossReferenceEngine",
    "FedRAMPControl",
    "FedRAMPCrossReference",
    "FedRAMPBaselineProfile",
    "FedRAMPAssessmentResult",
    "FedRAMPPackageType",
    "FedRAMPBaseline",
    "FedRAMPControlStatus",
    "FedRAMPControlFamily",
    "CONTROLS_BY_ID",
    "FEDRAMP_ENHANCEMENTS",
    "ALL_CROSS_REFERENCES",
    "get_control",
    "get_controls_for_baseline",
    "get_control_families",
]
