# WQ-UNI-102 / WQ-UNI-3524
"""
runtime.compliance.iso_42001 -- ISO 42001 AI management system compliance controls.

Covers ISO/IEC 42001 requirements for AI management systems, including risk
assessment (Clause 6.1), personnel competence (Clause 7.2/7.3), lifecycle
documentation (Annex A.8.4), and the canonical requirement matrix covering
Clauses 4-10 and Annex A (WQ-UNI-3524).
"""

from src.protocols.runtime.compliance.iso_42001.engine import ISO42001Engine
from src.protocols.runtime.compliance.iso_42001.lifecycle_documentation import (
    LifecycleDocumentationEngine,
)
from src.protocols.runtime.compliance.iso_42001.personnel_competence import (
    PersonnelCompetenceEngine,
    PersonnelCompetenceStore,
)
from src.protocols.runtime.compliance.iso_42001.requirement_matrix import (
    ApplicabilityRegister,
    ClauseEntry,
    ClauseStatus,
    register,
)
from src.protocols.runtime.compliance.iso_42001.risk_assessment import (
    RiskAssessmentEngine,
    RiskAssessmentStore,
)

__all__ = [
    "ApplicabilityRegister",
    "ClauseEntry",
    "ClauseStatus",
    "ISO42001Engine",
    "LifecycleDocumentationEngine",
    "PersonnelCompetenceEngine",
    "PersonnelCompetenceStore",
    "RiskAssessmentEngine",
    "RiskAssessmentStore",
    "register",
]
