"""
Adapter Contract Schema - WQ-UNI-3258.

Describes how external high-risk AI systems connect into OBEXGATE runtime
governance layer. Industry-agnostic contract for submitting governed actions,
identity/context, evidence, consent/authority/accountability references, and
runtime enforcement expectations.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# ---------------------------------------------------------------------------
# Enumerations - explicit UNKNOWN/OTHER members for unsupported values
# ---------------------------------------------------------------------------


class AdapterIndustry(str, Enum):
    """Target industry classification for an adapter contract."""
    HEALTHCARE = "healthcare"
    FINANCE = "finance"
    HR = "hr"
    PUBLIC_SECTOR = "public_sector"
    CYBERSECURITY = "cybersecurity"
    INSURANCE = "insurance"
    INFRASTRUCTURE = "infrastructure"
    ENTERPRISE_AUTOMATION = "enterprise_automation"
    OTHER = "other"
    UNKNOWN = "unknown"


class SourceSystemType(str, Enum):
    """Technical integration style of the source system."""
    API = "api"
    EVENT_STREAM = "event_stream"
    WEBHOOK = "webhook"
    BATCH = "batch"
    DATABASE_POLL = "database_poll"
    OTHER = "other"
    UNKNOWN = "unknown"


class RuntimeEnforcementMode(str, Enum):
    """How OBEXGATE should enforce governance on actions from this adapter."""
    BLOCKING = "blocking"
    ADVISORY = "advisory"
    AUDIT_ONLY = "audit_only"
    SHADOW_MODE = "shadow_mode"
    OTHER = "other"
    UNKNOWN = "unknown"


class DataSovereigntyPosture(str, Enum):
    """Data residency and isolation posture required by the source system."""
    ISOLATED = "isolated"
    SHARDED = "sharded"
    REGIONAL = "regional"
    SOVEREIGN_CLOUD = "sovereign_cloud"
    ON_PREMISES = "on_premises"
    OTHER = "other"
    UNKNOWN = "unknown"


class ResourcePressurePosture(str, Enum):
    """Expected resource contention behaviour under load."""
    COOPERATIVE = "cooperative"
    COMPETITIVE = "competitive"
    GUARANTEED = "guaranteed"
    BEST_EFFORT = "best_effort"
    OTHER = "other"
    UNKNOWN = "unknown"


class IdentityLevel(str, Enum):
    """Strength of identity verification the source system provides."""
    NONE = "none"
    BASIC = "basic"
    ATTESTED = "attested"
    VERIFIED = "verified"
    CRYPTOGRAPHIC = "cryptographic"
    OTHER = "other"
    UNKNOWN = "unknown"


class AuthorityLevel(str, Enum):
    """Level of authority attestation for actions submitted by the source."""
    NONE = "none"
    SELF_DECLARED = "self_declared"
    THIRD_PARTY_ATTESTED = "third_party_attested"
    REGULATORY_VERIFIED = "regulatory_verified"
    OTHER = "other"
    UNKNOWN = "unknown"


class ConsentLevel(str, Enum):
    """Consent granularity the source system passes with each action."""
    NONE = "none"
    NOTICE = "notice"
    OPT_OUT = "opt_out"
    OPT_IN = "opt_in"
    EXPLICIT_CONSENT = "explicit_consent"
    OTHER = "other"
    UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# Nested requirement descriptors
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IdentityAuthorityRequirements:
    """Describes identity and authority expectations for an adapter."""
    identity_level: IdentityLevel = IdentityLevel.UNKNOWN
    authority_level: AuthorityLevel = AuthorityLevel.UNKNOWN
    requires_authentication: bool = True
    requires_authorization: bool = True

    def to_dict(self) -> dict:
        return {
            "identity_level": self.identity_level.value,
            "authority_level": self.authority_level.value,
            "requires_authentication": self.requires_authentication,
            "requires_authorization": self.requires_authorization,
        }


@dataclass(frozen=True)
class ConsentEvidenceRequirements:
    """Describes consent and evidence expectations for an adapter."""
    consent_level: ConsentLevel = ConsentLevel.UNKNOWN
    evidence_required: bool = True
    evidence_retention_days: int | None = None

    def to_dict(self) -> dict:
        return {
            "consent_level": self.consent_level.value,
            "evidence_required": self.evidence_required,
            "evidence_retention_days": self.evidence_retention_days,
        }


# ---------------------------------------------------------------------------
# Adapter contract
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AdapterContract:
    """
    Contract describing how an external system connects into OBEXGATE governance.

    Fields
    ------
    adapter_id : str
        Unique stable identifier (snake_case).
    name : str
        Human-readable label.
    version : str
        SemVer-style version (e.g. "1.0.0").
    industry : AdapterIndustry
        Target industry classification.
    source_system_type : SourceSystemType
        Technical integration style.
    supported_action_types : tuple[str, ...]
        Action types this adapter can submit (e.g. "loan_decision", "triage").
    input_event_schema : dict
        Expected payload shape (JSON Schema or field-name-to-type mapping).
    identity_authority_requirements : IdentityAuthorityRequirements
        Identity and authority expectations.
    consent_evidence_requirements : ConsentEvidenceRequirements
        Consent and evidence expectations.
    runtime_enforcement_mode : RuntimeEnforcementMode
        Enforcement mode for this adapter.
    data_sovereignty_posture : DataSovereigntyPosture
        Data residency / isolation posture. Default UNKNOWN.
    resource_pressure_posture : ResourcePressurePosture
        Resource contention behaviour. Default UNKNOWN.
    """

    adapter_id: str
    name: str
    version: str
    industry: AdapterIndustry
    source_system_type: SourceSystemType
    supported_action_types: tuple[str, ...]
    input_event_schema: dict
    identity_authority_requirements: IdentityAuthorityRequirements
    consent_evidence_requirements: ConsentEvidenceRequirements
    runtime_enforcement_mode: RuntimeEnforcementMode
    data_sovereignty_posture: DataSovereigntyPosture = DataSovereigntyPosture.UNKNOWN
    resource_pressure_posture: ResourcePressurePosture = ResourcePressurePosture.UNKNOWN

    def to_dict(self) -> dict:
        return {
            "adapter_id": self.adapter_id,
            "name": self.name,
            "version": self.version,
            "industry": self.industry.value,
            "source_system_type": self.source_system_type.value,
            "supported_action_types": list(self.supported_action_types),
            "input_event_schema": self.input_event_schema,
            "identity_authority_requirements": self.identity_authority_requirements.to_dict(),
            "consent_evidence_requirements": self.consent_evidence_requirements.to_dict(),
            "runtime_enforcement_mode": self.runtime_enforcement_mode.value,
            "data_sovereignty_posture": self.data_sovereignty_posture.value,
            "resource_pressure_posture": self.resource_pressure_posture.value,
        }


@dataclass(frozen=True)
class AdapterContractManifest:
    """
    Lightweight summary of an AdapterContract for listing / discovery.

    Contains only identifying and categorisation fields - no payload schema
    or detailed requirements.
    """

    adapter_id: str
    name: str
    version: str
    industry: AdapterIndustry
    source_system_type: SourceSystemType
    runtime_enforcement_mode: RuntimeEnforcementMode

    def to_dict(self) -> dict:
        return {
            "adapter_id": self.adapter_id,
            "name": self.name,
            "version": self.version,
            "industry": self.industry.value,
            "source_system_type": self.source_system_type.value,
            "runtime_enforcement_mode": self.runtime_enforcement_mode.value,
        }
