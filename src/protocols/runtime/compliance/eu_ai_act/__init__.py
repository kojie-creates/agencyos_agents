# WQ-UNI-086, WQ-UNI-088, WQ-UNI-089, WQ-UNI-245
"""
runtime.compliance.eu_ai_act — EU AI Act compliance controls.

Covers obligations for high-risk AI systems under the EU Artificial
Intelligence Act (Regulation (EU) 2024/1689), including Article 10
data governance requirements, Article 13 transparency & instructions
for use, and Article 15 accuracy, robustness, and cybersecurity controls.

WQ-UNI-245 additions:
    - Art 16-29 conformity pack assembly engine
    - CE marking attestation (Art 19)
    - EU declaration of conformity (Art 18)
    - EU database registration payload (Art 20/23)

WQ-UNI-3182 additions:
    - Art 4 AI literacy enforcement engine

WQ-UNI-3183 additions:
    - Art 20 provider corrective actions and recall duty engine

WQ-UNI-3184 additions:
    - Art 28 deployer obligations engine

WQ-UNI-3185 additions:
    - Art 72 post-market monitoring adequacy assessment engine (relocated by
      WQ-UNI-3467 from Art 49 draft numbering)

WQ-UNI-3181 additions:
    - Art 29 FRIA engine (fundamental rights impact assessment)

WQ-UNI-3435 additions:
    - Art 6(3) exemption filter schema and engine

WQ-UNI-3437 additions:
    - Art 6(4) self-assessment and Article 71 registration package

WQ-UNI-3439 additions:
    - Public authority relationship detector

WQ-UNI-3440 additions:
    - Complex-system / agentic-AI aggregation classifier
"""

from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack import (
    Art1629ConformityPackGenerator,
    Art1629ConformityPack,
    ConformityPackSection,
    ConformitySection,
    TechnicalDocRef,
    RiskMgmtRef,
    DataGovRef,
    TransparencyRef,
    HumanOversightRef,
    AccuracyRef,
    CEMarkingAttestation,
    EUDeclarationOfConformity,
    EUDatabaseRegistrationPayload,
    ConformityPackExportResult,
    ExportFormat,
    ConformityPackError,
    PackAssemblyIncompleteError,
    PackExportError,
    PackNotFoundError,
    CEAttestationError,
    EUDeclarationError,
    EUDatabasePayloadError,
    get_conformity_pack_generator,
    reset_conformity_pack_generator,
    _ALL_REQUIRED_SECTIONS as ALL_REQUIRED_CONFORMITY_SECTIONS,
)

from src.protocols.runtime.compliance.eu_ai_act.art16_29_event_types import (
    art1629_pack_section_bound,
    art1629_pack_generated,
    art1629_pack_export_requested,
    art1629_pack_export_completed,
    art1629_pack_incomplete_violation,
)

from src.protocols.runtime.compliance.eu_ai_act.art6_8_classification_schema import (
    ClassificationAssessment,
    ClassificationRuleType,
    SubstantialModificationAssessment,
)

from src.protocols.runtime.compliance.eu_ai_act.art6_8_classification_rules import (
    HighRiskClassifierEngine,
    classify,
    assess_substantial_modification,
    EU_AI_ACT_ART6_CLASSIFICATION,
    EU_AI_ACT_ART25_SUBSTANTIAL_MODIFICATION,
)

from src.protocols.runtime.compliance.eu_ai_act.art6_3_filter_schema import (
    Art63FilterCondition,
    FilterAssessment,
)

from src.protocols.runtime.compliance.eu_ai_act.art6_3_filter import (
    Art63FilterEngine,
    assess_art6_3_filter,
)

from src.protocols.runtime.compliance.eu_ai_act.art6_4_self_assessment import (
    Art49RegistrationPayload,
    Art64Art49Package,
    Art64Article71Package,
    Art64SelfAssessment,
    Art64SelfAssessmentEngine,
    Article71RegistrationPayload,
    build_art6_4_package,
)

from src.protocols.runtime.compliance.eu_ai_act.eu_db_submission_adapter import (
    SubmissionStatus,
    SubmissionResult,
    SubmissionAdapter,
    HttpEuDbAdapter,
    FilesystemQueueAdapter,
    get_submission_adapter,
)

from src.protocols.runtime.compliance.eu_ai_act.public_authority_detector import (
    PublicAuthorityAssessment,
    PublicAuthorityDetector,
    PublicAuthorityRelationship,
    assess_public_authority_relationship,
)

from src.protocols.runtime.compliance.eu_ai_act.aggregation_classifier import (
    AggregationAssessment,
    AggregationClassifier,
    AggregationKind,
    classify_aggregation,
)

from src.protocols.runtime.compliance.eu_ai_act.art4_ai_literacy import (
    ART4AILiteracyEngine,
    ART4AILiteracyInput,
    ART4AILiteracyAssessment,
)

from src.protocols.runtime.compliance.eu_ai_act.art20_corrective_actions import (
    ART20CorrectiveActionsEngine,
    ART20CorrectiveActionsInput,
    ART20CorrectiveActionsAssessment,
    CorrectiveActionRecord,
)

from src.protocols.runtime.compliance.eu_ai_act.art28_deployer_obligations import (
    ART28DeployerObligationsEngine,
    ART28DeployerObligationsInput,
    ART28DeployerObligationsAssessment,
)

from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_assessment import (
    ART72PostMarketAssessmentEngine,
    ART72PostMarketAssessmentInput,
    ART72PostMarketAssessment,
)

# Deprecated WQ-UNI-3185 names (Art-49 draft numbering). Sourced from the
# shim module so importing them triggers the DeprecationWarning per WQ-UNI-3467 §4b.
from src.protocols.runtime.compliance.eu_ai_act.art49_post_market_monitoring import (  # noqa: F401
    ART49PostMarketMonitoringEngine,
    ART49PostMarketMonitoringInput,
    ART49PostMarketMonitoringAssessment,
)

from src.protocols.runtime.compliance.eu_ai_act.art29_fria import (
    ART29FRIAEngine,
    ART29FRIAInput,
    ART29FRIAAssessment,
    FRIAConstraintRecord,
)

from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire import (
    FriaQuestionnaireEngine,
    FriaAnswer,
)

from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire_engine import (
    FriaOrchestrator,
    FriaQuestionnaireResult,
)

from src.protocols.runtime.compliance.eu_ai_act.dpia_fria_bridge import (
    DpiaFriaBridge,
)

from src.protocols.runtime.compliance.eu_ai_act.annex_iv_sme_bridge import (
    AnnexIVSMEBridge,
)

# WQ-UNI-3452: Provider jurisdiction model for Article 2 extraterritoriality
from src.protocols.runtime.compliance.eu_ai_act.provider_jurisdiction import (
    ProviderJurisdiction,
    EU_MEMBER_STATES,
    Art113TransitionalDate,
)
