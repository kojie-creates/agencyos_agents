"""
Tests for AkuOkuClassifierEngine — WQ-UNI-3087.

Covers:
- Classification of A-category elements
- Classification of O-category elements
- Stop-default for AMBIGUOUS elements
- Split-handling detection for mixed-content elements
- Batch classification
- Split handling directive production
- Unknown element types
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
)
from src.protocols.runtime.compliance.aku_oku.classifier import (
    AkuOkuClassifierEngine,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def engine() -> AkuOkuClassifierEngine:
    """Default classifier engine."""
    return AkuOkuClassifierEngine()


# ---------------------------------------------------------------------------
# A-category classification
# ---------------------------------------------------------------------------

class TestACategoryClassification:
    def test_classify_face_photo(self, engine: AkuOkuClassifierEngine) -> None:
        """Face photo classifies as A-category by default."""
        result = engine.classify_element("face_photo")
        assert result.primary_category == AkuOkuCategory.A
        assert result.confidence >= 0.8

    def test_classify_medication(self, engine: AkuOkuClassifierEngine) -> None:
        """Medication classifies as A-category."""
        result = engine.classify_element("medication")
        assert result.primary_category == AkuOkuCategory.A

    def test_classify_clinical_symptom(self, engine: AkuOkuClassifierEngine) -> None:
        """Clinical symptom classifies as A-category."""
        result = engine.classify_element("clinical_symptom")
        assert result.primary_category == AkuOkuCategory.A

    def test_classify_date_of_birth(self, engine: AkuOkuClassifierEngine) -> None:
        """Date of birth classifies as A-category."""
        result = engine.classify_element("date_of_birth")
        assert result.primary_category == AkuOkuCategory.A

    def test_a_category_no_split(self, engine: AkuOkuClassifierEngine) -> None:
        """Pure A-category element does not require split handling."""
        result = engine.classify_element("medication")
        assert result.requires_split_handling is False
        assert result.requires_collective_authority is False


# ---------------------------------------------------------------------------
# O-category classification
# ---------------------------------------------------------------------------

class TestOCategoryClassification:
    def test_classify_moko_kauae(self, engine: AkuOkuClassifierEngine) -> None:
        """Moko kauae image classifies as O-category."""
        result = engine.classify_element("moko_kauae_image")
        assert result.primary_category == AkuOkuCategory.O
        assert result.requires_collective_authority is True

    def test_classify_iwi_affiliation(self, engine: AkuOkuClassifierEngine) -> None:
        """Iwi affiliation classifies as O-category."""
        result = engine.classify_element("iwi_affiliation")
        assert result.primary_category == AkuOkuCategory.O
        assert result.requires_collective_authority is True

    def test_classify_whakapapa(self, engine: AkuOkuClassifierEngine) -> None:
        """Whakapapa reference classifies as O-category."""
        result = engine.classify_element("whakapapa_reference")
        assert result.primary_category == AkuOkuCategory.O

    def test_classify_cultural_identity(self, engine: AkuOkuClassifierEngine) -> None:
        """Cultural identity marker classifies as O-category."""
        result = engine.classify_element("cultural_identity_marker")
        assert result.primary_category == AkuOkuCategory.O

    def test_o_category_no_split_handling(self, engine: AkuOkuClassifierEngine) -> None:
        """Pure O-category element does not need split handling."""
        result = engine.classify_element("moko_kauae_image")
        assert result.requires_split_handling is False
        assert result.requires_collective_authority is True


# ---------------------------------------------------------------------------
# AMBIGUOUS / stop-default
# ---------------------------------------------------------------------------

class TestAmbiguousClassification:
    def test_classify_clinical_note(self, engine: AkuOkuClassifierEngine) -> None:
        """Clinical note without metadata is AMBIGUOUS (stop-default)."""
        result = engine.classify_element("clinical_note")
        assert result.primary_category == AkuOkuCategory.AMBIGUOUS
        assert result.requires_split_handling is False
        assert result.requires_collective_authority is False

    def test_classify_intake_form(self, engine: AkuOkuClassifierEngine) -> None:
        """Intake form without metadata is AMBIGUOUS (stop-default)."""
        result = engine.classify_element("intake_form")
        assert result.primary_category == AkuOkuCategory.AMBIGUOUS

    def test_unknown_element_type(self, engine: AkuOkuClassifierEngine) -> None:
        """Unknown element type is AMBIGUOUS (stop-default)."""
        result = engine.classify_element("unknown_type_xyz")
        assert result.primary_category == AkuOkuCategory.AMBIGUOUS
        assert result.confidence == 0.0

    def test_empty_element_type_raises(self, engine: AkuOkuClassifierEngine) -> None:
        """Empty element_type raises ValueError."""
        with pytest.raises(ValueError, match="element_type is required"):
            engine.classify_element("")
        with pytest.raises(ValueError, match="element_type is required"):
            engine.classify_element("   ")


# ---------------------------------------------------------------------------
# Split handling detection
# ---------------------------------------------------------------------------

class TestSplitHandlingDetection:
    def test_face_photo_with_moko_keyword(self, engine: AkuOkuClassifierEngine) -> None:
        """Face photo with moko keywords triggers split handling."""
        result = engine.classify_element("face_photo", metadata={
            "content_keywords": ["face", "moko_kauae"],
        })
        assert result.primary_category == AkuOkuCategory.A
        assert result.requires_split_handling is True
        assert result.requires_collective_authority is True
        assert AkuOkuCategory.O in result.secondary_categories

    def test_face_photo_without_moko(self, engine: AkuOkuClassifierEngine) -> None:
        """Face photo without O-category keywords does not split."""
        result = engine.classify_element("face_photo", metadata={
            "content_keywords": ["face", "smiling"],
        })
        assert result.primary_category == AkuOkuCategory.A
        assert result.requires_split_handling is False
        assert result.requires_collective_authority is False

    def test_split_detected_with_explicit_flag(self, engine: AkuOkuClassifierEngine) -> None:
        """Explicit has_o_content flag triggers split handling."""
        result = engine.classify_element("face_photo", metadata={
            "has_o_content": True,
        })
        assert result.requires_split_handling is True
        assert AkuOkuCategory.O in result.secondary_categories

    def test_split_by_field_classification(self, engine: AkuOkuClassifierEngine) -> None:
        """Field classification metadata triggers split handling."""
        result = engine.classify_element("intake_form", metadata={
            "category_hint": "mixed",
            "field_classification": {
                "name": "a",
                "ethnicity": "o",
                "dob": "a",
            },
        })
        assert result.requires_split_handling is True
        assert AkuOkuCategory.O in result.secondary_categories

    def test_clinical_note_with_iwi_content(self, engine: AkuOkuClassifierEngine) -> None:
        """Clinical note with iwi keywords resolves to higher confidence."""
        result = engine.classify_element("clinical_note", metadata={
            "category_hint": "mixed",
            "content_analysis": "contains_maori_content",
            "content_keywords": ["iwi", "whakapapa"],
        })
        # With category_hint + content_analysis present, confidence should be above threshold
        # 0.3 + 2*0.25 = 0.8 >= 0.8 threshold
        assert result.primary_category != AkuOkuCategory.AMBIGUOUS
        assert result.requires_split_handling is True

    def test_detect_split_handling(self, engine: AkuOkuClassifierEngine) -> None:
        """detect_split_handling produces directive for split content."""
        result = engine.classify_element("face_photo", metadata={
            "has_o_content": True,
        })
        directive = engine.detect_split_handling(result)
        assert directive is not None
        assert directive.data_element_id == result.data_element_id
        assert "not_indexed" in directive.o_restrictions
        assert "not_enrolled" in directive.o_restrictions
        assert "not_extracted_as_biometric" in directive.o_restrictions

    def test_detect_split_handling_no_split(self, engine: AkuOkuClassifierEngine) -> None:
        """detect_split_handling returns None when no split needed."""
        result = engine.classify_element("medication")
        directive = engine.detect_split_handling(result)
        assert directive is None

    def test_detect_split_handling_with_custom_restrictions(self, engine: AkuOkuClassifierEngine) -> None:
        """Custom restrictions from metadata are used in directive."""
        result = engine.classify_element("face_photo", metadata={
            "has_o_content": True,
        })
        directive = engine.detect_split_handling(result, metadata={
            "o_restrictions": ["custom_restriction_1", "custom_restriction_2"],
        })
        assert directive is not None
        assert "custom_restriction_1" in directive.o_restrictions
        assert "custom_restriction_2" in directive.o_restrictions


# ---------------------------------------------------------------------------
# Batch classification
# ---------------------------------------------------------------------------

class TestBatchClassification:
    def test_classify_batch(self, engine: AkuOkuClassifierEngine) -> None:
        """Batch classification returns results for all elements."""
        elements = [
            ("medication", None),
            ("moko_kauae_image", None),
            ("clinical_note", None),
        ]
        results = engine.classify_batch(elements)
        assert len(results) == 3
        assert results[0].primary_category == AkuOkuCategory.A
        assert results[1].primary_category == AkuOkuCategory.O
        assert results[2].primary_category == AkuOkuCategory.AMBIGUOUS

    def test_batch_unique_ids(self, engine: AkuOkuClassifierEngine) -> None:
        """Batch classification produces unique element IDs."""
        elements = [
            ("medication", None),
            ("medication", None),
        ]
        results = engine.classify_batch(elements)
        assert results[0].data_element_id != results[1].data_element_id


# ---------------------------------------------------------------------------
# Custom rules
# ---------------------------------------------------------------------------

class TestCustomRules:
    def test_custom_rules_override_defaults(self) -> None:
        """Custom classification rules override defaults."""
        custom_rules = {
            "face_photo": (AkuOkuCategory.O, True, "Custom rule — always O"),
        }
        engine = AkuOkuClassifierEngine(classification_rules=custom_rules)
        result = engine.classify_element("face_photo")
        assert result.primary_category == AkuOkuCategory.O

    def test_unknown_type_in_custom_rules(self) -> None:
        """Unknown type with no custom rule returns AMBIGUOUS."""
        custom_rules = {
            "face_photo": (AkuOkuCategory.A, False, "Custom"),
        }
        engine = AkuOkuClassifierEngine(classification_rules=custom_rules)
        result = engine.classify_element("unknown_type")
        assert result.primary_category == AkuOkuCategory.AMBIGUOUS

    def test_custom_confidence_threshold(self) -> None:
        """Custom confidence threshold changes stop-default behavior."""
        engine = AkuOkuClassifierEngine(confidence_threshold=0.5)
        result = engine.classify_element("clinical_note", metadata={
            "category_hint": "mixed",
        })
        # With threshold 0.5, the clinical_note should classify above threshold
        assert result.confidence >= 0.5


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_classification_basis_includes_reason(self, engine: AkuOkuClassifierEngine) -> None:
        """Classification basis contains meaningful reason."""
        result = engine.classify_element("unknown_type_xyz")
        assert "unknown" in result.classification_basis.lower()

    def test_confidence_boost_from_metadata(self, engine: AkuOkuClassifierEngine) -> None:
        """Metadata boosts confidence for known types."""
        result_no_meta = engine.classify_element("medication")
        result_with_meta = engine.classify_element("medication", metadata={
            "source": "clinical_system",
            "verified": True,
            "consent_status": "granted",
        })
        assert result_with_meta.confidence >= result_no_meta.confidence
