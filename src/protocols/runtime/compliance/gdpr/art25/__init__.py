"""
GDPR Art 25 Privacy by Design — WQ-UNI-368.

Design-time enforcement contract for GDPR Article 25 data protection
by design and by default.

Modules:
  schema.py        — Core data structures
  checkpoints.py   — Cp1/Cp2/Cp3 validators
  conditions.py    — UnblockingConditions for Cp2 and Cp3
  default_settings.py — DefaultSettingsVerifier
  measures.py     — TOM verification against DPIA risks
  engine.py       — Art25DesignEngine orchestration

Instrument: gdpr-art25-v1
"""

from src.protocols.runtime.compliance.gdpr.art25.schema import (
    Art25CheckpointAttestation,
    Art25DesignAttestation,
    CheckpointOutcome,
    CheckpointResult,
    CheckpointSubmission,
    DefaultSettingsGuarantee,
    OrganisationalMeasure,
    PrivacyByDesignCheckpoints,
    PrivacyByDesignSchema,
    TechnicalMeasure,
    TOMVerificationResult,
)
from src.protocols.runtime.compliance.gdpr.art25.conditions import (
    Art25Cp2UnblockedCondition,
    Art25Cp3UnblockedCondition,
    art25_cp2_unblocked,
    art25_cp3_unblocked,
    get_art25_checkpoint_attestation,
    AttestationNotFoundError,
    MalformedAttestationError,
)
from src.protocols.runtime.compliance.gdpr.art25.checkpoints import (
    Cp1Validator,
    Cp2Validator,
    Cp3Validator,
    CheckpointValidationResult,
    Cp1Input,
    Cp2Input,
    Cp3Input,
)
from src.protocols.runtime.compliance.gdpr.art25.default_settings import (
    DefaultSettingsVerifier,
    DefaultSettingsComparison,
    DefaultSettingsMismatch,
    PrivacyByDesignSchedule,
)
from src.protocols.runtime.compliance.gdpr.art25.measures import (
    TOMVerifier,
    TOMVerificationResult,
    TechnicalMeasureValidator,
    OrganisationalMeasureValidator,
)
from src.protocols.runtime.compliance.gdpr.art25.engine import (
    Art25DesignEngine,
    Art25AssessmentResult,
    GDPRArt25Engine,
    Art25EvaluationRecord,
    ComplianceResult,
)

__all__ = [
    # Schema
    "Art25CheckpointAttestation",
    "Art25DesignAttestation",
    "CheckpointOutcome",
    "CheckpointResult",
    "CheckpointSubmission",
    "DefaultSettingsGuarantee",
    "OrganisationalMeasure",
    "PrivacyByDesignCheckpoints",
    "PrivacyByDesignSchema",
    "TechnicalMeasure",
    "TOMVerificationResult",
    # Conditions
    "Art25Cp2UnblockedCondition",
    "Art25Cp3UnblockedCondition",
    "art25_cp2_unblocked",
    "art25_cp3_unblocked",
    "get_art25_checkpoint_attestation",
    "AttestationNotFoundError",
    "MalformedAttestationError",
    # Checkpoints
    "Cp1Validator",
    "Cp2Validator",
    "Cp3Validator",
    "CheckpointValidationResult",
    "Cp1Input",
    "Cp2Input",
    "Cp3Input",
    # Default Settings
    "DefaultSettingsVerifier",
    "DefaultSettingsComparison",
    "DefaultSettingsMismatch",
    "PrivacyByDesignSchedule",
    # Measures
    "TOMVerifier",
    "TechnicalMeasureValidator",
    "OrganisationalMeasureValidator",
    # Engine
    "Art25DesignEngine",
    "Art25AssessmentResult",
    "GDPRArt25Engine",
    "Art25EvaluationRecord",
    "ComplianceResult",
]
