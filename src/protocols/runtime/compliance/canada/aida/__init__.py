# WQ-UNI-390
"""
runtime/compliance/canada/aida/__init__.py -- WQ-UNI-390

AIDA (AI and Data Act, Bill C-27) module.

Exports:
    - AIDAProhibitedPracticesEngine, check_aida
    - AIDAHighImpactClassifier
    - AIDATransparencyObligationsEngine
    - AIDAAccuracyObligationEngine
    - All schema types
"""

from __future__ import annotations

from src.protocols.runtime.compliance.canada.aida.prohibited_practices import (
    AIDAProhibitedPracticesEngine,
    AIDACheckResult,
    AIDAProhibition,
    AIDAViolationRecord,
    AIDA_VIOLATION,
    get_aida_prohibition_label,
    check_aida,
)
from src.protocols.runtime.compliance.canada.aida.high_impact_classifier import (
    AIDAHighImpactClassifier,
)
from src.protocols.runtime.compliance.canada.aida.high_impact_classifier_schema import (
    AIDAImpactTier,
    AIDAImpactClassificationResult,
    AIDAProhibitionSection,
)
from src.protocols.runtime.compliance.canada.aida.transparency_obligations import (
    AIDATransparencyObligationsEngine,
)
from src.protocols.runtime.compliance.canada.aida.transparency_obligations_schema import (
    AIDATransparencyObligation,
    AIDATransparencyNotice,
)
from src.protocols.runtime.compliance.canada.aida.accuracy_obligation import (
    AIDAAccuracyObligationEngine,
)
from src.protocols.runtime.compliance.canada.aida.accuracy_obligation_schema import (
    AIDABiasAssessmentResult,
    AIDAAccuracyThreshold,
)

__all__ = [
    # Prohibited practices
    "AIDAProhibitedPracticesEngine",
    "AIDACheckResult",
    "AIDAProhibition",
    "AIDAViolationRecord",
    "AIDA_VIOLATION",
    "get_aida_prohibition_label",
    "check_aida",
    # High-impact classifier
    "AIDAHighImpactClassifier",
    "AIDAImpactTier",
    "AIDAImpactClassificationResult",
    "AIDAProhibitionSection",
    # Transparency
    "AIDATransparencyObligationsEngine",
    "AIDATransparencyObligation",
    "AIDATransparencyNotice",
    # Accuracy
    "AIDAAccuracyObligationEngine",
    "AIDABiasAssessmentResult",
    "AIDAAccuracyThreshold",
]
