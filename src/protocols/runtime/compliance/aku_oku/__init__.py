"""
Aku/Oku Data Governance Framework -- WQ-UNI-3087.

Service Boundary: Compliance (WQ-UNI-3505 REQ-3505-004)
Owns the enforcement decision pipeline. Aku/Oku is the Indigenous data
sovereignty pre-gate (Phase 3, Indigenous-only scope). Broader admissibility
module (runtime/admissibility/) owns general-purpose governance gates.
Compliance report export (artifacts.py compliance_report type) is
compliance-owned even though it shares artifacts.py with evidence.

Structural enforcement of the Aku/Oku Maori data governance distinction
inside OBEXGATE. A-category (consent-managed) and O-category (relationships
of belonging) are enforced as distinct structural paths at the gate level,
not as policy labels.

Design authority: WQ-UNI-3087 architect design
Framework authority: Lisa Pizzoni (InDA) -- used with written permission
"""

from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
    AkuOkuClassificationResult,
    AuthorityValidationResult,
    SplitHandlingDirective,
    AkuOkuTraceRecord,
    ConsentBasis,
    Jurisdiction,
    PermittedAction,
    FieldLevelContract,
    CLASSIFICATION_CONFIDENCE_THRESHOLD,
    DEFAULT_CLASSIFICATION_RULES,
    AKU_OKU_FRAMEWORK_ORIGIN,
)

from src.protocols.runtime.compliance.aku_oku.classifier import (
    AkuOkuClassifierEngine,
)

from src.protocols.runtime.compliance.aku_oku.authority_gate import (
    AkuOkuAuthorityGate,
    CollectiveAuthorityResolver,
)

from src.protocols.runtime.compliance.aku_oku.prism_integration import (
    AkuOkuPrismIntegration,
    build_o_category_trace,
    should_trace_classification,
)

from src.protocols.runtime.compliance.aku_oku.escalation import (
    AkuOkuClassificationView,
    GovernanceEscalationLevel,
    GovernanceEscalationEngine,
    OperationContext,
    EscalationResult,
    HeldElement,
    AuthorityHoldRecord,
    AuthorityAttestation,
    BlackProhibitionRecord,
)

from src.protocols.runtime.compliance.aku_oku.ucl013_bridge import (
    AkuOkuBridge,
    AkuOkuBridgeResult,
    DataElementInput,
    ConsentContext,
    TaggedElement,
    BlockedElement,
)

__all__ = [
    # Schema
    "AkuOkuCategory",
    "AkuOkuClassificationResult",
    "AuthorityValidationResult",
    "SplitHandlingDirective",
    "AkuOkuTraceRecord",
    "ConsentBasis",
    "Jurisdiction",
    "PermittedAction",
    "FieldLevelContract",
    "CLASSIFICATION_CONFIDENCE_THRESHOLD",
    "DEFAULT_CLASSIFICATION_RULES",
    "AKU_OKU_FRAMEWORK_ORIGIN",
    # Classifier
    "AkuOkuClassifierEngine",
    # Authority
    "AkuOkuAuthorityGate",
    "CollectiveAuthorityResolver",
    # PRISM
    "AkuOkuPrismIntegration",
    "build_o_category_trace",
    "should_trace_classification",
    # Escalation
    "GovernanceEscalationLevel",
    "GovernanceEscalationEngine",
    "OperationContext",
    "EscalationResult",
    "HeldElement",
    "AuthorityHoldRecord",
    "AuthorityAttestation",
    "BlackProhibitionRecord",
    # Bridge
    "AkuOkuBridge",
    "AkuOkuBridgeResult",
    "DataElementInput",
    "ConsentContext",
    "TaggedElement",
    "BlockedElement",
]
