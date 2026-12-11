"""
WQ-UNI-493 — OBEXGATE Referral Partner Certification Programme.

Greenfield module for the OBEXGATE referral partner certification programme.
Implements a strict authority boundary between Niti Logic (standards) and
OBEXGATE (credential issuance), with Ed25519-signed credentials.

Public API:
    - schema: Frozen dataclasses for all entities
    - provider: NitiLogicStandardProvider abstract interface
    - store: CertificationStore (in-memory)
    - signing: PartnerCredentialSigner (Ed25519)
    - certifier: CertificationEngine (eligibility, issue, renew, revoke)
    - verifier: CredentialVerifier (signature + status)
    - exceptions: Custom exception hierarchy
"""

from src.protocols.runtime.partner_certification.certifier import CertificationEngine
from src.protocols.runtime.partner_certification.exceptions import (
    EligibilityError,
    NotFoundError,
    PartnerCertificationError,
    SigningError,
    VerificationError,
)
from src.protocols.runtime.partner_certification.provider import NitiLogicStandardProvider
from src.protocols.runtime.partner_certification.schema import (
    AssessmentRecord,
    CertificationTierDefinition,
    CompetencyDomain,
    CompetencyRequirement,
    Credential,
    EligibilityResult,
    Partner,
    PartnerCertification,
    VerificationResult,
)
from src.protocols.runtime.partner_certification.signing import PartnerCredentialSigner
from src.protocols.runtime.partner_certification.store import CertificationStore
from src.protocols.runtime.partner_certification.verifier import CredentialVerifier

__all__ = [
    # Schema
    "CompetencyDomain",
    "CompetencyRequirement",
    "CertificationTierDefinition",
    "Partner",
    "AssessmentRecord",
    "PartnerCertification",
    "Credential",
    "EligibilityResult",
    "VerificationResult",
    # Provider
    "NitiLogicStandardProvider",
    # Store
    "CertificationStore",
    # Signing
    "PartnerCredentialSigner",
    # Engine
    "CertificationEngine",
    # Verifier
    "CredentialVerifier",
    # Exceptions
    "PartnerCertificationError",
    "EligibilityError",
    "NotFoundError",
    "SigningError",
    "VerificationError",
]
