"""
GDPR Art 35 DPIA Workflow Engine — WQ-UNI-369.

GDPR Article 35 Data Protection Impact Assessment workflow engine.
Instrument: gdpr-art35-v1

Seven-stage linear workflow:
  1. DESCRIBE_PROCESSING
  2. ASSESS_NECESSITY_PROPORTIONALITY
  3. IDENTIFY_RISKS
  4. EVALUATE_RISKS
  5. DEFINE_MITIGATION
  6. RE_EVALUATE_RESIDUAL_RISK
  7. DPO_CONSULTATION
  8. ATTEST

Reference: GDPR Art 35 (EU) 2016/679; WP29 Guidelines on DPIA (WP248rev1).
"""

from src.protocols.runtime.compliance.gdpr.art35.schema import (
    DPIAStage,
    DPIAStageOutcome,
    StageStatus,
    Likelihood,
    Severity,
    RiskLevel,
    MitigationVerificationStatus,
    NecessityVerdict,
    ProcessingDescription,
    NecessityProportionalityResult,
    Risk,
    RiskAssessment,
    MitigationMeasure,
    DPOOpinion,
    StageResult,
    DPIAAttestation,
)

from src.protocols.runtime.compliance.gdpr.art35.triggers import (
    TriggerCriterion,
    DPIARequirementStatus,
    DPIARequirementResult,
    DPIARequiredEvaluator,
    ProcessingActivity,
    is_dpia_required,
)

from src.protocols.runtime.compliance.gdpr.art35.risk_matrix import (
    compute_risk_level,
    compute_residual_risk_level,
    RiskAssessmentEngine,
)

from src.protocols.runtime.compliance.gdpr.art35.stages import (
    Stage1Input,
    Stage2Input,
    Stage3Input,
    Stage4Input,
    Stage5Input,
    Stage6Input,
    Stage8Input,
    describe_processing,
    assess_necessity_proportionality,
    identify_risks,
    evaluate_risks,
    define_mitigation_measures,
    re_evaluate_residual_risk,
    attest,
)

from src.protocols.runtime.compliance.gdpr.art35.dpo import (
    DPO_CONSULTATION_ADVISORY,
    DPO_CONSULTATION_BLOCKING,
    ConsultationRequirement,
    DPOConsultationRequest,
    DPOConsultationResult,
    OverrideDPOObjection,
    determine_consultation_requirement,
    request_dpo_consultation,
    evaluate_dpo_consultation_outcome,
)

from src.protocols.runtime.compliance.gdpr.art35.engine import (
    DPIAWorkflowEngine,
    DPIAWorkflowStatus,
    DPIAWorkflowError,
    StartDPIAError,
    AdvanceDPIAError,
    DPIAWorkflowRecord,
)

from src.protocols.runtime.compliance.gdpr.art35.conditions import (
    AttestationNotFoundError,
    MalformedAttestationError,
    art35_dpia_complete_condition,
    get_art35_attestation,
)


__all__ = [
    # Schema
    "DPIAStage",
    "DPIAStageOutcome",
    "StageStatus",
    "Likelihood",
    "Severity",
    "RiskLevel",
    "MitigationVerificationStatus",
    "NecessityVerdict",
    "ProcessingDescription",
    "NecessityProportionalityResult",
    "Risk",
    "RiskAssessment",
    "MitigationMeasure",
    "DPOOpinion",
    "StageResult",
    "DPIAAttestation",
    # Triggers
    "TriggerCriterion",
    "DPIARequirementStatus",
    "DPIARequirementResult",
    "DPIARequiredEvaluator",
    "ProcessingActivity",
    "is_dpia_required",
    # Risk matrix
    "compute_risk_level",
    "compute_residual_risk_level",
    "RiskAssessmentEngine",
    # Stages
    "Stage1Input",
    "Stage2Input",
    "Stage3Input",
    "Stage4Input",
    "Stage5Input",
    "Stage6Input",
    "Stage8Input",
    "describe_processing",
    "assess_necessity_proportionality",
    "identify_risks",
    "evaluate_risks",
    "define_mitigation_measures",
    "re_evaluate_residual_risk",
    "attest",
    # DPO
    "DPO_CONSULTATION_ADVISORY",
    "DPO_CONSULTATION_BLOCKING",
    "ConsultationRequirement",
    "DPOConsultationRequest",
    "DPOConsultationResult",
    "OverrideDPOObjection",
    "determine_consultation_requirement",
    "request_dpo_consultation",
    "evaluate_dpo_consultation_outcome",
    # Engine
    "DPIAWorkflowEngine",
    "DPIAWorkflowStatus",
    "DPIAWorkflowError",
    "StartDPIAError",
    "AdvanceDPIAError",
    "DPIAWorkflowRecord",
    # Conditions
    "AttestationNotFoundError",
    "MalformedAttestationError",
    "art35_dpia_complete_condition",
    "get_art35_attestation",
]