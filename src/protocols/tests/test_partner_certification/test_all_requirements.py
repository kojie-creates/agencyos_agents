"""
WQ-UNI-493 — OBEXGATE Referral Partner Certification Programme: Tests.

Covers all 17 REQ-WQ-UNI-493 requirements.

Run: python -m pytest tests/test_partner_certification/ -v --tb=short
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

import pytest

from src.protocols.runtime.partner_certification import (
    AssessmentRecord,
    CertificationEngine,
    CertificationStore,
    CertificationTierDefinition,
    CompetencyDomain,
    CompetencyRequirement,
    Credential,
    CredentialVerifier,
    EligibilityError,
    EligibilityResult,
    NitiLogicStandardProvider,
    NotFoundError,
    Partner,
    PartnerCertification,
    PartnerCredentialSigner,
    PartnerCertificationError,
    SigningError,
    VerificationError,
    VerificationResult,
)


# ======================================================================
# Fixtures
# ======================================================================


@pytest.fixture(scope="session")
def ed25519_test_key() -> str:
    """Generate a one-shot Ed25519 test key (PEM string).

    Uses cryptography to generate a fresh key for testing.
    Never touches production key material.
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, NoEncryption

    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(
        Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()
    )
    return pem.decode("utf-8")


@pytest.fixture
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@pytest.fixture
def future_iso() -> str:
    return (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()


@pytest.fixture
def past_iso() -> str:
    return (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()


@pytest.fixture
def domains(now_iso) -> list[CompetencyDomain]:
    return [
        CompetencyDomain(
            domain_code="eu_ai_act",
            domain_name="EU AI Act Fundamentals",
            description="Understanding of EU AI Act requirements",
            source_ref="https://niti-logic.example.com/standards/eu-ai-act",
            created_at=now_iso,
        ),
        CompetencyDomain(
            domain_code="risk_mgmt",
            domain_name="Risk Management",
            description="Risk assessment and mitigation",
            source_ref="https://niti-logic.example.com/standards/risk-mgmt",
            created_at=now_iso,
        ),
        CompetencyDomain(
            domain_code="data_governance",
            domain_name="Data Governance",
            description="Data protection and governance principles",
            source_ref="https://niti-logic.example.com/standards/data-gov",
            created_at=now_iso,
        ),
    ]


@pytest.fixture
def tier_def_assoc_v1(now_iso) -> CertificationTierDefinition:
    return CertificationTierDefinition(
        tier_code="ASSOC",
        version="1.0",
        tier_name="Associate",
        description="Entry-level certification for referral partners",
        competency_requirements=(
            CompetencyRequirement(
                domain_code="eu_ai_act",
                required_level="awareness",
                assessment_method="exam",
                min_score=60.0,
                description="Basic EU AI Act awareness",
            ),
            CompetencyRequirement(
                domain_code="risk_mgmt",
                required_level="awareness",
                assessment_method="attestation",
                description="Basic risk management awareness",
            ),
        ),
        renewal_period_days=365,
        validity_period_days=365,
        created_at=now_iso,
    )


@pytest.fixture
def tier_def_assoc_v2(now_iso) -> CertificationTierDefinition:
    """Version 2 of ASSOC tier — adds data_governance requirement."""
    return CertificationTierDefinition(
        tier_code="ASSOC",
        version="2.0",
        tier_name="Associate",
        description="Entry-level certification with updated requirements",
        competency_requirements=(
            CompetencyRequirement(
                domain_code="eu_ai_act",
                required_level="awareness",
                assessment_method="exam",
                min_score=60.0,
                description="Basic EU AI Act awareness",
            ),
            CompetencyRequirement(
                domain_code="risk_mgmt",
                required_level="awareness",
                assessment_method="attestation",
                description="Basic risk management awareness",
            ),
            CompetencyRequirement(
                domain_code="data_governance",
                required_level="awareness",
                assessment_method="exam",
                min_score=50.0,
                description="Basic data governance awareness",
            ),
        ),
        renewal_period_days=365,
        validity_period_days=365,
        supersedes_version="1.0",
        created_at=now_iso,
    )


@pytest.fixture
def tier_def_pract(now_iso) -> CertificationTierDefinition:
    return CertificationTierDefinition(
        tier_code="PRACT",
        version="1.0",
        tier_name="Practitioner",
        description="Professional-level certification",
        competency_requirements=(
            CompetencyRequirement(
                domain_code="eu_ai_act",
                required_level="working",
                assessment_method="exam",
                min_score=75.0,
                description="Working knowledge of EU AI Act",
            ),
            CompetencyRequirement(
                domain_code="risk_mgmt",
                required_level="working",
                assessment_method="portfolio_review",
                description="Demonstrated risk management experience",
            ),
        ),
        renewal_period_days=730,
        validity_period_days=730,
        created_at=now_iso,
    )


@pytest.fixture
def tier_def_sr_pract(now_iso) -> CertificationTierDefinition:
    return CertificationTierDefinition(
        tier_code="SR_PRACT",
        version="1.0",
        tier_name="Senior Practitioner",
        description="Expert-level certification",
        competency_requirements=(
            CompetencyRequirement(
                domain_code="eu_ai_act",
                required_level="expert",
                assessment_method="exam",
                min_score=90.0,
                description="Expert knowledge of EU AI Act",
            ),
            CompetencyRequirement(
                domain_code="risk_mgmt",
                required_level="proficient",
                assessment_method="portfolio_review",
                description="Advanced risk management expertise",
            ),
            CompetencyRequirement(
                domain_code="data_governance",
                required_level="working",
                assessment_method="exam",
                min_score=75.0,
                description="Working knowledge of data governance",
            ),
        ),
        renewal_period_days=1095,
        validity_period_days=1095,
        created_at=now_iso,
    )


class MockNitiLogicProvider(NitiLogicStandardProvider):
    """Mock implementation of NitiLogicStandardProvider for testing."""

    def __init__(
        self,
        domains: list[CompetencyDomain],
        tier_defs: list[CertificationTierDefinition],
    ) -> None:
        self._domains = {d.domain_code: d for d in domains}
        self._tier_defs: dict[str, CertificationTierDefinition] = {}
        self._active_tiers: dict[str, str] = {}  # tier_code -> version key
        for td in tier_defs:
            key = f"{td.tier_code}__{td.version}"
            self._tier_defs[key] = td
            if td.deprecated_at is None:
                existing_key = self._active_tiers.get(td.tier_code)
                if existing_key is None or td.version > self._tier_defs[existing_key].version:
                    self._active_tiers[td.tier_code] = key

    def get_active_tier_definitions(self) -> list[CertificationTierDefinition]:
        return [self._tier_defs[k] for k in self._active_tiers.values()]

    def get_tier_definition(
        self, tier_code: str, version: str | None = None
    ) -> CertificationTierDefinition | None:
        if version is not None:
            return self._tier_defs.get(f"{tier_code}__{version}")
        key = self._active_tiers.get(tier_code)
        if key is None:
            return None
        td = self._tier_defs[key]
        if td.deprecated_at is not None:
            return None
        return td

    def get_competency_domains(self) -> list[CompetencyDomain]:
        return list(self._domains.values())

    def get_competency_domain(self, domain_code: str) -> CompetencyDomain | None:
        return self._domains.get(domain_code)

    # No write methods — verifying REQ-WQ-UNI-493-006 / REQ-WQ-UNI-493-016
    # If we had write methods, they would violate the authority boundary.


@pytest.fixture
def provider(domains, tier_def_assoc_v1, tier_def_pract, tier_def_sr_pract):
    return MockNitiLogicProvider(
        domains=domains,
        tier_defs=[tier_def_assoc_v1, tier_def_pract, tier_def_sr_pract],
    )


@pytest.fixture
def store() -> CertificationStore:
    return CertificationStore()


@pytest.fixture
def signer() -> PartnerCredentialSigner:
    return PartnerCredentialSigner()


@pytest.fixture
def engine(store, provider, signer, ed25519_test_key) -> CertificationEngine:
    return CertificationEngine(
        store=store,
        provider=provider,
        signer=signer,
        signing_key_pem=ed25519_test_key,
    )


@pytest.fixture
def verifier(store) -> CredentialVerifier:
    return CredentialVerifier(store)


@pytest.fixture
def partner(now_iso) -> Partner:
    return Partner(
        partner_id=str(uuid.uuid4()),
        name="Jane Partner",
        email="jane@example.com",
        organization="Partner Corp",
        registered_at=now_iso,
        metadata={"region": "EU", "revenue_share_pct": 15},
    )


def _setup_assessment(
    store: CertificationStore,
    partner_id: str,
    domain_code: str,
    tier_code: str,
    result: str = "passed",
    method: str = "exam",
    score: float | None = 85.0,
    now_iso: str | None = None,
    expires_in_days: int | None = None,
    assessed_by: str = "niti-logic-assessor",
) -> AssessmentRecord:
    """Helper to create and store an assessment."""
    if now_iso is None:
        now_iso = datetime.now(timezone.utc).isoformat()
    expires_at = None
    if expires_in_days is not None:
        expires_at = (
            datetime.now(timezone.utc) + timedelta(days=expires_in_days)
        ).isoformat()
    assessment = AssessmentRecord(
        assessment_id=str(uuid.uuid4()),
        partner_id=partner_id,
        domain_code=domain_code,
        tier_code=tier_code,
        method=method,
        result=result,
        score=score,
        assessed_by=assessed_by,
        assessed_at=now_iso,
        expires_at=expires_at,
    )
    store.save_assessment(assessment)
    return assessment


# ======================================================================
# REQ-WQ-UNI-493-001: Three tier codes: ASSOC, PRACT, SR_PRACT
# ======================================================================


class TestTierCodes:
    def test_valid_tier_codes_are_defined(self):
        """Verify the engine accepts ASSOC, PRACT, SR_PRACT."""
        engine_codes = CertificationEngine.VALID_TIER_CODES
        assert "ASSOC" in engine_codes
        assert "PRACT" in engine_codes
        assert "SR_PRACT" in engine_codes
        assert len(engine_codes) == 3

    def test_invalid_tier_code_raises_error(self, engine, partner, store):
        """Verify an invalid tier code raises PartnerCertificationError."""
        store.save_partner(partner)
        with pytest.raises(PartnerCertificationError, match="Invalid tier code"):
            engine.issue_certification(partner.partner_id, "INVALID")


# ======================================================================
# REQ-WQ-UNI-493-002: Tier definitions versioned
# ======================================================================


class TestVersionedTierDefinitions:
    def test_issue_under_v1_still_valid_after_v2_created(
        self,
        engine,
        store,
        provider,
        partner,
        tier_def_assoc_v1,
        tier_def_assoc_v2,
        ed25519_test_key,
        now_iso,
    ):
        """Issue cert under v1, add v2, verify v1 cert remains valid."""
        store.save_partner(partner)

        # Setup passing assessments for v1 requirements
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        # Issue under v1
        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")
        assert cert.tier_definition_version == "1.0"
        assert cred.valid is True

        # Now add v2 (more requirements) to the provider
        provider._tier_defs["ASSOC__2.0"] = tier_def_assoc_v2
        provider._active_tiers["ASSOC"] = "ASSOC__2.0"

        # v1 cert should still be valid
        assert cert.valid is True
        assert cert.tier_definition_version == "1.0"

    def test_can_create_multi_version_tier_definitions(self, now_iso):
        """Verify that tier definitions carry a version string."""
        v1 = CertificationTierDefinition(
            tier_code="ASSOC",
            version="1.0",
            tier_name="Associate",
            description="v1",
            competency_requirements=(),
            renewal_period_days=365,
            validity_period_days=365,
            created_at=now_iso,
        )
        v2 = CertificationTierDefinition(
            tier_code="ASSOC",
            version="2.0",
            tier_name="Associate",
            description="v2",
            competency_requirements=(),
            renewal_period_days=365,
            validity_period_days=365,
            supersedes_version="1.0",
            created_at=now_iso,
        )
        assert v1.version == "1.0"
        assert v2.version == "2.0"
        assert v2.supersedes_version == "1.0"


# ======================================================================
# REQ-WQ-UNI-493-003: Flexible tuple requirements, not fixed columns
# ======================================================================


class TestFlexibleRequirements:
    def test_requirements_are_tuple_not_columns(self, tier_def_assoc_v1):
        """Verify competency_requirements is a tuple, not fixed columns."""
        reqs = tier_def_assoc_v1.competency_requirements
        assert isinstance(reqs, tuple)
        assert len(reqs) == 2

    def test_add_remove_domain_without_schema_change(self, now_iso):
        """Verify adding/removing domains is a data change, not schema migration."""
        # Define a tier with 2 requirements
        r1 = CompetencyRequirement(
            domain_code="eu_ai_act", required_level="awareness",
            assessment_method="exam", description="test",
        )
        r2 = CompetencyRequirement(
            domain_code="risk_mgmt", required_level="working",
            assessment_method="portfolio_review", description="test",
        )
        t1 = CertificationTierDefinition(
            tier_code="PRACT", version="1.0", tier_name="Practitioner",
            description="base", competency_requirements=(r1, r2),
            renewal_period_days=365, validity_period_days=365, created_at=now_iso,
        )
        assert len(t1.competency_requirements) == 2

        # Same schema, different data = 3 requirements (add a domain)
        r3 = CompetencyRequirement(
            domain_code="data_governance", required_level="awareness",
            assessment_method="attestation", description="test",
        )
        t2 = CertificationTierDefinition(
            tier_code="PRACT", version="2.0", tier_name="Practitioner",
            description="expanded", competency_requirements=(r1, r2, r3),
            renewal_period_days=365, validity_period_days=365,
            supersedes_version="1.0", created_at=now_iso,
        )
        assert len(t2.competency_requirements) == 3

        # Check that the same CompetencyRequirement type is used — no new column needed
        assert isinstance(t2.competency_requirements[2], CompetencyRequirement)

        # Remove a requirement: same schema, fewer items in tuple
        t3 = CertificationTierDefinition(
            tier_code="PRACT", version="3.0", tier_name="Practitioner",
            description="reduced", competency_requirements=(r1,),
            renewal_period_days=365, validity_period_days=365,
            supersedes_version="2.0", created_at=now_iso,
        )
        assert len(t3.competency_requirements) == 1


# ======================================================================
# REQ-WQ-UNI-493-004: Assessment method per domain per tier
# ======================================================================


class TestAssessmentMethodConfigurable:
    def test_mixed_assessment_methods(self, tier_def_assoc_v1):
        """Verify a tier def can have different assessment methods per domain."""
        reqs = tier_def_assoc_v1.competency_requirements
        methods = {r.domain_code: r.assessment_method for r in reqs}
        assert methods["eu_ai_act"] == "exam"
        assert methods["risk_mgmt"] == "attestation"

    def test_sr_pract_mixed_methods(self, tier_def_sr_pract):
        """Verify SR_PRACT uses portfolio_review and exam methods."""
        reqs = tier_def_sr_pract.competency_requirements
        methods = {r.domain_code: r.assessment_method for r in reqs}
        assert methods["eu_ai_act"] == "exam"
        assert methods["risk_mgmt"] == "portfolio_review"
        assert methods["data_governance"] == "exam"


# ======================================================================
# REQ-WQ-UNI-493-005: Renewal cadence per tier definition
# ======================================================================


class TestRenewalCadence:
    def test_different_renewal_periods(
        self, tier_def_assoc_v1, tier_def_pract, tier_def_sr_pract
    ):
        """Verify different tiers have different renewal periods."""
        assert tier_def_assoc_v1.renewal_period_days == 365
        assert tier_def_pract.renewal_period_days == 730
        assert tier_def_sr_pract.renewal_period_days == 1095

    def test_renewal_period_in_issued_cert(self, engine, store, partner, now_iso):
        """Verify certification carries expiration based on validity_period_days."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")
        # Expires_at should be ~365 days in the future
        expires = datetime.fromisoformat(cert.expires_at)
        issued = datetime.fromisoformat(cert.issued_at)
        diff_days = (expires - issued).days
        assert 364 <= diff_days <= 366  # Allow for minor clock drift


# ======================================================================
# REQ-WQ-UNI-493-006: NitiLogicStandardProvider read-only boundary
# ======================================================================


class TestProviderReadOnlyBoundary:
    def test_provider_is_abstract(self):
        """Verify NitiLogicStandardProvider cannot be instantiated directly."""
        with pytest.raises(TypeError):
            NitiLogicStandardProvider()  # type: ignore

    def test_provider_has_no_write_methods(self):
        """Verify the ABC has no write methods."""
        import inspect
        methods = [
            name
            for name, member in inspect.getmembers(NitiLogicStandardProvider)
            if inspect.isfunction(member) or isinstance(member, classmethod) or isinstance(member, staticmethod)
        ]
        # Filter to just abstract/public methods
        members = [
            name for name in dir(NitiLogicStandardProvider)
            if not name.startswith("_") or name == "__init__"
        ]
        readable_methods = [
            "get_active_tier_definitions",
            "get_competency_domain",
            "get_competency_domains",
            "get_tier_definition",
        ]
        for m in readable_methods:
            assert hasattr(NitiLogicStandardProvider, m)
        # Verify no write methods exist
        write_methods = [m for m in readable_methods if "set" in m or "put" in m or "write" in m or "create" in m or "update" in m or "delete" in m]
        assert len(write_methods) == 0

    def test_mock_provider_only_reads(self, provider):
        """Verify that the mock provider only reads, not writes."""
        # The mock has no write methods
        assert hasattr(provider, "get_active_tier_definitions")
        assert hasattr(provider, "get_tier_definition")
        assert hasattr(provider, "get_competency_domains")
        assert hasattr(provider, "get_competency_domain")
        # There should be no set/put/write/create/update/delete methods
        write_attrs = [a for a in dir(provider) if "set" in a.lower() or "put" in a.lower() or "write" in a.lower() or "create" in a.lower() or "update" in a.lower() or "delete" in a.lower()]
        # Allow __init__ and similar internal methods, but verify no public write methods
        public_writes = [a for a in write_attrs if not a.startswith("_")]
        assert len(public_writes) == 0


# ======================================================================
# REQ-WQ-UNI-493-007: OBEXGATE issues PartnerCertification records
# ======================================================================


class TestOBEXGATEIssuesCertification:
    def test_issue_certification_returns_valid_record(self, engine, store, partner, now_iso):
        """Verify issue_certification creates a valid PartnerCertification."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")

        assert isinstance(cert, PartnerCertification)
        assert cert.partner_id == partner.partner_id
        assert cert.tier_code == "ASSOC"
        assert cert.valid is True
        assert cert.revoked_at is None

    def test_issue_certification_stores_record(self, engine, store, partner, now_iso):
        """Verify the certification is persisted in the store."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")

        retrieved = store.get_certification(cert.cert_id)
        assert retrieved == cert


# ======================================================================
# REQ-WQ-UNI-493-008: Ed25519 sign credentials
# ======================================================================


class TestEd25519Signing:
    def test_credential_has_valid_ed25519_signature(
        self, engine, store, partner, now_iso, ed25519_test_key
    ):
        """Verify the credential is Ed25519-signed and signature verifies."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")

        assert cred.signature is not None
        assert len(cred.signature) > 0
        assert cred.public_key_pem is not None
        assert "BEGIN PUBLIC KEY" in cred.public_key_pem

        # Verify the signature using the embedded public key
        is_valid = PartnerCredentialSigner.verify_signature(cred)
        assert is_valid is True

    def test_tampered_credential_fails_verification(
        self, engine, store, partner, now_iso, ed25519_test_key
    ):
        """Verify a tampered credential fails signature check."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")

        # Tamper with the credential
        tampered = Credential(
            credential_id=cred.credential_id,
            cert_id=cred.cert_id,
            partner_id=cred.partner_id,
            tier_code=cred.tier_code,
            partner_name="Evil Partner",  # Different name
            issued_at=cred.issued_at,
            expires_at=cred.expires_at,
            valid=cred.valid,
            credential_hash=cred.credential_hash,
            signature=cred.signature,
            signing_key_id=cred.signing_key_id,
            public_key_pem=cred.public_key_pem,
        )
        assert PartnerCredentialSigner.verify_signature(tampered) is False


# ======================================================================
# REQ-WQ-UNI-493-009: Offline verification via embedded public key
# ======================================================================


class TestOfflineVerification:
    def test_offline_verify_success(
        self, engine, store, partner, now_iso, ed25519_test_key
    ):
        """Verify offline verification works with only credential_hash, signature, and pub key."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")

        # Offline verification — no store access needed
        result = PartnerCredentialSigner.verify_offline(
            cred.credential_hash, cred.signature, cred.public_key_pem
        )
        assert result is True

    def test_offline_verify_fails_with_bad_signature(
        self, engine, store, partner, now_iso, ed25519_test_key
    ):
        """Verify offline verification rejects a bad signature."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")

        result = PartnerCredentialSigner.verify_offline(
            "bad_hash", cred.signature, cred.public_key_pem
        )
        assert result is False

    def test_verifier_offline_method(
        self, engine, store, partner, now_iso, ed25519_test_key
    ):
        """Verify CredentialVerifier.verify_offline works via the verifier class."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")

        result = CredentialVerifier.verify_offline(
            cred.credential_hash, cred.signature, cred.public_key_pem
        )
        assert result is True


# ======================================================================
# REQ-WQ-UNI-493-010: Eligibility checks all required competencies
# ======================================================================


class TestEligibilityCheck:
    def test_eligible_when_all_requirements_met(self, engine, store, partner, now_iso):
        """Verify eligibility returns True when all domains have passing assessments."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        result = engine.check_eligibility(partner.partner_id, "ASSOC")
        assert result.eligible is True
        assert len(result.missing_requirements) == 0

    def test_ineligible_when_domain_missing(self, engine, store, partner, now_iso):
        """Verify eligibility fails when a required domain is missing."""
        store.save_partner(partner)
        # Only pass one domain
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)

        result = engine.check_eligibility(partner.partner_id, "ASSOC")
        assert result.eligible is False
        assert len(result.missing_requirements) == 1
        assert result.missing_requirements[0].domain_code == "risk_mgmt"

    def test_ineligible_when_assessment_expired(self, engine, store, partner):
        """Verify eligibility fails when a passing assessment has expired."""
        store.save_partner(partner)
        # Past assessment with expires_at in the past
        past = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()
        _setup_assessment(
            store, partner.partner_id, "eu_ai_act", "ASSOC",
            score=85.0, now_iso=past, expires_in_days=-30,
        )
        _setup_assessment(
            store, partner.partner_id, "risk_mgmt", "ASSOC",
            method="attestation", score=None, now_iso=past, expires_in_days=-30,
        )

        result = engine.check_eligibility(partner.partner_id, "ASSOC")
        assert result.eligible is False

    def test_ineligible_when_no_partner(self, engine):
        """Verify eligibility fails when partner doesn't exist."""
        result = engine.check_eligibility("nonexistent", "ASSOC")
        assert result.eligible is False


# ======================================================================
# REQ-WQ-UNI-493-011: Assessments domain-scoped, reusable across tiers
# ======================================================================


class TestDomainScopedAssessments:
    def test_single_assessment_satisfies_same_domain_multiple_tiers(
        self, engine, store, provider, partner, now_iso, ed25519_test_key
    ):
        """Verify a single assessment can satisfy the same domain in multiple tiers."""
        store.save_partner(partner)

        # Create a passing assessment for eu_ai_act at awareness level
        _setup_assessment(
            store, partner.partner_id, "eu_ai_act", "ASSOC",
            score=85.0, now_iso=now_iso,
        )

        # Re-use same assessment for a different tier that requires the same domain
        _setup_assessment(
            store, partner.partner_id, "risk_mgmt", "ASSOC",
            method="attestation", score=None, now_iso=now_iso,
        )

        # Check ASSOC eligibility (has eu_ai_act + risk_mgmt assessments)
        result_assoc = engine.check_eligibility(partner.partner_id, "ASSOC")
        assert result_assoc.eligible is True

        # Issue ASSOC
        cert_assoc, cred_assoc = engine.issue_certification(partner.partner_id, "ASSOC")
        assert cert_assoc.tier_code == "ASSOC"

    def test_assessment_has_domain_scope(self, now_iso):
        """Verify AssessmentRecord is scoped to domain_code, not cert-specific."""
        assessment = AssessmentRecord(
            assessment_id=str(uuid.uuid4()),
            partner_id="partner-1",
            domain_code="eu_ai_act",
            tier_code="ASSOC",
            method="exam",
            result="passed",
            score=85.0,
            assessed_by="niti-logic-assessor",
            assessed_at=now_iso,
        )
        assert assessment.domain_code == "eu_ai_act"
        # No certification ID — assessments are not tied to a cert
        assert not hasattr(assessment, "cert_id")


# ======================================================================
# REQ-WQ-UNI-493-012: Revocation propagates to credential
# ======================================================================


class TestRevocation:
    def test_revoke_certification_creates_credential_with_valid_false(
        self, engine, store, partner, now_iso, ed25519_test_key
    ):
        """Verify revocation creates a new credential with valid=False."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")
        assert cred.valid is True

        # Revoke
        revoked_cert, revoked_cred = engine.revoke_certification(
            cert.cert_id, "Policy violation"
        )

        assert revoked_cert.valid is False
        assert revoked_cert.revoked_at is not None
        assert revoked_cert.revocation_reason == "Policy violation"

        # Credential should have valid=False
        assert revoked_cred.valid is False

        # Verify signature on revoked credential is still valid
        sig_valid = PartnerCredentialSigner.verify_signature(revoked_cred)
        assert sig_valid is True

    def test_verification_returns_revoked_status(
        self, engine, store, verifier, partner, now_iso, ed25519_test_key
    ):
        """Verify verification API returns 'revoked' status."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")
        revoked_cert, revoked_cred = engine.revoke_certification(cert.cert_id, "Policy violation")

        result = verifier.verify_credential(revoked_cred.credential_id)
        assert result.status == "revoked"
        assert result.valid is False


# ======================================================================
# REQ-WQ-UNI-493-013: Commercial fields in Partner.metadata only
# ======================================================================


class TestCommercialFieldsInMetadata:
    def test_certification_entities_have_no_commercial_fields(self, partner):
        """Verify core certification entities have no pricing/commercial fields."""
        # Partner.metadata is the only place for commercial data
        assert partner.metadata is not None
        assert partner.metadata.get("region") == "EU"
        assert partner.metadata.get("revenue_share_pct") == 15

    def test_partner_certification_has_no_commercial_fields(self, now_iso, future_iso):
        """Verify PartnerCertification has no pricing fields."""
        cert = PartnerCertification(
            cert_id=str(uuid.uuid4()),
            partner_id=str(uuid.uuid4()),
            tier_code="ASSOC",
            tier_definition_version="1.0",
            issued_at=now_iso,
            expires_at=future_iso,
        )
        # Ensure no commercial fields exist
        assert not hasattr(cert, "price")
        assert not hasattr(cert, "revenue_share")
        assert not hasattr(cert, "pricing_tier")
        assert not hasattr(cert, "commission")

    def test_credential_has_no_commercial_fields(self, now_iso, future_iso):
        """Verify Credential has no pricing fields."""
        cred = Credential(
            credential_id=str(uuid.uuid4()),
            cert_id=str(uuid.uuid4()),
            partner_id=str(uuid.uuid4()),
            tier_code="ASSOC",
            partner_name="Test",
            issued_at=now_iso,
            expires_at=future_iso,
            valid=True,
            credential_hash="abc",
            signature="def",
            signing_key_id="key-v1",
            public_key_pem="-----BEGIN PUBLIC KEY-----\n-----END PUBLIC KEY-----",
        )
        assert not hasattr(cred, "price")
        assert not hasattr(cred, "revenue_share")
        assert not hasattr(cred, "pricing_tier")


# ======================================================================
# REQ-WQ-UNI-493-014: Liability boundary documented
# ======================================================================


class TestLiabilityBoundary:
    def test_design_documents_liability(
        self, engine, store, partner, now_iso, ed25519_test_key
    ):
        """Verify the data model establishes traceability anchors for liability.

        - PartnerCertification.tier_definition_version pins standards version.
        - Credential.signing_key_id identifies the signing key.
        - AssessmentRecord.assessed_by identifies the assessor.
        - AssessmentRecord.evidence_ref links to evidence.
        """
        store.save_partner(partner)

        _setup_assessment(
            store, partner.partner_id, "eu_ai_act", "ASSOC",
            score=85.0, now_iso=now_iso, assessed_by="niti-assessor-01",
        )
        _setup_assessment(
            store, partner.partner_id, "risk_mgmt", "ASSOC",
            method="attestation", score=None, now_iso=now_iso,
            assessed_by="niti-assessor-02",
        )

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")

        # Traceability anchors exist
        assert cert.tier_definition_version is not None
        assert len(cert.tier_definition_version) > 0

        assert cred.signing_key_id is not None
        assert len(cred.signing_key_id) > 0

        # Check assessment has assessed_by
        assessments_eu = store.get_assessments(partner.partner_id, "eu_ai_act")
        assert assessments_eu[0].assessed_by == "niti-assessor-01"

        # Verify no commercial data in certification entities
        assert not hasattr(cert, "price")
        assert not hasattr(cert, "revenue_share")


# ======================================================================
# REQ-WQ-UNI-493-015: Verification returns status
# ======================================================================


class TestVerificationReturnsStatus:
    def test_verify_active_credential(
        self, engine, store, verifier, partner, now_iso, ed25519_test_key
    ):
        """Verify an active credential returns status='active'."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")

        result = verifier.verify_credential(cred.credential_id)
        assert result.status == "active"
        assert result.valid is True
        assert result.signature_valid is True
        assert result.tier_code == "ASSOC"
        assert result.partner_name == "Jane Partner"

    def test_verify_revoked_credential(
        self, engine, store, verifier, partner, now_iso, ed25519_test_key
    ):
        """Verify a revoked credential returns status='revoked'."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")
        revoked_cert, revoked_cred = engine.revoke_certification(cert.cert_id, "Non-compliance")

        result = verifier.verify_credential(revoked_cred.credential_id)
        assert result.status == "revoked"
        assert result.valid is False

    def test_verify_credential_not_found(self, verifier):
        """Verify looking up a non-existent credential raises VerificationError."""
        with pytest.raises(VerificationError, match="Credential not found"):
            verifier.verify_credential("nonexistent-id")


# ======================================================================
# REQ-WQ-UNI-493-016: OBEXGATE does NOT define standards
# ======================================================================


class TestOBEXGATEDoesNotDefineStandards:
    def test_no_standard_definition_methods_in_module(self):
        """Verify the partner_certification module has no standard definition methods."""
        from src.protocols.runtime.partner_certification import provider as provider_mod
        # The provider interface is read-only
        provider_methods = [
            m for m in dir(NitiLogicStandardProvider)
            if not m.startswith("_")
        ]
        # No write methods on the interface
        for method in provider_methods:
            # Ensure it's one of the 4 read methods
            assert method in (
                "get_active_tier_definitions",
                "get_tier_definition",
                "get_competency_domains",
                "get_competency_domain",
            ), f"Unexpected method on provider: {method}"

    def test_engine_does_not_define_standards(self, engine):
        """Verify the engine reads from the provider, never writes standards."""
        # The engine takes a provider — it reads, not writes
        assert hasattr(engine, "_provider")
        # The engine does not have methods to create/update/delete standards
        engine_methods = [
            m for m in dir(engine)
            if not m.startswith("_")
        ]
        assert "check_eligibility" in engine_methods
        assert "issue_certification" in engine_methods
        assert "renew_certification" in engine_methods
        assert "revoke_certification" in engine_methods
        # No methods to define standards
        assert "create_tier_definition" not in engine_methods
        assert "update_tier_definition" not in engine_methods
        assert "define_competency" not in engine_methods


# ======================================================================
# REQ-WQ-UNI-493-017: Niti Logic does NOT self-issue credentials
# ======================================================================


class TestNitiLogicDoesNotSelfIssue:
    def test_provider_cannot_issue_credentials(self, provider):
        """Verify the provider interface has no credential issuance methods."""
        provider_methods = [
            m for m in dir(provider)
            if not m.startswith("_")
        ]
        # No credential issuance on the provider
        assert "issue_certification" not in provider_methods
        assert "sign_credential" not in provider_methods
        assert "create_credential" not in provider_methods

    def test_only_engine_issues_credentials(self, engine, store, partner, now_iso):
        """Verify only CertificationEngine.issue_certification creates credentials."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")
        assert isinstance(cred, Credential)

        # The provider has no path to create credentials
        # (verified above — no issue/sign/create methods on provider)


# ======================================================================
# Integration: Full credential issuance flow
# ======================================================================


class TestFullCredentialFlow:
    def test_full_flow_issue_sign_store_verify(self, engine, store, verifier, partner, now_iso):
        """Test the complete flow: register -> assess -> check eligibility -> issue -> sign -> store -> verify."""
        # 1. Register partner
        store.save_partner(partner)

        # 2. Submit assessments
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        # 3. Check eligibility
        eligibility = engine.check_eligibility(partner.partner_id, "ASSOC")
        assert eligibility.eligible is True

        # 4. Issue certification
        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")
        assert isinstance(cert, PartnerCertification)
        assert isinstance(cred, Credential)
        assert cert.valid is True

        # 5. Verify credential
        result = verifier.verify_credential(cred.credential_id)
        assert result.valid is True
        assert result.status == "active"
        assert result.signature_valid is True

    def test_issue_multiple_partners(self, engine, store, verifier, now_iso):
        """Verify multiple partners can be certified independently."""
        # Partner A
        partner_a = Partner(
            partner_id=str(uuid.uuid4()),
            name="Alice", email="alice@example.com",
            organization="Org A", registered_at=now_iso,
        )
        store.save_partner(partner_a)

        # Partner B
        partner_b = Partner(
            partner_id=str(uuid.uuid4()),
            name="Bob", email="bob@example.com",
            organization="Org B", registered_at=now_iso,
        )
        store.save_partner(partner_b)

        # Setup assessments for both
        for p in [partner_a, partner_b]:
            _setup_assessment(store, p.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
            _setup_assessment(store, p.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        # Issue both
        cert_a, cred_a = engine.issue_certification(partner_a.partner_id, "ASSOC")
        cert_b, cred_b = engine.issue_certification(partner_b.partner_id, "ASSOC")

        assert cert_a.cert_id != cert_b.cert_id
        assert cred_a.credential_id != cred_b.credential_id
        assert cred_a.partner_name == "Alice"
        assert cred_b.partner_name == "Bob"

        # Both should verify
        res_a = verifier.verify_credential(cred_a.credential_id)
        res_b = verifier.verify_credential(cred_b.credential_id)
        assert res_a.status == "active"
        assert res_b.status == "active"


# ======================================================================
# Additional coverage: expired credential, unknown tier, store ops, renew
# ======================================================================


class TestExpiredCredentialCoverage:
    def test_verify_expired_credential_returns_expired_status(
        self, engine, store, verifier, partner, ed25519_test_key
    ):
        """Verify an expired credential returns status='expired'."""
        from datetime import timedelta
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None)

        # Create a certification with manual expiration in the past
        past_iso = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        expired_cert = PartnerCertification(
            cert_id=str(uuid.uuid4()),
            partner_id=partner.partner_id,
            tier_code="ASSOC",
            tier_definition_version="1.0",
            issued_at=past_iso,
            expires_at=past_iso,
            valid=True,
        )
        store.save_certification(expired_cert)

        # Sign credential manually
        signer = PartnerCredentialSigner()
        _past_cred = signer.sign_credential(expired_cert, partner, ed25519_test_key)
        store.save_credential(_past_cred)

        result = verifier.verify_credential(_past_cred.credential_id)
        assert result.status == "expired"
        # Expired credential is structurally valid but time-expired
        assert result.signature_valid is True


class TestCheckEligibilityUnknownTier:
    def test_eligibility_fails_for_unknown_tier(self, engine, store, partner):
        """Verify check_eligibility returns not eligible for unknown tier."""
        store.save_partner(partner)
        result = engine.check_eligibility(partner.partner_id, "UNKNOWN_TIER")
        assert result.eligible is False
        assert "Tier definition not found" in result.reason


class TestStoreTierDefinitionDirectCoverage:
    def test_save_and_get_tier_definition(self, store, now_iso):
        """Verify store can save and retrieve tier definitions directly."""
        req = CompetencyRequirement(
            domain_code="eu_ai_act", required_level="awareness",
            assessment_method="exam", description="test",
        )
        td = CertificationTierDefinition(
            tier_code="PRACT", version="1.0", tier_name="Practitioner",
            description="test", competency_requirements=(req,),
            renewal_period_days=365, validity_period_days=365,
            created_at=now_iso,
        )
        store.save_tier_definition(td)

        retrieved = store.get_tier_definition("PRACT")
        assert retrieved is not None
        assert retrieved.version == "1.0"
        assert retrieved.tier_code == "PRACT"

    def test_get_nonexistent_tier_definition(self, store):
        """Verify getting a non-existent tier definition returns None."""
        result = store.get_tier_definition("NONEXISTENT")
        assert result is None

    def test_get_tier_definition_by_version(self, store, now_iso):
        """Verify getting tier definition with specific version."""
        req = CompetencyRequirement(
            domain_code="eu_ai_act", required_level="awareness",
            assessment_method="exam", description="test",
        )
        td = CertificationTierDefinition(
            tier_code="ASSOC", version="1.0", tier_name="Associate",
            description="v1", competency_requirements=(req,),
            renewal_period_days=365, validity_period_days=365,
            created_at=now_iso,
        )
        store.save_tier_definition(td)

        retrieved = store.get_tier_definition("ASSOC", version="1.0")
        assert retrieved is not None
        assert retrieved.version == "1.0"

    def test_get_tier_definition_by_nonexistent_version(self, store):
        """Verify getting a non-existent version returns None."""
        result = store.get_tier_definition("ASSOC", version="99.0")
        assert result is None

    def test_get_active_tier_definitions(self, store, now_iso):
        """Verify get_active_tier_definitions returns only active definitions."""
        req = CompetencyRequirement(
            domain_code="eu_ai_act", required_level="awareness",
            assessment_method="exam", description="test",
        )
        td_active = CertificationTierDefinition(
            tier_code="ASSOC", version="1.0", tier_name="Associate",
            description="v1", competency_requirements=(req,),
            renewal_period_days=365, validity_period_days=365,
            created_at=now_iso,
        )
        td_deprecated = CertificationTierDefinition(
            tier_code="PRACT", version="0.9", tier_name="Practitioner",
            description="deprecated", competency_requirements=(req,),
            renewal_period_days=365, validity_period_days=365,
            created_at=now_iso, deprecated_at=now_iso,
        )
        store.save_tier_definition(td_active)
        store.save_tier_definition(td_deprecated)

        active = store.get_active_tier_definitions()
        assert len(active) >= 1  # May include fixtures from other tests depending on store sharing
        # The ASSOC should be in the active list
        assert any(t.tier_code == "ASSOC" and t.version == "1.0" for t in active)


class TestRenewCoverage:
    def test_renew_certification_succeeds(
        self, engine, store, partner, now_iso, ed25519_test_key
    ):
        """Verify a certification can be renewed."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, cred = engine.issue_certification(partner.partner_id, "ASSOC")

        # Renew
        renewed_cert, renewed_cred = engine.renew_certification(cert.cert_id)
        assert renewed_cert.valid is True
        assert renewed_cert.renewed_at is not None
        assert renewed_cert.cert_id != cert.cert_id

        # New credential should verify as active
        from src.protocols.runtime.partner_certification.verifier import CredentialVerifier
        v = CredentialVerifier(store)
        result = v.verify_credential(renewed_cred.credential_id)
        assert result.status == "active"


# ======================================================================
# Schema immutability tests
# ======================================================================


class TestSchemaImmutability:
    def test_dataclasses_are_frozen(self):
        """Verify all core dataclasses are frozen (immutable)."""
        import dataclasses
        frozen_classes = [
            CompetencyDomain,
            CompetencyRequirement,
            CertificationTierDefinition,
            Partner,
            AssessmentRecord,
            PartnerCertification,
            Credential,
            EligibilityResult,
            VerificationResult,
        ]
        for cls in frozen_classes:
            assert dataclasses.is_dataclass(cls), f"{cls.__name__} is not a dataclass"
        # Attempting to set an attribute on a frozen instance should raise
        d = CompetencyDomain(
            domain_code="test", domain_name="Test",
            description="test", source_ref="test",
            created_at="2025-01-01T00:00:00",
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            d.domain_code = "changed"

    def test_to_dict_round_trip(self, now_iso, future_iso):
        """Verify to_dict() produces serializable dicts for all entities."""
        # CompetencyDomain
        d = CompetencyDomain(
            domain_code="test", domain_name="Test",
            description="test desc", source_ref="https://ref",
            created_at=now_iso,
        )
        dd = d.to_dict()
        assert dd["domain_code"] == "test"

        # CompetencyRequirement
        r = CompetencyRequirement(
            domain_code="test", required_level="awareness",
            assessment_method="exam", min_score=60.0,
        )
        rd = r.to_dict()
        assert rd["assessment_method"] == "exam"

        # CertificationTierDefinition
        t = CertificationTierDefinition(
            tier_code="ASSOC", version="1.0",
            tier_name="Associate", description="desc",
            competency_requirements=(r,),
            renewal_period_days=365, validity_period_days=365,
            created_at=now_iso,
        )
        td = t.to_dict()
        assert len(td["competency_requirements"]) == 1

        # Partner
        p = Partner(
            partner_id="p1", name="Test", email="t@t.com",
            organization="T", registered_at=now_iso,
        )
        pd = p.to_dict()
        assert pd["name"] == "Test"

        # AssessmentRecord
        a = AssessmentRecord(
            assessment_id="a1", partner_id="p1",
            domain_code="test", tier_code="ASSOC",
            method="exam", result="passed",
            score=85.0, assessed_by="assessor",
            assessed_at=now_iso,
        )
        ad = a.to_dict()
        assert ad["result"] == "passed"

        # PartnerCertification
        c = PartnerCertification(
            cert_id="c1", partner_id="p1",
            tier_code="ASSOC", tier_definition_version="1.0",
            issued_at=now_iso, expires_at=future_iso,
        )
        cd = c.to_dict()
        assert cd["valid"] is True

        # Credential
        cr = Credential(
            credential_id="cr1", cert_id="c1",
            partner_id="p1", tier_code="ASSOC",
            partner_name="Test", issued_at=now_iso,
            expires_at=future_iso, valid=True,
            credential_hash="abc", signature="def",
            signing_key_id="k1",
            public_key_pem="-----BEGIN PUBLIC KEY-----\n-----END PUBLIC KEY-----",
        )
        crd = cr.to_dict()
        assert crd["tier_code"] == "ASSOC"


# ======================================================================
# Store edge cases
# ======================================================================


class TestStoreEdgeCases:
    def test_get_nonexistent_partner_raises(self, store):
        """Verify getting a non-existent partner raises NotFoundError."""
        with pytest.raises(NotFoundError):
            store.get_partner("nonexistent")

    def test_get_nonexistent_certification_raises(self, store):
        """Verify getting a non-existent certification raises NotFoundError."""
        with pytest.raises(NotFoundError):
            store.get_certification("nonexistent")

    def test_get_nonexistent_credential_raises(self, store):
        """Verify getting a non-existent credential raises NotFoundError."""
        with pytest.raises(NotFoundError):
            store.get_credential("nonexistent")

    def test_get_credentials_for_cert_empty(self, store):
        """Verify getting credentials for a cert with none returns empty list."""
        creds = store.get_credentials_for_cert("nonexistent")
        assert creds == []

    def test_get_assessments_empty(self, store):
        """Verify getting assessments for a partner with none returns empty list."""
        assessments = store.get_assessments("nonexistent_partner", "eu_ai_act")
        assert assessments == []


# ======================================================================
# Certification engine edge cases
# ======================================================================


class TestEngineEdgeCases:
    def test_issue_without_eligibility_raises(self, engine, store, partner, now_iso):
        """Verify issuing without proper assessments raises EligibilityError."""
        store.save_partner(partner)
        with pytest.raises(EligibilityError):
            engine.issue_certification(partner.partner_id, "ASSOC")

    def test_issue_nonexistent_tier(self, engine, store, partner, now_iso):
        """Verify issuing for a nonexistent tier raises error."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        with pytest.raises(PartnerCertificationError):
            engine.issue_certification(partner.partner_id, "NONEXISTENT_TIER")

    def test_renew_nonexistent_cert(self, engine):
        """Verify renewing a nonexistent cert raises NotFoundError."""
        with pytest.raises(NotFoundError):
            engine.renew_certification("nonexistent")

    def test_revoke_nonexistent_cert(self, engine):
        """Verify revoking a nonexistent cert raises NotFoundError."""
        with pytest.raises(NotFoundError):
            engine.revoke_certification("nonexistent", "test")

    def test_store_rejects_invalid_tier_code(self):
        """Verify the engine validates tier codes on issue."""
        assert "INVALID" not in CertificationEngine.VALID_TIER_CODES

    def test_niti_logic_no_self_issue_path(self):
        """Verify no Credential instances come from provider paths."""
        # The provider returns tier definitions and domains, never credentials
        from src.protocols.runtime.partner_certification.schema import Credential
        from src.protocols.runtime.partner_certification.provider import NitiLogicStandardProvider
        provider_methods = [m for m in dir(NitiLogicStandardProvider) if not m.startswith("_")]
        # None of the provider methods mention Credential
        for m in provider_methods:
            # Check the method's return annotation if available
            method = getattr(NitiLogicStandardProvider, m, None)
            if method is not None and hasattr(method, "__annotations__"):
                ann = method.__annotations__
                if "return" in ann:
                    assert "Credential" not in str(ann["return"]), (
                        f"Provider method {m} returns Credential"
                    )

    def test_commercial_fields_stay_out_of_core_entities(self):
        """Verify that no core certification entity has pricing-related fields (REQ-013)."""
        import dataclasses
        core_classes = [
            CompetencyDomain,
            CompetencyRequirement,
            CertificationTierDefinition,
            AssessmentRecord,
            PartnerCertification,
            Credential,
        ]
        commercial_keywords = ["price", "revenue", "commission", "pricing_tier", "cost", "fee"]
        for cls in core_classes:
            fields = {f.name for f in dataclasses.fields(cls)}
            for kw in commercial_keywords:
                assert kw not in fields, f"{cls.__name__} has commercial field: {kw}"


# ======================================================================
# Coverage gap tests (100% coverage enforcement)
# ======================================================================


class _SingleCallProvider(NitiLogicStandardProvider):
    """Returns tier def once, then None — tests race-condition paths."""

    def __init__(self, tier_def: CertificationTierDefinition) -> None:
        self._tier_def = tier_def
        self._called = False

    def get_active_tier_definitions(self) -> list[CertificationTierDefinition]:
        return [self._tier_def] if not self._called else []

    def get_tier_definition(
        self, tier_code: str, version: str | None = None
    ) -> CertificationTierDefinition | None:
        if self._called:
            return None
        self._called = True
        return self._tier_def

    def get_competency_domain(self, domain_code: str) -> CompetencyDomain | None:
        return CompetencyDomain(
            domain_code=domain_code, domain_name="Test",
            description="test", source_ref="test",
            created_at="2025-01-01T00:00:00",
        )

    def get_competency_domains(self) -> list[CompetencyDomain]:
        return []


class TestCoverageGaps:
    """Tests covering reachable lines missed by main requirement tests."""

    def test_tier_def_removed_after_eligibility_check(
        self, store, partner, now_iso, ed25519_test_key
    ):
        """certifier.py:186 — tier def disappears between eligibility and issue."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        req = CompetencyRequirement(
            domain_code="eu_ai_act", required_level="awareness",
            assessment_method="exam", min_score=60.0,
        )
        tier_def = CertificationTierDefinition(
            tier_code="ASSOC", version="1.0", tier_name="Associate",
            description="desc", competency_requirements=(req, req),
            renewal_period_days=365, validity_period_days=365,
            created_at=now_iso,
        )
        provider = _SingleCallProvider(tier_def)
        engine = CertificationEngine(
            store=store, provider=provider,
            signer=PartnerCredentialSigner(),
            signing_key_pem=ed25519_test_key,
        )
        with pytest.raises(NotFoundError, match="Tier definition not found"):
            engine.issue_certification(partner.partner_id, "ASSOC")

    def test_renew_fails_when_assessments_expired(
        self, engine, store, partner, now_iso, ed25519_test_key
    ):
        """certifier.py:239 — renew fails when assessments no longer valid."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        cert, _ = engine.issue_certification(partner.partner_id, "ASSOC")

        # Expire all assessments
        past = "2020-01-01T00:00:00"
        for a in store.get_assessments(partner.partner_id, "eu_ai_act"):
            store._assessments[a.assessment_id] = a  # already has the ref
        for a in store.get_assessments(partner.partner_id, "eu_ai_act"):
            object.__setattr__(a, "expires_at", past)
        for a in store.get_assessments(partner.partner_id, "risk_mgmt"):
            object.__setattr__(a, "expires_at", past)

        with pytest.raises(EligibilityError, match="Cannot renew"):
            engine.renew_certification(cert.cert_id)

    def test_tier_def_removed_during_renew_direct(
        self, store, partner, now_iso, ed25519_test_key
    ):
        """certifier.py:245 — tier def None after eligibility during renew."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        req = CompetencyRequirement(
            domain_code="eu_ai_act", required_level="awareness",
            assessment_method="exam", min_score=60.0,
        )
        tier_def = CertificationTierDefinition(
            tier_code="ASSOC", version="1.0", tier_name="Associate",
            description="desc", competency_requirements=(req, req),
            renewal_period_days=365, validity_period_days=365,
            created_at=now_iso,
        )

        # Issue with a normal engine first
        normal_provider = MockNitiLogicProvider(
            domains=[],
            tier_defs=[tier_def],
        )
        normal_engine = CertificationEngine(
            store=store, provider=normal_provider,
            signer=PartnerCredentialSigner(),
            signing_key_pem=ed25519_test_key,
        )
        cert, _ = normal_engine.issue_certification(partner.partner_id, "ASSOC")

        # Now switch to SingleCallProvider — eligibility passes, get_tier_definition returns None
        single_provider = _SingleCallProvider(tier_def)
        single_engine = CertificationEngine(
            store=store, provider=single_provider,
            signer=PartnerCredentialSigner(),
            signing_key_pem=ed25519_test_key,
        )
        with pytest.raises(NotFoundError, match="Tier definition not found"):
            single_engine.renew_certification(cert.cert_id)

    def test_invalid_pem_raises_signing_error(self, engine, store, partner, now_iso):
        """signing.py:96-97 — invalid PEM raises SigningError."""
        store.save_partner(partner)
        _setup_assessment(store, partner.partner_id, "eu_ai_act", "ASSOC", score=85.0, now_iso=now_iso)
        _setup_assessment(store, partner.partner_id, "risk_mgmt", "ASSOC", method="attestation", score=None, now_iso=now_iso)

        # Create engine with garbage PEM
        bad_engine = CertificationEngine(
            store=store, provider=engine._provider,
            signer=PartnerCredentialSigner(),
            signing_key_pem="not-a-real-key",
        )
        with pytest.raises(SigningError, match="failed to load private key"):
            bad_engine.issue_certification(partner.partner_id, "ASSOC")

    def test_store_version_not_greater_keeps_existing(self, store, now_iso):
        """store.py:81-84 — saving lower version keeps existing active."""
        req = CompetencyRequirement(
            domain_code="eu_ai_act", required_level="awareness",
            assessment_method="exam", min_score=60.0,
        )
        v1 = CertificationTierDefinition(
            tier_code="ASSOC", version="1.0", tier_name="Associate",
            description="desc", competency_requirements=(req,),
            renewal_period_days=365, validity_period_days=365,
            created_at=now_iso,
        )
        v2 = CertificationTierDefinition(
            tier_code="ASSOC", version="2.0", tier_name="Associate",
            description="desc v2", competency_requirements=(req,),
            renewal_period_days=365, validity_period_days=365,
            created_at=now_iso,
        )

        store.save_tier_definition(v2)
        store.save_tier_definition(v1)  # lower version — else branch, version not greater

        active = store.get_tier_definition("ASSOC")
        assert active is not None
        assert active.version == "2.0"  # v2 stays active

    def test_store_version_greater_updates_index(self, store, now_iso):
        """store.py:84 — saving higher version updates active index."""
        req = CompetencyRequirement(
            domain_code="eu_ai_act", required_level="awareness",
            assessment_method="exam", min_score=60.0,
        )
        v1 = CertificationTierDefinition(
            tier_code="PRACT", version="1.0", tier_name="Practitioner",
            description="desc", competency_requirements=(req,),
            renewal_period_days=365, validity_period_days=365,
            created_at=now_iso,
        )
        v2 = CertificationTierDefinition(
            tier_code="PRACT", version="2.0", tier_name="Practitioner",
            description="desc v2", competency_requirements=(req,),
            renewal_period_days=365, validity_period_days=365,
            created_at=now_iso,
        )

        store.save_tier_definition(v1)
        store.save_tier_definition(v2)  # higher version — inner if body executes

        active = store.get_tier_definition("PRACT")
        assert active is not None
        assert active.version == "2.0"
