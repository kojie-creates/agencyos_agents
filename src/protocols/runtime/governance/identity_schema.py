"""
WQ-UNI-081 — Digital Identity & Trust Binding Engine (eIDAS2): Schema

Defines the schema for digital identity binding and trust enforcement.

Design constraints:
  - Closed taxonomy: Identity types, trust levels, verification states cannot be extended
  - Explicit verification: All identities must be explicitly verified
  - Deterministic: Identity verification is reproducible under identical conditions
  - Failure on missing: Unverified identity results in explicit failure state
  - eIDAS2 aligned: Compliant with EU Digital Identity Wallet requirements
  - Full auditability: All identity bindings are traceable
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class IdentityType(str, Enum):
    """
    Closed taxonomy of identity types based on eIDAS2.

    Cannot be extended without a new WQ item.
    Aligned with eIDAS2 Regulation (EU) 2024/1183.
    """
    NATURAL_PERSON = "natural_person"      # EU citizen digital identity
    LEGAL_ENTITY = "legal_entity"          # Organization/company identity
    DEVICE = "device"                      # IoT/device identity
    SERVICE = "service"                    # Software service identity
    WALLET = "wallet"                      # EU Digital Identity Wallet
    ORGANIZATION = "organization"          # Public/private organization
    PUBLIC_AUTHORITY = "public_authority"  # Government/public body
    # WQ-UNI-380: eIDAS 2.0 Art 3(19) "trust service provider" — additive,
    # schema-only. Runtime trust-level enforcement is owned by WQ-UNI-381.
    TRUST_SERVICE_PROVIDER = "trust_service_provider"  # Art 3(19) TSP identity


IDENTITY_TYPES = frozenset({
    IdentityType.NATURAL_PERSON,
    IdentityType.LEGAL_ENTITY,
    IdentityType.DEVICE,
    IdentityType.SERVICE,
    IdentityType.WALLET,
    IdentityType.ORGANIZATION,
    IdentityType.PUBLIC_AUTHORITY,
    # WQ-UNI-380: Art 3(19) trust service provider.
    IdentityType.TRUST_SERVICE_PROVIDER,
})


class TrustLevel(str, Enum):
    """
    Closed taxonomy of trust levels based on eIDAS2 Level of Assurance (LoA).

    Cannot be extended without a new WQ item.
    """
    LOA_LOW = "loa_low"              # Low assurance (basic verification)
    LOA_SUBSTANTIAL = "loa_substantial"  # Substantial assurance
    LOA_HIGH = "loa_high"            # High assurance (qualified trust)
    QUALIFIED_TRUST = "qualified_trust"  # Qualified signatures, legal acts


TRUST_LEVELS = frozenset({
    TrustLevel.LOA_LOW,
    TrustLevel.LOA_SUBSTANTIAL,
    TrustLevel.LOA_HIGH,
    TrustLevel.QUALIFIED_TRUST,
})


class VerificationState(str, Enum):
    """
    Closed taxonomy of identity verification states.

    Cannot be extended without a new WQ item.
    """
    UNVERIFIED = "unverified"        # Not yet verified
    PENDING = "pending"              # Verification in progress
    VERIFIED = "verified"            # Successfully verified
    EXPIRED = "expired"              # Verification expired
    REVOKED = "revoked"              # Verification revoked
    SUSPENDED = "suspended"          # Temporarily suspended


VERIFICATION_STATES = frozenset({
    VerificationState.UNVERIFIED,
    VerificationState.PENDING,
    VerificationState.VERIFIED,
    VerificationState.EXPIRED,
    VerificationState.REVOKED,
    VerificationState.SUSPENDED,
})


class BindingType(str, Enum):
    """
    Closed taxonomy of identity-to-action binding types.

    Cannot be extended without a new WQ item.
    """
    ACTION_BINDING = "action_binding"          # Binding to a system action
    DECISION_BINDING = "decision_binding"      # Binding to a decision
    TRANSACTION_BINDING = "transaction_binding"  # Binding to a transaction
    ACCESS_BINDING = "access_binding"          # Binding to access control
    SIGNATURE_BINDING = "signature_binding"    # Binding to qualified signature


BINDING_TYPES = frozenset({
    BindingType.ACTION_BINDING,
    BindingType.DECISION_BINDING,
    BindingType.TRANSACTION_BINDING,
    BindingType.ACCESS_BINDING,
    BindingType.SIGNATURE_BINDING,
})


@dataclass(frozen=True)
class IdentityBindingRecord:
    """
    Immutable record of an identity-to-action binding.

    Created by IdentityBindingEngine.bind_action_to_identity().
    Stored in IdentityStore for audit and compliance tracking.

    Fields:
        binding_id: Unique identifier for this binding
        identity_id: Identifier of the verified identity
        identity_type: Type of identity (closed taxonomy)
        trust_level: Trust level of the identity (eIDAS2 LoA)
        verification_state: Current verification state
        binding_type: Type of binding (closed taxonomy)
        action_or_decision: What is being bound to the identity
        verified_at: ISO8601 timestamp of verification
        verified_by: Identity provider/verifier
        expires_at: Optional expiration timestamp
        deterministic_hash: SHA256 hash for replay validation
        trace_id: Correlation to causal trace for audit
    """
    binding_id: str
    identity_id: str
    identity_type: IdentityType
    trust_level: TrustLevel
    verification_state: VerificationState
    binding_type: BindingType
    action_or_decision: Dict[str, Any]
    verified_at: str
    verified_by: str
    expires_at: Optional[str] = None
    deterministic_hash: str = ""
    trace_id: str = ""

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "binding_id": self.binding_id,
            "identity_id": self.identity_id,
            "identity_type": self.identity_type.value,
            "trust_level": self.trust_level.value,
            "verification_state": self.verification_state.value,
            "binding_type": self.binding_type.value,
            "action_or_decision": self.action_or_decision,
            "verified_at": self.verified_at,
            "verified_by": self.verified_by,
            "expires_at": self.expires_at,
            "deterministic_hash": self.deterministic_hash,
            "trace_id": self.trace_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "IdentityBindingRecord":
        """Create IdentityBindingRecord from dict."""
        return cls(
            binding_id=data["binding_id"],
            identity_id=data["identity_id"],
            identity_type=IdentityType(data["identity_type"]),
            trust_level=TrustLevel(data["trust_level"]),
            verification_state=VerificationState(data["verification_state"]),
            binding_type=BindingType(data["binding_type"]),
            action_or_decision=data["action_or_decision"],
            verified_at=data["verified_at"],
            verified_by=data["verified_by"],
            expires_at=data.get("expires_at"),
            deterministic_hash=data.get("deterministic_hash", ""),
            trace_id=data.get("trace_id", ""),
        )


@dataclass(frozen=True)
class IdentityValidationResult:
    """
    Result of identity validation.

    Created by IdentityBindingEngine.validate_identity_binding().
    Provides validation status with failure reasons if invalid.

    Fields:
        validation_id: Unique identifier for this validation
        identity_id: Identity that was validated
        validation_status: Status (valid, invalid, expired, revoked)
        trust_level_verified: Trust level that was verified
        verification_method: Method used for verification
        validated_at: ISO8601 timestamp of validation
        validated_by: Actor who performed validation
        failure_reasons: List of failure reasons (empty if valid)
    """
    validation_id: str
    identity_id: str
    validation_status: str
    trust_level_verified: TrustLevel
    verification_method: str
    validated_at: str
    validated_by: str
    failure_reasons: List[str]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "validation_id": self.validation_id,
            "identity_id": self.identity_id,
            "validation_status": self.validation_status,
            "trust_level_verified": self.trust_level_verified.value,
            "verification_method": self.verification_method,
            "validated_at": self.validated_at,
            "validated_by": self.validated_by,
            "failure_reasons": self.failure_reasons,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "IdentityValidationResult":
        """Create IdentityValidationResult from dict."""
        return cls(
            validation_id=data["validation_id"],
            identity_id=data["identity_id"],
            validation_status=data["validation_status"],
            trust_level_verified=TrustLevel(data["trust_level_verified"]),
            verification_method=data["verification_method"],
            validated_at=data["validated_at"],
            validated_by=data["validated_by"],
            failure_reasons=data["failure_reasons"],
        )


@dataclass(frozen=True)
class IdentityCoverageReport:
    """
    Aggregated identity binding coverage report.

    Created by IdentityBindingEngine.generate_coverage_report().
    Provides high-level view of identity compliance for governance dashboards.

    Fields:
        report_id: Unique identifier for this report
        generated_at: ISO8601 timestamp of report generation
        total_bindings: Total number of identity bindings
        verified_bindings: Count of verified bindings
        unverified_bindings: Count of unverified bindings
        by_identity_type: Count by identity type
        by_trust_level: Count by trust level
        expired_count: Count of expired bindings
        revoked_count: Count of revoked bindings
        compliance_rate: Ratio of verified bindings (0.0 to 1.0)
    """
    report_id: str
    generated_at: str
    total_bindings: int
    verified_bindings: int
    unverified_bindings: int
    by_identity_type: Dict[str, int]
    by_trust_level: Dict[str, int]
    expired_count: int
    revoked_count: int
    compliance_rate: float

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "total_bindings": self.total_bindings,
            "verified_bindings": self.verified_bindings,
            "unverified_bindings": self.unverified_bindings,
            "by_identity_type": self.by_identity_type,
            "by_trust_level": self.by_trust_level,
            "expired_count": self.expired_count,
            "revoked_count": self.revoked_count,
            "compliance_rate": self.compliance_rate,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "IdentityCoverageReport":
        """Create IdentityCoverageReport from dict."""
        return cls(
            report_id=data["report_id"],
            generated_at=data["generated_at"],
            total_bindings=data["total_bindings"],
            verified_bindings=data["verified_bindings"],
            unverified_bindings=data["unverified_bindings"],
            by_identity_type=data["by_identity_type"],
            by_trust_level=data["by_trust_level"],
            expired_count=data["expired_count"],
            revoked_count=data["revoked_count"],
            compliance_rate=data["compliance_rate"],
        )
