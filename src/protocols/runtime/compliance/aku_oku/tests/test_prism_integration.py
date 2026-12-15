"""
Tests for Aku/Oku PRISM trace integration — WQ-UNI-3087.

Covers:
- should_trace_classification for each category
- build_o_category_trace for O-category decisions
- AkuOkuPrismIntegration class interface
- Attribution preservation in all traces
- Independent auditability
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
    AkuOkuClassificationResult,
    AuthorityValidationResult,
    AKU_OKU_FRAMEWORK_ORIGIN,
)
from src.protocols.runtime.compliance.aku_oku.prism_integration import (
    AkuOkuPrismIntegration,
    should_trace_classification,
    build_o_category_trace,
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


def _make_authority_result(
    classification: AkuOkuClassificationResult,
    passed: bool = True,
    collective_granted: bool | None = None,
    collective_body: str | None = None,
) -> AuthorityValidationResult:
    """Create an authority validation result for testing."""
    category = classification.primary_category
    is_o = category == AkuOkuCategory.O or classification.requires_collective_authority
    return AuthorityValidationResult(
        data_element_id=classification.data_element_id,
        category=category if not is_o else AkuOkuCategory.O,
        individual_consent_granted=True,
        collective_authority_granted=collective_granted if is_o else None,
        collective_authority_body=collective_body if is_o else None,
        authority_basis="Test authority validation",
        validated_at=datetime.now(timezone.utc).isoformat(),
        passed=passed,
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def integration() -> AkuOkuPrismIntegration:
    return AkuOkuPrismIntegration()


# ---------------------------------------------------------------------------
# should_trace_classification
# ---------------------------------------------------------------------------

class TestShouldTraceClassification:
    def test_o_category_should_trace(self) -> None:
        """O-category classification should be traced."""
        classification = _make_classification(
            AkuOkuCategory.O, requires_collective=True,
        )
        assert should_trace_classification(classification) is True

    def test_a_category_no_trace(self) -> None:
        """Pure A-category (no split) should not be traced."""
        classification = _make_classification(AkuOkuCategory.A)
        assert should_trace_classification(classification) is False

    def test_split_handling_should_trace(self) -> None:
        """Split-handling case should be traced."""
        classification = _make_classification(
            AkuOkuCategory.A, requires_split=True, requires_collective=True,
        )
        assert should_trace_classification(classification) is True

    def test_collective_authority_should_trace(self) -> None:
        """Any classification requiring collective authority should trace."""
        classification = _make_classification(
            AkuOkuCategory.A, requires_collective=True,
        )
        assert should_trace_classification(classification) is True

    def test_ambiguous_should_trace(self) -> None:
        """AMBIGUOUS classification should be traced for audit trail."""
        classification = _make_classification(AkuOkuCategory.AMBIGUOUS)
        assert should_trace_classification(classification) is True


# ---------------------------------------------------------------------------
# build_o_category_trace
# ---------------------------------------------------------------------------

class TestBuildOCategoryTrace:
    def test_build_trace_has_all_fields(self) -> None:
        """Trace record contains all required fields."""
        classification = _make_classification(
            AkuOkuCategory.O, requires_collective=True,
        )
        auth_result = _make_authority_result(
            classification,
            collective_granted=True,
            collective_body="InDA_certified_tikanga_authority",
        )
        trace = build_o_category_trace(classification, auth_result)

        assert trace.framework_name == "aku_oku"
        assert trace.data_element_id == classification.data_element_id
        assert trace.authority_body == "InDA_certified_tikanga_authority"
        assert trace.trace_id.startswith("aku_oku:")
        assert trace.traced_at is not None

    def test_trace_contains_classification_snapshot(self) -> None:
        """Trace carries a snapshot of the classification result."""
        classification = _make_classification(
            AkuOkuCategory.O, element_id="moko_001",
        )
        auth_result = _make_authority_result(classification)
        trace = build_o_category_trace(classification, auth_result)
        assert trace.classification["data_element_id"] == "moko_001"
        assert trace.classification["primary_category"] == "o"

    def test_trace_contains_authority_snapshot(self) -> None:
        """Trace carries a snapshot of the authority validation result."""
        classification = _make_classification(
            AkuOkuCategory.O, requires_collective=True,
        )
        auth_result = _make_authority_result(
            classification,
            collective_granted=True,
            collective_body="InDA_certified_tikanga_authority",
        )
        trace = build_o_category_trace(classification, auth_result)
        assert trace.authority_result["passed"] is True
        assert trace.authority_result["individual_consent_granted"] is True

    def test_trace_attribution_preserved(self) -> None:
        """Framework attribution is permanently recorded in trace."""
        classification = _make_classification(AkuOkuCategory.O)
        auth_result = _make_authority_result(classification)
        trace = build_o_category_trace(classification, auth_result)
        assert "Aku/Oku" in trace.framework_origin
        assert "Lisa Pizzoni" in trace.framework_origin
        assert "InDA" in trace.framework_origin
        assert trace.framework_origin == AKU_OKU_FRAMEWORK_ORIGIN

    def test_trace_to_dict(self) -> None:
        """Trace serializes to dict correctly."""
        classification = _make_classification(
            AkuOkuCategory.O, element_id="test_002",
        )
        auth_result = _make_authority_result(
            classification,
            collective_granted=True,
            collective_body="test_authority",
        )
        trace = build_o_category_trace(classification, auth_result)
        d = trace.to_dict()
        assert d["framework_name"] == "aku_oku"
        assert d["framework_origin"] == AKU_OKU_FRAMEWORK_ORIGIN
        assert d["authority_body"] == "test_authority"
        assert isinstance(d["classification"], dict)
        assert isinstance(d["authority_result"], dict)

    def test_trace_is_independently_auditable(self) -> None:
        """Trace can be read without any party involvement."""
        classification = _make_classification(AkuOkuCategory.O)
        auth_result = _make_authority_result(classification)
        trace = build_o_category_trace(classification, auth_result)
        # The trace dict is self-contained — no external references needed
        d = trace.to_dict()
        # Has all info needed for audit
        assert "framework_origin" in d
        assert "authority_result" in d
        assert "classification" in d


# ---------------------------------------------------------------------------
# AkuOkuPrismIntegration class
# ---------------------------------------------------------------------------

class TestAkuOkuPrismIntegration:
    def test_should_trace_o(self, integration: AkuOkuPrismIntegration) -> None:
        """Integration class delegates should_trace correctly."""
        classification = _make_classification(AkuOkuCategory.O)
        assert integration.should_trace(classification) is True

    def test_should_trace_a_no_split(self, integration: AkuOkuPrismIntegration) -> None:
        """Integration class: pure A-category should not trace."""
        classification = _make_classification(AkuOkuCategory.A)
        assert integration.should_trace(classification) is False

    def test_build_trace(self, integration: AkuOkuPrismIntegration) -> None:
        """Integration class builds trace correctly."""
        classification = _make_classification(AkuOkuCategory.O)
        auth_result = _make_authority_result(classification)
        trace = integration.build_trace(classification, auth_result)
        assert trace.framework_name == "aku_oku"
        assert trace.data_element_id == classification.data_element_id

    def test_build_trace_dict(self, integration: AkuOkuPrismIntegration) -> None:
        """Integration class builds trace dict correctly."""
        classification = _make_classification(AkuOkuCategory.O)
        auth_result = _make_authority_result(classification)
        d = integration.build_trace_dict(classification, auth_result)
        assert d["framework_name"] == "aku_oku"
        assert "framework_origin" in d

    def test_build_trace_for_split_handling(self, integration: AkuOkuPrismIntegration) -> None:
        """Integration handles split-handling cases."""
        classification = _make_classification(
            AkuOkuCategory.A, requires_split=True, requires_collective=True,
        )
        auth_result = _make_authority_result(
            classification,
            collective_granted=True,
            collective_body="test_authority",
        )
        d = integration.build_trace_dict(classification, auth_result)
        assert d["framework_name"] == "aku_oku"
        assert d["authority_body"] == "test_authority"

    def test_build_trace_for_ambiguous(self, integration: AkuOkuPrismIntegration) -> None:
        """Integration handles AMBIGUOUS cases (stop-default audit trail)."""
        classification = _make_classification(AkuOkuCategory.AMBIGUOUS)
        auth_result = _make_authority_result(
            classification, passed=False, collective_granted=None,
        )
        d = integration.build_trace_dict(classification, auth_result)
        assert d["authority_result"]["passed"] is False
