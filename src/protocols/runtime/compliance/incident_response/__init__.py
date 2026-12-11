# WQ-UNI-110
"""
WQ-UNI-110 — HITRUST CSF 12.b Incident Response Procedure Module.

This module implements an actionable incident response procedure satisfying
HITRUST CSF 12.b (Incident Response and Management) requirements.

Exports:
  - IncidentPhase: Enumeration of incident response phases
  - IncidentSeverity: Classification of incident severity levels
  - IncidentCategory: Classification of incident categories
  - IncidentSource: Source of incident detection
  - EvidenceReference: Immutable reference to UCL-014 evidence
  - DetectionInput: Input from WQ-UNI-006/007 detection infrastructure
  - IncidentRecord: Core incident record
  - PhaseAction: Action taken during an incident phase
  - ContainmentStrategy: Containment strategy record
  - EradicationRecord: Eradication actions record
  - RecoveryRecord: Recovery actions record
  - LessonsLearned: Post-incident review record
  - IRProcedure: Incident response procedure definition
  - IncidentReport: Comprehensive incident report
  - IncidentResponseEngine: Engine for managing incident lifecycle
  - create_hitrust_compliant_engine: Convenience constructor
  - get_procedure_definition: Get default procedure definition
"""

from src.protocols.runtime.compliance.incident_response.schema import (
    IncidentPhase,
    IncidentSeverity,
    IncidentCategory,
    IncidentSource,
    EvidenceReference,
    DetectionInput,
    IncidentRecord,
    PhaseAction,
    ContainmentStrategy,
    EradicationRecord,
    RecoveryRecord,
    LessonsLearned,
    IRProcedure,
    IncidentReport,
)
from src.protocols.runtime.compliance.incident_response.engine import (
    IncidentResponseEngine,
    create_hitrust_compliant_engine,
    get_procedure_definition,
)

__all__ = [
    # Enumerations
    "IncidentPhase",
    "IncidentSeverity",
    "IncidentCategory",
    "IncidentSource",
    # Schema types
    "EvidenceReference",
    "DetectionInput",
    "IncidentRecord",
    "PhaseAction",
    "ContainmentStrategy",
    "EradicationRecord",
    "RecoveryRecord",
    "LessonsLearned",
    "IRProcedure",
    "IncidentReport",
    # Engine
    "IncidentResponseEngine",
    "create_hitrust_compliant_engine",
    "get_procedure_definition",
]
