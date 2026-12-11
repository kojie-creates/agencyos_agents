"""
Tests for AkuOkuAuthorityGate and CollectiveAuthorityResolver — WQ-UNI-3087.

Covers:
- A-category: individual consent only
- O-category: dual-authority (individual + collective)
- AMBIGUOUS: always fails (stop-default)
- Collective authority resolution
- Plain-language explanations
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
    AkuOkuClassificationResult,
)
from src.protocols.runtime.compliance.aku_oku.authority_gate import (
    AkuOkuAuthorityGate,
    CollectiveAuthorityResolver,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_classification(
    category: AkuOkuCategory,
    element_id: str = "test_element_001",
    requires_collective: bool = False,
    requires_split: bool = False,
) -> AkuOkuClassificationResult:
    """Create a classification result for testing."""
    return AkuOkuClassificationResult(
        data_element_id=element_id,
        primary_category=category,
        secondary_categories=(),
        confidence=0.95,
        classification_basis=f"Test classification: {category.value}",
        requires_split_handling=requires_split,
        requires_collective_authority=requires_collective,
        classified_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def gate() -> AkuOkuAuthorityGate:
    """Default authority gate."""
    return AkuOkuAuthorityGate()


# ---------------------------------------------------------------------------
# CollectiveAuthorityResolver
# ---------------------------------------------------------------------------

class TestCollectiveAuthorityResolver:
    @pytest.fixture
    def resolver(self) -> CollectiveAuthorityResolver:
        return CollectiveAuthorityResolver()

    def test_resolve_known_type(self, resolver: CollectiveAuthorityResolver) -> None:
        """Known O-category type resolves to authority body."""
        body = resolver.resolve_authority_body("moko_kauae")
        assert body is not None
        assert "tikanga" in body

    def test_resolve_known_image_type(self, resolver: CollectiveAuthorityResolver) -> None:
        """Moko kauae image type resolves to authority body."""
        body = resolver.resolve_authority_body("moko_kauae_image")
        assert body is not None

    def test_resolve_iwi_affiliation(self, resolver: CollectiveAuthorityResolver) -> None:
        """Iwi affiliation resolves to authority body."""
        body = resolver.resolve_authority_body("iwi_affiliation")
        assert body == "relevant_iwi_authority"

    def test_resolve_unknown_type(self, resolver: CollectiveAuthorityResolver) -> None:
        """Unknown O-category type returns None."""
        body = resolver.resolve_authority_body("unknown_o_type")
        assert body is None

    def test_resolve_with_specific_authority(self, resolver: CollectiveAuthorityResolver) -> None:
        """Context-specific authority overrides default."""
        body = resolver.resolve_authority_body("moko_kauae", context={
            "specific_authority": "Ngai_Tahu_cultural_committee",
        })
        assert body == "Ngai_Tahu_cultural_committee"

    def test_check_collective_authority_default_false(
        self, resolver: CollectiveAuthorityResolver
    ) -> None:
        """Default collective authority check returns False."""
        granted = resolver.check_collective_authority(
            authority_body="test_body",
            data_element_id="test_001",
        )
        assert granted is False

    def test_check_collective_authority_from_context(
        self, resolver: CollectiveAuthorityResolver
    ) -> None:
        """Collective authority from context is used."""
        granted = resolver.check_collective_authority(
            authority_body="test_body",
            data_element_id="test_001",
            context={"collective_consent": True},
        )
        assert granted is True

    def test_custom_authority_map(self) -> None:
        """Custom authority map overrides default."""
        custom_map = {
            "custom_type": "custom_authority_body",
        }
        resolver = CollectiveAuthorityResolver(authority_map=custom_map)
        body = resolver.resolve_authority_body("custom_type")
        assert body == "custom_authority_body"
        # Default types not in custom map return None
        assert resolver.resolve_authority_body("moko_kauae") is None


# ---------------------------------------------------------------------------
# A-category validation
# ---------------------------------------------------------------------------

class TestACategoryAuthority:
    def test_consent_granted_passes(self, gate: AkuOkuAuthorityGate) -> None:
        """A-category with consent passes."""
        classification = _make_classification(AkuOkuCategory.A)
        result = gate.validate_authority(classification, individual_consent=True)
        assert result.passed is True
        assert result.category == AkuOkuCategory.A
        assert result.individual_consent_granted is True
        assert result.collective_authority_granted is None
        assert result.collective_authority_body is None

    def test_consent_not_granted_fails(self, gate: AkuOkuAuthorityGate) -> None:
        """A-category without consent fails."""
        classification = _make_classification(AkuOkuCategory.A)
        result = gate.validate_authority(classification, individual_consent=False)
        assert result.passed is False
        assert result.individual_consent_granted is False

    def test_authority_basis_contains_framework(self, gate: AkuOkuAuthorityGate) -> None:
        """Authority basis includes framework attribution."""
        classification = _make_classification(AkuOkuCategory.A)
        result = gate.validate_authority(classification, individual_consent=True)
        assert "Aku/Oku" in result.authority_basis
        assert "InDA" in result.authority_basis


# ---------------------------------------------------------------------------
# O-category validation (dual-authority)
# ---------------------------------------------------------------------------

class TestOCategoryAuthority:
    def test_dual_authority_passes(self, gate: AkuOkuAuthorityGate) -> None:
        """O-category with both consents passes."""
        classification = _make_classification(
            AkuOkuCategory.O, requires_collective=True,
        )
        result = gate.validate_authority(
            classification,
            individual_consent=True,
            context={
                "o_category_type": "moko_kauae",
                "collective_consent": True,
            },
        )
        assert result.passed is True
        assert result.individual_consent_granted is True
        assert result.collective_authority_granted is True
        assert result.collective_authority_body is not None

    def test_dual_authority_individual_fails(self, gate: AkuOkuAuthorityGate) -> None:
        """O-category without individual consent fails."""
        classification = _make_classification(
            AkuOkuCategory.O, requires_collective=True,
        )
        result = gate.validate_authority(
            classification,
            individual_consent=False,
            context={
                "o_category_type": "moko_kauae",
                "collective_consent": True,
            },
        )
        assert result.passed is False

    def test_dual_authority_collective_fails(self, gate: AkuOkuAuthorityGate) -> None:
        """O-category without collective consent fails."""
        classification = _make_classification(
            AkuOkuCategory.O, requires_collective=True,
        )
        result = gate.validate_authority(
            classification,
            individual_consent=True,
            context={
                "o_category_type": "moko_kauae",
                "collective_consent": False,
            },
        )
        assert result.passed is False
        assert result.individual_consent_granted is True
        assert result.collective_authority_granted is False

    def test_dual_authority_both_fail(self, gate: AkuOkuAuthorityGate) -> None:
        """O-category without any consent fails."""
        classification = _make_classification(
            AkuOkuCategory.O, requires_collective=True,
        )
        result = gate.validate_authority(
            classification,
            individual_consent=False,
            context={
                "o_category_type": "moko_kauae",
                "collective_consent": False,
            },
        )
        assert result.passed is False
        assert result.individual_consent_granted is False
        assert result.collective_authority_granted is False

    def test_authority_body_resolved(self, gate: AkuOkuAuthorityGate) -> None:
        """Authority body is resolved and recorded for O-category."""
        classification = _make_classification(
            AkuOkuCategory.O, requires_collective=True,
        )
        result = gate.validate_authority(
            classification,
            individual_consent=True,
            context={
                "o_category_type": "moko_kauae",
                "collective_consent": True,
            },
        )
        assert result.collective_authority_body is not None
        assert "tikanga" in result.collective_authority_body

    def test_unresolvable_authority_body_fails(self, gate: AkuOkuAuthorityGate) -> None:
        """O-category with unresolvable authority body fails."""
        classification = _make_classification(
            AkuOkuCategory.O, requires_collective=True,
        )
        result = gate.validate_authority(
            classification,
            individual_consent=True,
            context={
                "o_category_type": "unknown_o_type_xyz",
                "collective_consent": True,
            },
        )
        assert result.passed is False
        assert result.collective_authority_body is None

    def test_split_handling_triggers_o_validation(self, gate: AkuOkuAuthorityGate) -> None:
        """Split-handling case (A+O) triggers O-category path."""
        classification = _make_classification(
            AkuOkuCategory.A, requires_collective=True, requires_split=True,
        )
        result = gate.validate_authority(
            classification,
            individual_consent=True,
            context={
                "o_category_type": "moko_kauae",
                "collective_consent": True,
            },
        )
        # requires_collective_authority=True triggers O validation path
        assert result.category == AkuOkuCategory.O


# ---------------------------------------------------------------------------
# AMBIGUOUS — stop-default
# ---------------------------------------------------------------------------

class TestAmbiguousAuthority:
    def test_ambiguous_always_fails(self, gate: AkuOkuAuthorityGate) -> None:
        """AMBIGUOUS classification always fails regardless of consent."""
        classification = _make_classification(AkuOkuCategory.AMBIGUOUS)
        result = gate.validate_authority(classification, individual_consent=True)
        assert result.passed is False
        assert result.category == AkuOkuCategory.AMBIGUOUS

    def test_ambiguous_reason_in_basis(self, gate: AkuOkuAuthorityGate) -> None:
        """AMBIGUOUS failure includes reason in authority basis."""
        classification = _make_classification(
            AkuOkuCategory.AMBIGUOUS,
            element_id="unknown_001",
        )
        result = gate.validate_authority(classification, individual_consent=True)
        assert "AMBIGUOUS" in result.authority_basis
        assert "cannot proceed" in result.authority_basis.lower()

    def test_ambiguous_without_consent(self, gate: AkuOkuAuthorityGate) -> None:
        """AMBIGUOUS fails even without consent (consent irrelevant)."""
        classification = _make_classification(AkuOkuCategory.AMBIGUOUS)
        result = gate.validate_authority(classification, individual_consent=False)
        assert result.passed is False


# ---------------------------------------------------------------------------
# Plain-language explanations
# ---------------------------------------------------------------------------

class TestPlainLanguageExplanation:
    def test_a_category_pass_explanation(self, gate: AkuOkuAuthorityGate) -> None:
        """A-category pass produces positive explanation."""
        classification = _make_classification(AkuOkuCategory.A)
        result = gate.validate_authority(classification, individual_consent=True)
        explanation = gate.produce_plain_language_explanation(result)
        assert "PASSED" in explanation
        assert "Individual consent granted" in explanation

    def test_o_category_pass_explanation(self, gate: AkuOkuAuthorityGate) -> None:
        """O-category pass produces positive explanation."""
        classification = _make_classification(
            AkuOkuCategory.O, requires_collective=True,
        )
        result = gate.validate_authority(
            classification,
            individual_consent=True,
            context={"o_category_type": "moko_kauae", "collective_consent": True},
        )
        explanation = gate.produce_plain_language_explanation(result)
        assert "PASSED" in explanation
        assert "collective authority" in explanation.lower()

    def test_ambiguous_explanation(self, gate: AkuOkuAuthorityGate) -> None:
        """AMBIGUOUS failure produces clear stop explanation."""
        classification = _make_classification(AkuOkuCategory.AMBIGUOUS)
        result = gate.validate_authority(classification, individual_consent=True)
        explanation = gate.produce_plain_language_explanation(result)
        assert "FAILED" in explanation
        assert "cannot proceed" in explanation.lower()
        assert "could not be classified" in explanation.lower()

    def test_o_category_fail_explanation(self, gate: AkuOkuAuthorityGate) -> None:
        """O-category failure explains what is missing."""
        classification = _make_classification(
            AkuOkuCategory.O, requires_collective=True,
        )
        result = gate.validate_authority(
            classification,
            individual_consent=True,
            context={"o_category_type": "moko_kauae", "collective_consent": False},
        )
        explanation = gate.produce_plain_language_explanation(result)
        assert "FAILED" in explanation
        assert "collective authority" in explanation.lower()
        assert "not been granted" in explanation.lower()

    def test_a_category_fail_explanation(self, gate: AkuOkuAuthorityGate) -> None:
        """A-category failure explains consent not granted."""
        classification = _make_classification(AkuOkuCategory.A)
        result = gate.validate_authority(classification, individual_consent=False)
        explanation = gate.produce_plain_language_explanation(result)
        assert "FAILED" in explanation
        assert "consent" in explanation.lower()
