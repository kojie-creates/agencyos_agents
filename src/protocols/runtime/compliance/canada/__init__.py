# WQ-UNI-390
"""
runtime/compliance/canada/__init__.py -- WQ-UNI-390

Canada PIPEDA + AIDA Compliance Module.

Canada/
├── aida/           -- AI and Data Act (Bill C-27) enforcement engines
├── pipeda/         -- PIPEDA fair information principles engines
└── jurisdiction_binding.py -- CA + CA-ON framework wiring

AIDA status: AIDA is not yet in force. All AIDA controls emit pending_applicability
until royal assent + transition period. Confirm legislative status and set
effective_from in RegulatoryFramework store before activating enforcement.

PIPEDA status: PIPEDA is in force (in force since 2000, amended 2015).
"""

from __future__ import annotations

from src.protocols.runtime.compliance.canada.aida import (
    AIDAProhibitedPracticesEngine,
    AIDAHighImpactClassifier,
    AIDATransparencyObligationsEngine,
    AIDAAccuracyObligationEngine,
)
from src.protocols.runtime.compliance.canada.pipeda import (
    PIPEDAFairPrinciplesEngine,
    PIPEDAConsentFramework,
    PIPEDADataSubjectRightsEngine,
    PIPEDARetentionLimitsEngine,
)
from src.protocols.runtime.compliance.canada.jurisdiction_binding import (
    CANADA_JURISDICTION_RULES,
    PIPEDAStatus,
    AIDAStatus,
)

__all__ = [
    # AIDA
    "AIDAProhibitedPracticesEngine",
    "AIDAHighImpactClassifier",
    "AIDATransparencyObligationsEngine",
    "AIDAAccuracyObligationEngine",
    # PIPEDA
    "PIPEDAFairPrinciplesEngine",
    "PIPEDAConsentFramework",
    "PIPEDADataSubjectRightsEngine",
    "PIPEDARetentionLimitsEngine",
    # Jurisdiction binding
    "CANADA_JURISDICTION_RULES",
    "PIPEDAStatus",
    "AIDAStatus",
]
