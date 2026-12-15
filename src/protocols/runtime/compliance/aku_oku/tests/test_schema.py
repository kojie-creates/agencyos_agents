"""
Tests for Aku/Oku classification schema types — WQ-UNI-3087.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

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


# ---------------------------------------------------------------------------
# AkuOkuCategory
# ---------------------------------------------------------------------------

class TestAkuOkuCategory:
    def test_enum_values(self) -> None:
        """Category enum has three values with expected strings."""
        assert AkuOkuCategory.A.value == "a"
        assert AkuOkuCategory.O.value == "o"
        assert AkuOkuCategory.AMBIGUOUS.value == "ambiguous"

    def test_excluded_value(self) -> None:
        """EXCLUDED category has expected string value."""
        assert AkuOkuCategory.EXCLUDED.value == "excluded"

    def test_enum_unique(self) -> None:
        """All enum members are unique."""
        values = [c.value for c in AkuOkuCategory]
        assert len(values) == len(set(values))

    def test_enum_members_count(self) -> None:
        """Exactly four categories exist (A, O, AMBIGUOUS, EXCLUDED)."""
        assert len(AkuOkuCategory) == 4


# ---------------------------------------------------------------------------
# AkuOkuClassificationResult
# ---------------------------------------------------------------------------

class TestAkuOkuClassificationResult:
    @pytest.fixture
    def sample_result(self) -> AkuOkuClassificationResult:
        return AkuOkuClassificationResult(
            data_element_id="face_photo_abc123",
            primary_category=AkuOkuCategory.A,
            secondary_categories=(AkuOkuCategory.O,),
            confidence=0.92,
            classification_basis="Face photo with moko kauae detected",
            requires_split_handling=True,
            requires_collective_authority=True,
            classified_at=datetime.now(timezone.utc).isoformat(),
        )

    def test_is_frozen(self, sample_result: AkuOkuClassificationResult) -> None:
        """Classification result is immutable."""
        with pytest.raises(AttributeError):
            sample_result.primary_category = AkuOkuCategory.O  # type: ignore[misc]

    def test_fields_present(self, sample_result: AkuOkuClassificationResult) -> None:
        """All required fields are present and populated."""
        assert sample_result.data_element_id == "face_photo_abc123"
        assert sample_result.primary_category == AkuOkuCategory.A
        assert AkuOkuCategory.O in sample_result.secondary_categories
        assert sample_result.confidence == 0.92
        assert sample_result.requires_split_handling is True
        assert sample_result.requires_collective_authority is True

    def test_a_category_no_split(self) -> None:
        """A-category element without split handling."""
        result = AkuOkuClassificationResult(
            data_element_id="medication_001",
            primary_category=AkuOkuCategory.A,
            secondary_categories=(),
            confidence=0.95,
            classification_basis="Medication data",
            requires_split_handling=False,
            requires_collective_authority=False,
            classified_at=datetime.now(timezone.utc).isoformat(),
        )
        assert result.primary_category == AkuOkuCategory.A
        assert result.requires_split_handling is False
        assert result.requires_collective_authority is False

    def test_o_category(self) -> None:
        """O-category element."""
        result = AkuOkuClassificationResult(
            data_element_id="moko_kauae_001",
            primary_category=AkuOkuCategory.O,
            secondary_categories=(),
            confidence=0.98,
            classification_basis="Moko kauae image — taonga",
            requires_split_handling=False,
            requires_collective_authority=True,
            classified_at=datetime.now(timezone.utc).isoformat(),
        )
        assert result.primary_category == AkuOkuCategory.O
        assert result.requires_collective_authority is True

    def test_ambiguous_category(self) -> None:
        """AMBIGUOUS classification (stop-default)."""
        result = AkuOkuClassificationResult(
            data_element_id="unknown_001",
            primary_category=AkuOkuCategory.AMBIGUOUS,
            secondary_categories=(),
            confidence=0.0,
            classification_basis="Cannot classify from available metadata",
            requires_split_handling=False,
            requires_collective_authority=False,
            classified_at=datetime.now(timezone.utc).isoformat(),
        )
        assert result.primary_category == AkuOkuCategory.AMBIGUOUS
        assert result.confidence == 0.0

    def test_excluded_category(self) -> None:
        """EXCLUDED classification (hard-stop, no override)."""
        contract = FieldLevelContract(
            consent_basis=ConsentBasis.INDA,
            jurisdiction=Jurisdiction.NZ_RESIDENT_ONLY,
        )
        result = AkuOkuClassificationResult(
            data_element_id="excluded_001",
            primary_category=AkuOkuCategory.EXCLUDED,
            secondary_categories=(),
            confidence=1.0,
            classification_basis="Excluded from AI processing by InDA authority",
            requires_split_handling=False,
            requires_collective_authority=False,
            field_contract=contract,
            classified_at=datetime.now(timezone.utc).isoformat(),
        )
        assert result.primary_category == AkuOkuCategory.EXCLUDED
        assert result.confidence == 1.0
        assert result.field_contract is not None
        assert result.field_contract.consent_basis == ConsentBasis.INDA

    def test_field_contract_in_to_dict(self) -> None:
        """to_dict includes field_contract when present."""
        contract = FieldLevelContract(
            consent_basis=ConsentBasis.IWI,
            permitted_actions=(PermittedAction.SUMMARISE, PermittedAction.VIEW_RECORD),
            jurisdiction=Jurisdiction.NZ_SOVEREIGN_CLOUD,
            retention_rule="7 years",
            review_trigger="annually",
        )
        result = AkuOkuClassificationResult(
            data_element_id="test_001",
            primary_category=AkuOkuCategory.O,
            secondary_categories=(),
            confidence=0.95,
            classification_basis="O-category with contract",
            requires_split_handling=False,
            requires_collective_authority=True,
            field_contract=contract,
            classified_at=datetime.now(timezone.utc).isoformat(),
        )
        d = result.to_dict()
        assert "field_contract" in d
        assert d["field_contract"]["consent_basis"] == "iwi"
        assert d["field_contract"]["jurisdiction"] == "nz_sovereign_cloud"
        assert "summarise" in d["field_contract"]["permitted_actions"]

    def test_to_dict(self, sample_result: AkuOkuClassificationResult) -> None:
        """to_dict produces correct JSON-safe dict."""
        d = sample_result.to_dict()
        assert d["data_element_id"] == "face_photo_abc123"
        assert d["primary_category"] == "a"
        assert d["secondary_categories"] == ["o"]
        assert d["confidence"] == 0.92
        assert d["requires_split_handling"] is True
        assert d["requires_collective_authority"] is True


# ---------------------------------------------------------------------------
# SplitHandlingDirective
# ---------------------------------------------------------------------------

class TestSplitHandlingDirective:
    @pytest.fixture
    def sample_directive(self) -> SplitHandlingDirective:
        return SplitHandlingDirective(
            data_element_id="face_photo_abc123",
            a_content_description="Face photo — A-category under consent",
            o_content_description="Moko kauae present — O-category, taonga",
            o_restrictions=("not_indexed", "not_enrolled", "not_extracted_as_biometric"),
            directive_issued_at=datetime.now(timezone.utc).isoformat(),
        )

    def test_is_frozen(self, sample_directive: SplitHandlingDirective) -> None:
        """Split handling directive is immutable."""
        with pytest.raises(AttributeError):
            sample_directive.a_content_description = "changed"  # type: ignore[misc]

    def test_fields_present(self, sample_directive: SplitHandlingDirective) -> None:
        """All required fields are present."""
        assert sample_directive.data_element_id == "face_photo_abc123"
        assert "moko kauae" in sample_directive.o_content_description.lower()
        assert "not_indexed" in sample_directive.o_restrictions
        assert "not_enrolled" in sample_directive.o_restrictions
        assert "not_extracted_as_biometric" in sample_directive.o_restrictions

    def test_to_dict(self, sample_directive: SplitHandlingDirective) -> None:
        """to_dict produces correct JSON-safe dict."""
        d = sample_directive.to_dict()
        assert d["data_element_id"] == "face_photo_abc123"
        assert len(d["o_restrictions"]) == 3
        assert "not_indexed" in d["o_restrictions"]


# ---------------------------------------------------------------------------
# AuthorityValidationResult
# ---------------------------------------------------------------------------

class TestAuthorityValidationResult:
    @pytest.fixture
    def a_category_pass(self) -> AuthorityValidationResult:
        return AuthorityValidationResult(
            data_element_id="medication_001",
            category=AkuOkuCategory.A,
            individual_consent_granted=True,
            collective_authority_granted=None,
            collective_authority_body=None,
            authority_basis="Individual consent granted",
            validated_at=datetime.now(timezone.utc).isoformat(),
            passed=True,
        )

    @pytest.fixture
    def o_category_pass(self) -> AuthorityValidationResult:
        return AuthorityValidationResult(
            data_element_id="moko_kauae_001",
            category=AkuOkuCategory.O,
            individual_consent_granted=True,
            collective_authority_granted=True,
            collective_authority_body="InDA_certified_tikanga_authority",
            authority_basis="Dual-authority validated",
            validated_at=datetime.now(timezone.utc).isoformat(),
            passed=True,
        )

    @pytest.fixture
    def o_category_fail(self) -> AuthorityValidationResult:
        return AuthorityValidationResult(
            data_element_id="moko_kauae_001",
            category=AkuOkuCategory.O,
            individual_consent_granted=True,
            collective_authority_granted=False,
            collective_authority_body="InDA_certified_tikanga_authority",
            authority_basis="Collective authority not granted",
            validated_at=datetime.now(timezone.utc).isoformat(),
            passed=False,
        )

    def test_is_frozen(self, a_category_pass: AuthorityValidationResult) -> None:
        """Authority validation result is immutable."""
        with pytest.raises(AttributeError):
            a_category_pass.passed = False  # type: ignore[misc]

    def test_a_category_no_collective(self, a_category_pass: AuthorityValidationResult) -> None:
        """A-category has no collective authority fields."""
        assert a_category_pass.category == AkuOkuCategory.A
        assert a_category_pass.individual_consent_granted is True
        assert a_category_pass.collective_authority_granted is None
        assert a_category_pass.collective_authority_body is None
        assert a_category_pass.passed is True

    def test_o_category_pass(self, o_category_pass: AuthorityValidationResult) -> None:
        """O-category dual-authority pass."""
        assert o_category_pass.individual_consent_granted is True
        assert o_category_pass.collective_authority_granted is True
        assert o_category_pass.passed is True

    def test_o_category_fail(self, o_category_fail: AuthorityValidationResult) -> None:
        """O-category fail when collective authority not granted."""
        assert o_category_fail.individual_consent_granted is True
        assert o_category_fail.collective_authority_granted is False
        assert o_category_fail.passed is False

    def test_ambiguous_fail(self) -> None:
        """AMBIGUOUS always fails."""
        result = AuthorityValidationResult(
            data_element_id="unknown_001",
            category=AkuOkuCategory.AMBIGUOUS,
            individual_consent_granted=False,
            collective_authority_granted=None,
            collective_authority_body=None,
            authority_basis="Cannot classify",
            validated_at=datetime.now(timezone.utc).isoformat(),
            passed=False,
        )
        assert result.passed is False

    def test_to_dict(self, o_category_pass: AuthorityValidationResult) -> None:
        """to_dict produces correct JSON-safe dict."""
        d = o_category_pass.to_dict()
        assert d["data_element_id"] == "moko_kauae_001"
        assert d["category"] == "o"
        assert d["passed"] is True
        assert d["individual_consent_granted"] is True
        assert d["collective_authority_granted"] is True
        assert d["collective_authority_body"] == "InDA_certified_tikanga_authority"


# ---------------------------------------------------------------------------
# AkuOkuTraceRecord
# ---------------------------------------------------------------------------

class TestAkuOkuTraceRecord:
    @pytest.fixture
    def sample_trace(self) -> AkuOkuTraceRecord:
        return AkuOkuTraceRecord(
            trace_id="aku_oku:abc123def456",
            data_element_id="moko_kauae_001",
            framework_name="aku_oku",
            framework_origin=AKU_OKU_FRAMEWORK_ORIGIN,
            classification={"category": "o"},
            authority_result={"passed": True},
            authority_body="InDA_certified_tikanga_authority",
            traced_at=datetime.now(timezone.utc).isoformat(),
        )

    def test_is_frozen(self, sample_trace: AkuOkuTraceRecord) -> None:
        """Trace record is immutable."""
        with pytest.raises(AttributeError):
            sample_trace.framework_name = "changed"  # type: ignore[misc]

    def test_fields_present(self, sample_trace: AkuOkuTraceRecord) -> None:
        """All required fields are present."""
        assert sample_trace.framework_name == "aku_oku"
        assert "InDA" in sample_trace.framework_origin
        assert "Lisa Pizzoni" in sample_trace.framework_origin

    def test_attribution_preserved(self, sample_trace: AkuOkuTraceRecord) -> None:
        """Attribution string is permanently recorded in trace."""
        assert sample_trace.framework_origin == AKU_OKU_FRAMEWORK_ORIGIN
        assert AKU_OKU_FRAMEWORK_ORIGIN in sample_trace.to_dict()["framework_origin"]

    def test_to_dict(self, sample_trace: AkuOkuTraceRecord) -> None:
        """to_dict produces correct JSON-safe dict."""
        d = sample_trace.to_dict()
        assert d["trace_id"] == "aku_oku:abc123def456"
        assert d["framework_name"] == "aku_oku"
        assert d["authority_body"] == "InDA_certified_tikanga_authority"


# ---------------------------------------------------------------------------
# ConsentBasis (InDA guardrail v0.5)
# ---------------------------------------------------------------------------

class TestConsentBasis:
    def test_enum_values(self) -> None:
        assert ConsentBasis.INDIVIDUAL.value == "individual"
        assert ConsentBasis.WHANAU.value == "whanau"
        assert ConsentBasis.HAPU.value == "hapu"
        assert ConsentBasis.IWI.value == "iwi"
        assert ConsentBasis.INDA.value == "inda"
        assert ConsentBasis.PUBLIC.value == "public"

    def test_enum_members_count(self) -> None:
        assert len(ConsentBasis) == 6


# ---------------------------------------------------------------------------
# Jurisdiction (InDA guardrail v0.5)
# ---------------------------------------------------------------------------

class TestJurisdiction:
    def test_enum_values(self) -> None:
        assert Jurisdiction.NZ_RESIDENT_ONLY.value == "nz_resident_only"
        assert Jurisdiction.NZ_SOVEREIGN_CLOUD.value == "nz_sovereign_cloud"
        assert Jurisdiction.OFFSHORE_PERMITTED.value == "offshore_permitted"

    def test_enum_members_count(self) -> None:
        assert len(Jurisdiction) == 3


# ---------------------------------------------------------------------------
# PermittedAction (InDA guardrail v0.5)
# ---------------------------------------------------------------------------

class TestPermittedAction:
    def test_enum_values(self) -> None:
        assert PermittedAction.VIEW_RECORD.value == "view_record"
        assert PermittedAction.SUMMARISE.value == "summarise"
        assert PermittedAction.GENERATE_REFERRAL.value == "generate_referral"
        assert PermittedAction.EXTRACT_RISK_SIGNAL.value == "extract_risk_signal"
        assert PermittedAction.USE_FOR_RESEARCH.value == "use_for_research"
        assert PermittedAction.TRAIN_MODEL.value == "train_model"

    def test_enum_members_count(self) -> None:
        assert len(PermittedAction) == 7


# ---------------------------------------------------------------------------
# FieldLevelContract (InDA guardrail v0.5)
# ---------------------------------------------------------------------------

class TestFieldLevelContract:
    def test_defaults(self) -> None:
        contract = FieldLevelContract()
        assert contract.consent_basis == ConsentBasis.INDIVIDUAL
        assert contract.permitted_actions == ()
        assert contract.jurisdiction == Jurisdiction.NZ_RESIDENT_ONLY
        assert contract.retention_rule == ""
        assert contract.review_trigger == ""

    def test_is_frozen(self) -> None:
        contract = FieldLevelContract()
        with pytest.raises(AttributeError):
            contract.consent_basis = ConsentBasis.IWI  # type: ignore[misc]

    def test_to_dict(self) -> None:
        contract = FieldLevelContract(
            consent_basis=ConsentBasis.HAPU,
            permitted_actions=(PermittedAction.SUMMARISE,),
            jurisdiction=Jurisdiction.NZ_SOVEREIGN_CLOUD,
            retention_rule="10 years",
            review_trigger="on_consent_change",
        )
        d = contract.to_dict()
        assert d["consent_basis"] == "hapu"
        assert d["permitted_actions"] == ["summarise"]
        assert d["jurisdiction"] == "nz_sovereign_cloud"
        assert d["retention_rule"] == "10 years"
        assert d["review_trigger"] == "on_consent_change"


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

class TestConstants:
    def test_confidence_threshold(self) -> None:
        """Confidence threshold is 0.8."""
        assert CLASSIFICATION_CONFIDENCE_THRESHOLD == 0.8

    def test_default_rules_contains_known_types(self) -> None:
        """Default classification rules include all expected element types."""
        assert "face_photo" in DEFAULT_CLASSIFICATION_RULES
        assert "moko_kauae_image" in DEFAULT_CLASSIFICATION_RULES
        assert "iwi_affiliation" in DEFAULT_CLASSIFICATION_RULES
        assert "hapu_affiliation" in DEFAULT_CLASSIFICATION_RULES
        assert "marae_affiliation" in DEFAULT_CLASSIFICATION_RULES
        assert "whakapapa_reference" in DEFAULT_CLASSIFICATION_RULES
        assert "cultural_identity_marker" in DEFAULT_CLASSIFICATION_RULES
        assert "rohe_identifier" in DEFAULT_CLASSIFICATION_RULES
        assert "whanau_health_patterns" in DEFAULT_CLASSIFICATION_RULES
        assert "clinical_note" in DEFAULT_CLASSIFICATION_RULES
        assert "intake_form" in DEFAULT_CLASSIFICATION_RULES
        assert "ai_inference_maori_health" in DEFAULT_CLASSIFICATION_RULES

    def test_framework_origin_contains_attribution(self) -> None:
        """Framework origin string contains required attribution."""
        assert "Aku/Oku" in AKU_OKU_FRAMEWORK_ORIGIN
        assert "Lisa Pizzoni" in AKU_OKU_FRAMEWORK_ORIGIN
        assert "InDA" in AKU_OKU_FRAMEWORK_ORIGIN
