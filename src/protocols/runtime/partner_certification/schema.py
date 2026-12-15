"""
WQ-UNI-493 — OBEXGATE Referral Partner Certification Programme: Schema.

All core entities are frozen dataclasses — immutable after creation.
Temporal fields use ISO8601 UTC strings. Identifiers are UUID4 strings.

Liability boundary (REQ-WQ-UNI-493-014):
    - PartnerCertification.tier_definition_version pins the version of
      standards under which the cert was issued, establishing a traceability
      anchor for liability disputes.
    - Credential.signing_key_id identifies which OBEXGATE key signed.
    - AssessmentRecord.assessed_by identifies who performed the assessment.
    - AssessmentRecord.evidence_ref links to supporting evidence.
    - Commercial fields (pricing, revenue share) are NOT in core entities.
      They belong in Partner.metadata only (REQ-WQ-UNI-493-013).
"""

from __future__ import annotations

from dataclasses import dataclass


# ---------------------------------------------------------------------------
# CompetencyDomain
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CompetencyDomain:
    """A subject area of competency defined by Niti Logic.

    Domains are referenced by short code (e.g. 'eu_ai_act', 'risk_mgmt',
    'data_governance'). Adding or removing domains does not require a
    schema migration — they are identified by domain_code, not columns.

    Fields:
        domain_code: Short immutable code identifying this domain.
        domain_name: Human-readable name.
        description: Detailed description of what this domain covers.
        source_ref: URI or document reference to the Niti Logic standard
            that defines this domain.
        created_at: ISO8601 UTC timestamp.
        deprecated_at: ISO8601 UTC timestamp when domain was deprecated,
            or None if active.
    """
    domain_code: str
    domain_name: str
    description: str
    source_ref: str
    created_at: str
    deprecated_at: str | None = None

    def to_dict(self) -> dict:
        return {
            "domain_code": self.domain_code,
            "domain_name": self.domain_name,
            "description": self.description,
            "source_ref": self.source_ref,
            "created_at": self.created_at,
            "deprecated_at": self.deprecated_at,
        }


# ---------------------------------------------------------------------------
# CompetencyRequirement
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CompetencyRequirement:
    """A single competency requirement within a tier definition.

    Ties a domain to a required level and assessment method. This is the
    unit of flexibility — requirements can be added or removed from a tier
    definition by creating a new version of the tier definition, without
    any schema migration (REQ-WQ-UNI-493-003).

    Fields:
        domain_code: References CompetencyDomain.domain_code.
        required_level: One of 'awareness', 'working', 'proficient', 'expert'.
        assessment_method: One of 'exam', 'portfolio_review', 'attestation'.
        min_score: Optional minimum passing score (0.0-100.0) for exam-based
            assessment.
        description: Human-readable explanation of what this requirement entails.
    """
    domain_code: str
    required_level: str
    assessment_method: str
    min_score: float | None = None
    description: str = ""

    def to_dict(self) -> dict:
        return {
            "domain_code": self.domain_code,
            "required_level": self.required_level,
            "assessment_method": self.assessment_method,
            "min_score": self.min_score,
            "description": self.description,
        }


# ---------------------------------------------------------------------------
# CertificationTierDefinition
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CertificationTierDefinition:
    """Versioned definition of certification requirements for a tier.

    Niti Logic owns the content of these definitions. OBEXGATE stores and
    versions them. Each definition version is immutable once created.

    The competency_requirements tuple is the key flexibility mechanism —
    requirements can be added or removed between versions without schema
    migration (REQ-WQ-UNI-493-003).

    Fields:
        tier_code: One of 'ASSOC', 'PRACT', 'SR_PRACT' (REQ-WQ-UNI-493-001).
        version: Semantic version string (e.g. '1.0', '2.0').
        tier_name: Human-readable tier name.
        description: Detailed description of this tier.
        competency_requirements: Tuple of required competencies. This is
            the flexible structure — no schema migration needed when
            domains change between versions.
        renewal_period_days: Number of days after which renewal is required
            (REQ-WQ-UNI-493-005).
        validity_period_days: Number of days the credential is valid before
            expiration (may differ from renewal period).
        supersedes_version: Version this definition replaces, or None if
            it is the first version.
        created_at: ISO8601 UTC timestamp.
        deprecated_at: ISO8601 UTC timestamp when this version was
            superseded, or None if current.
    """
    tier_code: str
    version: str
    tier_name: str
    description: str
    competency_requirements: tuple[CompetencyRequirement, ...]
    renewal_period_days: int
    validity_period_days: int
    created_at: str
    supersedes_version: str | None = None
    deprecated_at: str | None = None

    def to_dict(self) -> dict:
        return {
            "tier_code": self.tier_code,
            "version": self.version,
            "tier_name": self.tier_name,
            "description": self.description,
            "competency_requirements": [r.to_dict() for r in self.competency_requirements],
            "renewal_period_days": self.renewal_period_days,
            "validity_period_days": self.validity_period_days,
            "supersedes_version": self.supersedes_version,
            "created_at": self.created_at,
            "deprecated_at": self.deprecated_at,
        }


# ---------------------------------------------------------------------------
# Partner
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Partner:
    """A referral partner registered in the programme.

    Fields:
        partner_id: UUID4 string, stable identifier.
        name: Full name of the individual partner.
        email: Contact email address.
        organization: Organization/company name.
        registered_at: ISO8601 UTC timestamp of registration.
        metadata: Optional flexible metadata (commercial structure, region,
            partner tier override, etc. — NOT part of certification).
            Per REQ-WQ-UNI-493-013, commercial fields go here only.
    """
    partner_id: str
    name: str
    email: str
    organization: str
    registered_at: str
    metadata: dict | None = None

    def to_dict(self) -> dict:
        return {
            "partner_id": self.partner_id,
            "name": self.name,
            "email": self.email,
            "organization": self.organization,
            "registered_at": self.registered_at,
            "metadata": self.metadata or {},
        }


# ---------------------------------------------------------------------------
# AssessmentRecord
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AssessmentRecord:
    """Record of a single competency assessment.

    Assessments are domain-scoped, not tier-scoped (REQ-WQ-UNI-493-011).
    A passing assessment in a domain can apply to any tier that requires it.
    Multiple assessment records may exist per partner per domain (e.g.,
    a partner retakes an exam after failing). The latest passing assessment
    for each required domain is used for certification eligibility.

    Fields:
        assessment_id: UUID4 string.
        partner_id: References Partner.partner_id.
        domain_code: References CompetencyDomain.domain_code.
        tier_code: The tier this assessment was performed for.
        method: Assessment method used (exam, portfolio_review, attestation).
        result: One of 'passed', 'failed', 'pending'.
        score: Numeric score (0.0-100.0), or None if not applicable.
        assessed_by: Identifier of the assessor (Niti Logic entity or
            authorized third party).
        evidence_ref: Optional URI reference to supporting evidence.
        assessed_at: ISO8601 UTC timestamp.
        expires_at: ISO8601 UTC timestamp when this assessment result
            is no longer valid, or None if it does not expire.
    """
    assessment_id: str
    partner_id: str
    domain_code: str
    tier_code: str
    method: str
    result: str
    score: float | None = None
    assessed_by: str = ""
    evidence_ref: str | None = None
    assessed_at: str = ""
    expires_at: str | None = None

    def to_dict(self) -> dict:
        return {
            "assessment_id": self.assessment_id,
            "partner_id": self.partner_id,
            "domain_code": self.domain_code,
            "tier_code": self.tier_code,
            "method": self.method,
            "result": self.result,
            "score": self.score,
            "assessed_by": self.assessed_by,
            "evidence_ref": self.evidence_ref,
            "assessed_at": self.assessed_at,
            "expires_at": self.expires_at,
        }


# ---------------------------------------------------------------------------
# PartnerCertification
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PartnerCertification:
    """Internal record of a partner's certification.

    This is the authoritative state record. The Credential is the
    externally-facing signed artifact derived from this record.

    Fields:
        cert_id: UUID4 string, unique identifier.
        partner_id: References Partner.partner_id.
        tier_code: The certification tier.
        tier_definition_version: Version of CertificationTierDefinition
            this certification was issued under.
        issued_at: ISO8601 UTC timestamp of issuance.
        expires_at: ISO8601 UTC timestamp of expiration.
        renewed_at: ISO8601 UTC timestamp of last renewal, or None if
            never renewed.
        valid: True if the certification is currently active.
        revoked_at: ISO8601 UTC timestamp of revocation, or None.
        revocation_reason: Reason for revocation, or None.
    """
    cert_id: str
    partner_id: str
    tier_code: str
    tier_definition_version: str
    issued_at: str
    expires_at: str
    renewed_at: str | None = None
    valid: bool = True
    revoked_at: str | None = None
    revocation_reason: str | None = None

    def to_dict(self) -> dict:
        return {
            "cert_id": self.cert_id,
            "partner_id": self.partner_id,
            "tier_code": self.tier_code,
            "tier_definition_version": self.tier_definition_version,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "renewed_at": self.renewed_at,
            "valid": self.valid,
            "revoked_at": self.revoked_at,
            "revocation_reason": self.revocation_reason,
        }


# ---------------------------------------------------------------------------
# Credential
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Credential:
    """Signed credential artifact issued to a partner.

    This is the externally-verifiable artifact. It contains an Ed25519
    signature over the credential data hash, enabling offline verification
    (REQ-WQ-UNI-493-009).

    Fields:
        credential_id: UUID4 string, distinct from cert_id.
        cert_id: References PartnerCertification.cert_id.
        partner_id: References Partner.partner_id.
        tier_code: The certification tier.
        partner_name: Partner name (embedded for display in credential).
        issued_at: ISO8601 UTC timestamp.
        expires_at: ISO8601 UTC timestamp.
        valid: Mirror of PartnerCertification.valid at time of issuance.
        credential_hash: SHA-256 hex digest of canonical credential data
            (the bytes that were signed).
        signature: Base64-encoded Ed25519 signature over credential_hash bytes.
        signing_key_id: Identifier of the Ed25519 key used for signing.
        public_key_pem: PEM-encoded Ed25519 public key for verification.
    """
    credential_id: str
    cert_id: str
    partner_id: str
    tier_code: str
    partner_name: str
    issued_at: str
    expires_at: str
    valid: bool
    credential_hash: str
    signature: str
    signing_key_id: str
    public_key_pem: str

    def to_dict(self) -> dict:
        return {
            "credential_id": self.credential_id,
            "cert_id": self.cert_id,
            "partner_id": self.partner_id,
            "tier_code": self.tier_code,
            "partner_name": self.partner_name,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "valid": self.valid,
            "credential_hash": self.credential_hash,
            "signature": self.signature,
            "signing_key_id": self.signing_key_id,
            "public_key_pem": self.public_key_pem,
        }


# ---------------------------------------------------------------------------
# EligibilityResult
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EligibilityResult:
    """Result of an eligibility check.

    Fields:
        eligible: True if all required competencies have passing assessments.
        missing_requirements: List of CompetencyRequirement that are not
            satisfied (empty if eligible).
        reason: Human-readable explanation of the result.
    """
    eligible: bool
    missing_requirements: list[CompetencyRequirement]
    reason: str


# ---------------------------------------------------------------------------
# VerificationResult
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VerificationResult:
    """Result of a credential verification.

    Fields:
        valid: True if the credential is structurally valid.
        credential_id: The verified credential's ID.
        tier_code: The certification tier.
        partner_name: Partner name from the credential.
        issued_at: ISO8601 UTC timestamp of issuance.
        expires_at: ISO8601 UTC timestamp of expiration.
        signature_valid: True if the Ed25519 signature is cryptographically valid.
        status: One of 'active', 'expired', 'revoked' (REQ-WQ-UNI-493-015).
    """
    valid: bool
    credential_id: str
    tier_code: str
    partner_name: str
    issued_at: str
    expires_at: str
    signature_valid: bool
    status: str
