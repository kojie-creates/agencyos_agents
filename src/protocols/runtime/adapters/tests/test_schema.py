"""Tests for adapter contract schema - WQ-UNI-3258."""

from dataclasses import FrozenInstanceError

import pytest

from src.protocols.runtime.adapters.schema import (
    AdapterContract,
    AdapterContractManifest,
    AdapterIndustry,
    AuthorityLevel,
    ConsentEvidenceRequirements,
    ConsentLevel,
    DataSovereigntyPosture,
    IdentityAuthorityRequirements,
    IdentityLevel,
    ResourcePressurePosture,
    RuntimeEnforcementMode,
    SourceSystemType,
)


class TestEnumsHaveUnsupportedSentinel:
    """Every enum should have an UNKNOWN member for unsupported values."""

    def test_adapter_industry_has_unknown(self):
        assert AdapterIndustry.UNKNOWN == "unknown"

    def test_source_system_type_has_unknown(self):
        assert SourceSystemType.UNKNOWN == "unknown"

    def test_runtime_enforcement_mode_has_unknown(self):
        assert RuntimeEnforcementMode.UNKNOWN == "unknown"

    def test_data_sovereignty_posture_has_unknown(self):
        assert DataSovereigntyPosture.UNKNOWN == "unknown"

    def test_resource_pressure_posture_has_unknown(self):
        assert ResourcePressurePosture.UNKNOWN == "unknown"

    def test_identity_level_has_unknown(self):
        assert IdentityLevel.UNKNOWN == "unknown"

    def test_authority_level_has_unknown(self):
        assert AuthorityLevel.UNKNOWN == "unknown"

    def test_consent_level_has_unknown(self):
        assert ConsentLevel.UNKNOWN == "unknown"


class TestIdentityAuthorityRequirements:
    """IdentityAuthorityRequirements construction and serialization."""

    def test_default_construction(self):
        req = IdentityAuthorityRequirements()
        assert req.identity_level == IdentityLevel.UNKNOWN
        assert req.authority_level == AuthorityLevel.UNKNOWN
        assert req.requires_authentication is True
        assert req.requires_authorization is True

    def test_custom_construction(self):
        req = IdentityAuthorityRequirements(
            identity_level=IdentityLevel.CRYPTOGRAPHIC,
            authority_level=AuthorityLevel.REGULATORY_VERIFIED,
            requires_authentication=True,
            requires_authorization=True,
        )
        assert req.identity_level == IdentityLevel.CRYPTOGRAPHIC
        assert req.authority_level == AuthorityLevel.REGULATORY_VERIFIED

    def test_is_frozen(self):
        req = IdentityAuthorityRequirements()
        with pytest.raises(FrozenInstanceError):
            req.identity_level = IdentityLevel.VERIFIED  # type: ignore[misc]

    def test_to_dict(self):
        req = IdentityAuthorityRequirements(
            identity_level=IdentityLevel.ATTESTED,
            authority_level=AuthorityLevel.THIRD_PARTY_ATTESTED,
        )
        d = req.to_dict()
        assert d["identity_level"] == "attested"
        assert d["authority_level"] == "third_party_attested"
        assert d["requires_authentication"] is True
        assert d["requires_authorization"] is True


class TestConsentEvidenceRequirements:
    """ConsentEvidenceRequirements construction and serialization."""

    def test_default_construction(self):
        req = ConsentEvidenceRequirements()
        assert req.consent_level == ConsentLevel.UNKNOWN
        assert req.evidence_required is True
        assert req.evidence_retention_days is None

    def test_with_retention(self):
        req = ConsentEvidenceRequirements(
            consent_level=ConsentLevel.EXPLICIT_CONSENT,
            evidence_required=True,
            evidence_retention_days=730,
        )
        assert req.consent_level == ConsentLevel.EXPLICIT_CONSENT
        assert req.evidence_retention_days == 730

    def test_is_frozen(self):
        req = ConsentEvidenceRequirements()
        with pytest.raises(FrozenInstanceError):
            req.consent_level = ConsentLevel.OPT_IN  # type: ignore[misc]

    def test_to_dict(self):
        req = ConsentEvidenceRequirements(
            consent_level=ConsentLevel.OPT_IN,
            evidence_required=False,
            evidence_retention_days=365,
        )
        d = req.to_dict()
        assert d["consent_level"] == "opt_in"
        assert d["evidence_required"] is False
        assert d["evidence_retention_days"] == 365


class TestAdapterContract:
    """AdapterContract construction, immutability, and serialization."""

    def make_sample_contract(self, **overrides) -> AdapterContract:
        kwargs = dict(
            adapter_id="test_healthcare_claims_v1",
            name="Healthcare Claims Adapter",
            version="1.0.0",
            industry=AdapterIndustry.HEALTHCARE,
            source_system_type=SourceSystemType.API,
            supported_action_types=("claim_adjudication", "prior_authorization"),
            input_event_schema={
                "claim_id": "string",
                "member_id": "string",
                "service_code": "string",
                "amount": "number",
            },
            identity_authority_requirements=IdentityAuthorityRequirements(
                identity_level=IdentityLevel.VERIFIED,
                authority_level=AuthorityLevel.THIRD_PARTY_ATTESTED,
            ),
            consent_evidence_requirements=ConsentEvidenceRequirements(
                consent_level=ConsentLevel.OPT_IN,
                evidence_required=True,
            ),
            runtime_enforcement_mode=RuntimeEnforcementMode.BLOCKING,
        )
        kwargs.update(overrides)
        return AdapterContract(**kwargs)

    def test_minimal_construction(self):
        contract = self.make_sample_contract()
        assert contract.adapter_id == "test_healthcare_claims_v1"
        assert contract.name == "Healthcare Claims Adapter"
        assert contract.version == "1.0.0"
        assert contract.industry == AdapterIndustry.HEALTHCARE
        assert contract.source_system_type == SourceSystemType.API
        assert contract.supported_action_types == (
            "claim_adjudication", "prior_authorization")
        assert contract.runtime_enforcement_mode == RuntimeEnforcementMode.BLOCKING
        # Default postures
        assert contract.data_sovereignty_posture == DataSovereigntyPosture.UNKNOWN
        assert contract.resource_pressure_posture == ResourcePressurePosture.UNKNOWN

    def test_explicit_postures(self):
        contract = self.make_sample_contract(
            data_sovereignty_posture=DataSovereigntyPosture.ISOLATED,
            resource_pressure_posture=ResourcePressurePosture.GUARANTEED,
        )
        assert contract.data_sovereignty_posture == DataSovereigntyPosture.ISOLATED
        assert contract.resource_pressure_posture == ResourcePressurePosture.GUARANTEED

    def test_is_frozen(self):
        contract = self.make_sample_contract()
        with pytest.raises(FrozenInstanceError):
            contract.name = "Mutated"  # type: ignore[misc]

    def test_to_dict(self):
        contract = self.make_sample_contract()
        d = contract.to_dict()
        assert d["adapter_id"] == "test_healthcare_claims_v1"
        assert d["industry"] == "healthcare"
        assert d["runtime_enforcement_mode"] == "blocking"
        assert d["supported_action_types"] == [
            "claim_adjudication", "prior_authorization"]
        assert isinstance(d["input_event_schema"], dict)
        assert d["input_event_schema"]["claim_id"] == "string"
        assert d["identity_authority_requirements"]["identity_level"] == "verified"
        assert d["consent_evidence_requirements"]["consent_level"] == "opt_in"
        assert d["data_sovereignty_posture"] == "unknown"
        assert d["resource_pressure_posture"] == "unknown"

    def test_unknown_industry(self):
        contract = self.make_sample_contract(
            adapter_id="test_unknown",
            industry=AdapterIndustry.UNKNOWN,
        )
        assert contract.industry == AdapterIndustry.UNKNOWN
        assert contract.to_dict()["industry"] == "unknown"

    def test_other_industry(self):
        contract = self.make_sample_contract(
            adapter_id="test_other",
            industry=AdapterIndustry.OTHER,
        )
        assert contract.industry == AdapterIndustry.OTHER


class TestAdapterContractManifest:
    """AdapterContractManifest construction and serialization."""

    def test_from_contract(self):
        contract = AdapterContract(
            adapter_id="test_finance_v1",
            name="Finance Adapter",
            version="2.1.0",
            industry=AdapterIndustry.FINANCE,
            source_system_type=SourceSystemType.EVENT_STREAM,
            supported_action_types=("trade_approval",),
            input_event_schema={"order_id": "string"},
            identity_authority_requirements=IdentityAuthorityRequirements(),
            consent_evidence_requirements=ConsentEvidenceRequirements(),
            runtime_enforcement_mode=RuntimeEnforcementMode.ADVISORY,
        )
        manifest = AdapterContractManifest(
            adapter_id=contract.adapter_id,
            name=contract.name,
            version=contract.version,
            industry=contract.industry,
            source_system_type=contract.source_system_type,
            runtime_enforcement_mode=contract.runtime_enforcement_mode,
        )
        assert manifest.adapter_id == "test_finance_v1"
        assert manifest.industry == AdapterIndustry.FINANCE
        assert manifest.runtime_enforcement_mode == RuntimeEnforcementMode.ADVISORY

    def test_to_dict(self):
        manifest = AdapterContractManifest(
            adapter_id="test_manifest",
            name="Manifest Test",
            version="0.1.0",
            industry=AdapterIndustry.CYBERSECURITY,
            source_system_type=SourceSystemType.WEBHOOK,
            runtime_enforcement_mode=RuntimeEnforcementMode.AUDIT_ONLY,
        )
        d = manifest.to_dict()
        assert d["adapter_id"] == "test_manifest"
        assert d["industry"] == "cybersecurity"
        assert d["runtime_enforcement_mode"] == "audit_only"
        assert "input_event_schema" not in d
        assert "supported_action_types" not in d

    def test_is_frozen(self):
        manifest = AdapterContractManifest(
            adapter_id="test",
            name="T",
            version="1.0.0",
            industry=AdapterIndustry.UNKNOWN,
            source_system_type=SourceSystemType.UNKNOWN,
            runtime_enforcement_mode=RuntimeEnforcementMode.UNKNOWN,
        )
        with pytest.raises(FrozenInstanceError):
            manifest.name = "Mutated"  # type: ignore[misc]
