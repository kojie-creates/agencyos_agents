"""
Tests for AkuOkuBridge — WQ-UNI-3087.

100% coverage target. Covers all paths:
- Pass: A-category with individual consent
- Pass: O-category with individual + collective consent
- Block: AMBIGUOUS classification → stop-default
- Block: A-category without individual consent
- Block: O-category without collective consent
- Block: O-category without individual consent
- Block: Unknown element type → synthetic AMBIGUOUS
- Split-handling: A-category with O-category secondary content
- Trace: O-category produces trace record
- Trace: AMBIGUOUS produces trace record
- No trace: A-category pass without split handling
- Batch: mixed pass/block elements
- Non-blocking: Supabase persistence failure
- Non-blocking: Violation writer failure
"""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec, patch

import pytest

from src.protocols.runtime.compliance.aku_oku.ucl013_bridge import (
    AkuOkuBridge,
    AkuOkuBridgeResult,
    BlockedElement,
    ConsentContext,
    DataElementInput,
    TaggedElement,
)
from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuCategory
from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_classifier(result_map: dict | None = None):
    """Create a mock classifier that returns predefined results by element_type."""
    mock = MagicMock()
    mock.classify_element.side_effect = (
        result_map.get if result_map else lambda t, **kw: _classify_result(t)
    )
    return mock


def _classify_result(
    element_type: str,
    metadata: dict | None = None,
    element_id: str | None = None,
) -> "AkuOkuClassificationResult":
    """Simple classification for test defaults."""
    from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
    from datetime import datetime, timezone
    eid = element_id or f"{element_type}_test"
    now = datetime.now(timezone.utc).isoformat()

    mapping = {
        "face_photo": ("a", False, False, 0.95),
        "moko_kauae_image": ("o", True, False, 0.95),
        "clinical_note": ("ambiguous", False, False, 0.3),
        "iwi_affiliation": ("o", True, False, 0.95),
        "clinical_symptom": ("a", False, False, 0.95),
    }
    cat_str, requires_collective, requires_split, conf = mapping.get(
        element_type, ("a", False, False, 0.9)
    )

    return AkuOkuClassificationResult(
        data_element_id=eid,
        primary_category=AkuOkuCategory(cat_str),
        secondary_categories=(),
        confidence=conf,
        classification_basis=f"Test: {element_type}",
        requires_split_handling=requires_split,
        requires_collective_authority=requires_collective,
        classified_at=now,
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def classifier() -> MagicMock:
    """Mock classifier returning deterministic results."""
    mock = MagicMock()
    mock.classify_element.side_effect = _classify_result
    return mock


@pytest.fixture
def authority_gate() -> MagicMock:
    """Mock authority gate — always passes by default."""
    mock = MagicMock()
    mock.validate_authority.return_value = _authority_result(
        passed=True, category="a"
    )
    mock.produce_plain_language_explanation.return_value = "Authority check FAILED."
    return mock


@pytest.fixture
def violation_writer() -> MagicMock:
    """Mock ControlViolationWriter."""
    mock = create_autospec(ControlViolationWriter, instance=True)
    return mock


@pytest.fixture
def persistence() -> MagicMock:
    """Mock Supabase persistence adapter."""
    return MagicMock()


@pytest.fixture
def bridge(
    classifier: MagicMock,
    authority_gate: MagicMock,
    violation_writer: MagicMock,
    persistence: MagicMock,
) -> AkuOkuBridge:
    """Default bridge with mocked dependencies."""
    return AkuOkuBridge(
        classifier=classifier,
        authority_gate=authority_gate,
        violation_writer=violation_writer,
        persistence=persistence,
    )


@pytest.fixture
def consent_all() -> ConsentContext:
    """Consent context: individual + collective both granted."""
    return ConsentContext(
        individual_consent=True,
        collective_consent=True,
    )


@pytest.fixture
def consent_individual_only() -> ConsentContext:
    """Consent context: only individual consent granted."""
    return ConsentContext(
        individual_consent=True,
        collective_consent=False,
    )


@pytest.fixture
def consent_none() -> ConsentContext:
    """Consent context: no consent granted."""
    return ConsentContext(
        individual_consent=False,
        collective_consent=False,
    )


def _authority_result(
    passed: bool,
    category: str = "a",
    individual: bool = True,
    collective: bool | None = None,
    body: str | None = None,
) -> "AuthorityValidationResult":
    """Create an authority validation result for testing."""
    from src.protocols.runtime.compliance.aku_oku.schema import AuthorityValidationResult
    from datetime import datetime, timezone
    return AuthorityValidationResult(
        data_element_id="test_elem",
        category=AkuOkuCategory(category),
        individual_consent_granted=individual,
        collective_authority_granted=collective,
        collective_authority_body=body,
        authority_basis="Test authority result",
        validated_at=datetime.now(timezone.utc).isoformat(),
        passed=passed,
    )


# ---------------------------------------------------------------------------
# Pass paths
# ---------------------------------------------------------------------------


class TestPassPaths:
    """Elements that pass authority validation."""

    def test_a_category_with_consent(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """A-category element with individual consent passes."""
        elements = [DataElementInput(element_type="clinical_symptom")]
        result = bridge.evaluate(elements, consent_all)

        assert len(result.passed_elements) == 1
        assert len(result.blocked_elements) == 0
        assert len(result.violations) == 0
        assert result.passed_elements[0].element_type == "clinical_symptom"
        assert result.passed_elements[0].classification.primary_category == AkuOkuCategory.A
        assert result.passed_elements[0].authority_result.passed is True

    def test_o_category_with_dual_consent(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """O-category element with individual + collective consent passes."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        bridge._classifier.classify_element.side_effect = None
        bridge._classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="moko_test",
            primary_category=AkuOkuCategory.O,
            secondary_categories=(),
            confidence=0.95,
            classification_basis="Moko kauae detected",
            requires_split_handling=False,
            requires_collective_authority=True,
            classified_at=now,
        )
        bridge._authority_gate.validate_authority.return_value = _authority_result(
            passed=True,
            category="o",
            collective=True,
            body="InDA_certified_tikanga_authority",
        )

        elements = [DataElementInput(element_type="moko_kauae_image")]
        result = bridge.evaluate(elements, consent_all)

        assert len(result.passed_elements) == 1
        assert result.passed_elements[0].classification.primary_category == AkuOkuCategory.O
        assert result.passed_elements[0].authority_result.collective_authority_body == (
            "InDA_certified_tikanga_authority"
        )

    def test_o_category_produces_trace(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """O-category element produces a trace record."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        bridge._classifier.classify_element.side_effect = None
        bridge._classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="trace_test",
            primary_category=AkuOkuCategory.O,
            secondary_categories=(),
            confidence=0.95,
            classification_basis="O-category",
            requires_split_handling=False,
            requires_collective_authority=True,
            classified_at=now,
        )
        bridge._authority_gate.validate_authority.return_value = _authority_result(
            passed=True, category="o", collective=True
        )

        elements = [DataElementInput(element_type="moko_kauae_image")]
        result = bridge.evaluate(elements, consent_all)

        assert len(result.traces) == 1
        assert result.traces[0].framework_name == "aku_oku"
        assert result.traces[0].data_element_id == "trace_test"

    def test_a_category_no_trace(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """Plain A-category pass produces no trace record."""
        elements = [DataElementInput(element_type="clinical_symptom")]
        result = bridge.evaluate(elements, consent_all)

        assert len(result.traces) == 0

    def test_passed_element_carries_split_directive(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """Split-handling element carries directive on tagged element."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        bridge._classifier.classify_element.side_effect = None
        bridge._classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="split_test",
            primary_category=AkuOkuCategory.A,
            secondary_categories=(AkuOkuCategory.O,),
            confidence=0.85,
            classification_basis="Face photo with moko kauae",
            requires_split_handling=True,
            requires_collective_authority=True,
            classified_at=now,
        )
        bridge._authority_gate.validate_authority.return_value = _authority_result(
            passed=True, category="a", collective=True
        )
        from src.protocols.runtime.compliance.aku_oku.schema import SplitHandlingDirective
        from datetime import datetime, timezone
        bridge._classifier.detect_split_handling.return_value = SplitHandlingDirective(
            data_element_id="split_test",
            a_content_description="Face image (A-category)",
            o_content_description="Moko kauae present (O-category)",
            o_restrictions=("not_indexed", "not_enrolled"),
            directive_issued_at=datetime.now(timezone.utc).isoformat(),
        )

        elements = [DataElementInput(
            element_type="face_photo",
            metadata={"content_keywords": ["moko_kauae"]},
        )]
        result = bridge.evaluate(elements, consent_all)

        assert len(result.passed_elements) == 1
        tagged = result.passed_elements[0]
        assert tagged.split_directive is not None
        assert tagged.split_directive.data_element_id == "split_test"
        assert "not_indexed" in tagged.split_directive.o_restrictions

    def test_persists_to_supabase(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """Verify Supabase write methods called on passing path."""
        elements = [DataElementInput(element_type="clinical_symptom")]
        bridge.evaluate(elements, consent_all)

        assert bridge._persistence.write_classification.called
        assert bridge._persistence.write_authority_decision.called


# ---------------------------------------------------------------------------
# Block paths
# ---------------------------------------------------------------------------


class TestBlockPaths:
    """Elements that fail authority validation."""

    def test_ambiguous_stop_default(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """AMBIGUOUS classification blocks with stop-default."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        bridge._classifier.classify_element.side_effect = None
        bridge._classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="ambig_test",
            primary_category=AkuOkuCategory.AMBIGUOUS,
            secondary_categories=(),
            confidence=0.3,
            classification_basis="Below confidence threshold",
            requires_split_handling=False,
            requires_collective_authority=False,
            classified_at=now,
        )

        elements = [DataElementInput(element_type="clinical_note")]
        result = bridge.evaluate(elements, consent_all)

        assert len(result.blocked_elements) == 1
        assert len(result.passed_elements) == 0
        assert result.blocked_elements[0].classification.primary_category == AkuOkuCategory.AMBIGUOUS
        assert "AMBIGUOUS" in result.blocked_elements[0].reason

    def test_ambiguous_writes_violation(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """AMBIGUOUS result writes UCL-013 violation."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        bridge._classifier.classify_element.side_effect = None
        bridge._classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="ambig_violation",
            primary_category=AkuOkuCategory.AMBIGUOUS,
            secondary_categories=(),
            confidence=0.3,
            classification_basis="Low confidence",
            requires_split_handling=False,
            requires_collective_authority=False,
            classified_at=now,
        )

        elements = [DataElementInput(element_type="clinical_note")]
        result = bridge.evaluate(elements, consent_all)

        assert len(result.violations) == 1
        assert result.violations[0].control_id == "UCL-013"
        assert result.violations[0].violation_type == "aku_oku_authority_failure"
        assert result.violations[0].blocked is True

    def test_ambiguous_produces_trace(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """AMBIGUOUS result produces trace record for audit trail."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        bridge._classifier.classify_element.side_effect = None
        bridge._classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="ambig_trace",
            primary_category=AkuOkuCategory.AMBIGUOUS,
            secondary_categories=(),
            confidence=0.3,
            classification_basis="Low confidence",
            requires_split_handling=False,
            requires_collective_authority=False,
            classified_at=now,
        )

        elements = [DataElementInput(element_type="clinical_note")]
        result = bridge.evaluate(elements, consent_all)

        assert len(result.traces) == 1

    def test_a_category_no_individual_consent(
        self, bridge: AkuOkuBridge, consent_none: ConsentContext
    ):
        """A-category without individual consent blocks."""
        bridge._authority_gate.validate_authority.return_value = _authority_result(
            passed=False, category="a", individual=False,
        )

        elements = [DataElementInput(element_type="clinical_symptom")]
        result = bridge.evaluate(elements, consent_none)

        assert len(result.blocked_elements) == 1
        assert len(result.violations) == 1
        assert result.violations[0].control_id == "UCL-013"

    def test_o_category_no_collective_consent(
        self, bridge: AkuOkuBridge, consent_individual_only: ConsentContext
    ):
        """O-category without collective consent blocks."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        bridge._classifier.classify_element.side_effect = None
        bridge._classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="o_no_collective",
            primary_category=AkuOkuCategory.O,
            secondary_categories=(),
            confidence=0.95,
            classification_basis="Iwi affiliation",
            requires_split_handling=False,
            requires_collective_authority=True,
            classified_at=now,
        )
        bridge._authority_gate.validate_authority.return_value = _authority_result(
            passed=False,
            category="o",
            collective=False,
            body="relevant_iwi_authority",
        )

        elements = [DataElementInput(element_type="iwi_affiliation")]
        result = bridge.evaluate(elements, consent_individual_only)

        assert len(result.blocked_elements) == 1
        assert len(result.violations) == 1

    def test_unknown_element_type(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """Unknown element type raises ValueError → treated as blocked."""
        bridge._classifier.classify_element.side_effect = ValueError(
            "Unknown element type 'unknown_type'"
        )

        elements = [DataElementInput(element_type="unknown_type")]
        result = bridge.evaluate(elements, consent_all)

        assert len(result.blocked_elements) == 1
        assert len(result.passed_elements) == 0
        assert "Unknown" in result.blocked_elements[0].reason

    def test_unknown_element_type_writes_violation(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """Unknown element type writes UCL-013 violation."""
        bridge._classifier.classify_element.side_effect = ValueError(
            "Unknown element type 'bad_type'"
        )

        elements = [DataElementInput(element_type="bad_type")]
        result = bridge.evaluate(elements, consent_all)

        assert len(result.violations) == 1
        assert result.violations[0].control_id == "UCL-013"


# ---------------------------------------------------------------------------
# Batch evaluation
# ---------------------------------------------------------------------------


class TestBatchEvaluation:
    """Batch evaluation with mixed results."""

    def test_mixed_pass_block(
        self,
        classifier: MagicMock,
        authority_gate: MagicMock,
        violation_writer: MagicMock,
        persistence: MagicMock,
    ):
        """Mixed batch returns both passed and blocked elements."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        a_result = AkuOkuClassificationResult(
            data_element_id="elem_a", primary_category=AkuOkuCategory.A,
            secondary_categories=(), confidence=0.95,
            classification_basis="A", requires_split_handling=False,
            requires_collective_authority=False, classified_at=now,
        )
        o_result = AkuOkuClassificationResult(
            data_element_id="elem_o", primary_category=AkuOkuCategory.O,
            secondary_categories=(), confidence=0.95,
            classification_basis="O", requires_split_handling=False,
            requires_collective_authority=True, classified_at=now,
        )
        classifier.classify_element.side_effect = [a_result, o_result]
        authority_gate.validate_authority.side_effect = [
            _authority_result(passed=True, category="a"),
            _authority_result(passed=False, category="o", collective=False),
        ]

        bridge = AkuOkuBridge(
            classifier=classifier,
            authority_gate=authority_gate,
            violation_writer=violation_writer,
            persistence=persistence,
        )

        elements = [
            DataElementInput(element_type="clinical_symptom"),
            DataElementInput(element_type="moko_kauae_image"),
        ]
        result = bridge.evaluate(elements, ConsentContext(
            individual_consent=True, collective_consent=False,
        ))

        assert len(result.passed_elements) == 1
        assert len(result.blocked_elements) == 1
        assert len(result.violations) == 1
        assert result.passed_elements[0].element_type == "clinical_symptom"
        assert result.blocked_elements[0].element_type == "moko_kauae_image"

    def test_empty_elements(self, bridge: AkuOkuBridge):
        """Empty element list returns empty result."""
        result = bridge.evaluate([], ConsentContext())
        assert len(result.passed_elements) == 0
        assert len(result.blocked_elements) == 0
        assert len(result.violations) == 0


# ---------------------------------------------------------------------------
# Non-blocking behavior
# ---------------------------------------------------------------------------


class TestNonBlocking:
    """Bridge must not raise on downstream failures."""

    def test_persistence_failure_does_not_block(
        self,
        classifier: MagicMock,
        authority_gate: MagicMock,
        violation_writer: MagicMock,
    ):
        """Supabase write failure must not raise — logged and swallowed."""
        bad_persistence = MagicMock()
        bad_persistence.write_classification.side_effect = Exception("db unreachable")
        bad_persistence.write_authority_decision.side_effect = Exception("db unreachable")

        bridge = AkuOkuBridge(
            classifier=classifier,
            authority_gate=authority_gate,
            violation_writer=violation_writer,
            persistence=bad_persistence,
        )
        elements = [DataElementInput(element_type="clinical_symptom")]

        # Must not raise
        result = bridge.evaluate(elements, ConsentContext(individual_consent=True))
        assert len(result.passed_elements) == 1

    def test_violation_writer_failure_does_not_block(
        self,
        classifier: MagicMock,
        authority_gate: MagicMock,
    ):
        """Violation writer failure must not raise."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        classifier.classify_element.side_effect = None
        classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="fail_test", primary_category=AkuOkuCategory.AMBIGUOUS,
            secondary_categories=(), confidence=0.3,
            classification_basis="Low", requires_split_handling=False,
            requires_collective_authority=False, classified_at=now,
        )

        bad_writer = MagicMock()
        bad_writer.write.side_effect = Exception("writer unreachable")

        bridge = AkuOkuBridge(
            classifier=classifier,
            authority_gate=authority_gate,
            violation_writer=bad_writer,
        )
        elements = [DataElementInput(element_type="clinical_note")]

        # Must not raise
        result = bridge.evaluate(elements, ConsentContext(individual_consent=True))
        assert len(result.blocked_elements) == 1

    def test_bridge_no_persistence(
        self, classifier: MagicMock, authority_gate: MagicMock, violation_writer: MagicMock
    ):
        """Bridge works without Supabase persistence adapter."""
        bridge = AkuOkuBridge(
            classifier=classifier,
            authority_gate=authority_gate,
            violation_writer=violation_writer,
            persistence=None,  # No persistence
        )
        elements = [DataElementInput(element_type="clinical_symptom")]
        result = bridge.evaluate(elements, ConsentContext(individual_consent=True))
        assert len(result.passed_elements) == 1
        assert len(result.violations) == 0

    def test_split_directive_failure_non_blocking(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """Split directive persist failure logs, does not raise."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        bridge._classifier.classify_element.side_effect = None
        bridge._classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="split_fail", primary_category=AkuOkuCategory.A,
            secondary_categories=(AkuOkuCategory.O,), confidence=0.85,
            classification_basis="Split", requires_split_handling=True,
            requires_collective_authority=True, classified_at=now,
        )
        bridge._authority_gate.validate_authority.return_value = _authority_result(
            passed=True, category="a", collective=True,
        )
        bridge._persistence.write_split_directive.side_effect = Exception("persist fail")

        elements = [DataElementInput(
            element_type="face_photo",
            metadata={"content_keywords": ["moko_kauae"]},
        )]
        result = bridge.evaluate(elements, consent_all)
        assert len(result.passed_elements) == 1


# ---------------------------------------------------------------------------
# Tenant context passthrough
# ---------------------------------------------------------------------------


class TestTenantContext:
    """Tenant context flows through to persistence metadata."""

    def test_tenant_context_in_metadata(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """Tenant context passed to persistence metadata."""
        elements = [DataElementInput(element_type="clinical_symptom")]
        bridge.evaluate(elements, consent_all, tenant_context={"tenant_id": "ida-nz"})

        call_kwargs = bridge._persistence.write_classification.call_args
        assert call_kwargs is not None
        _, kwargs = call_kwargs
        assert kwargs.get("metadata") == {"tenant_id": "ida-nz"}


# ---------------------------------------------------------------------------
# DataElementInput auto-ID
# ---------------------------------------------------------------------------


class TestAutoElementId:
    """Auto-generated element IDs."""

    def test_auto_generates_element_id(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """Element ID auto-generated when not provided."""
        elements = [DataElementInput(element_type="clinical_symptom")]
        result = bridge.evaluate(elements, consent_all)

        assert len(result.passed_elements) == 1
        pid = result.passed_elements[0].element_id
        assert pid.startswith("clinical_symptom_")

    def test_uses_provided_element_id(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """Provided element ID is preserved."""
        elements = [DataElementInput(
            element_type="clinical_symptom", element_id="my_custom_id"
        )]
        result = bridge.evaluate(elements, consent_all)

        assert result.passed_elements[0].element_id == "my_custom_id"


# ---------------------------------------------------------------------------
# ConsentContext defaults
# ---------------------------------------------------------------------------


class TestConsentDefaults:
    """ConsentContext default values."""

    def test_default_consent_is_false(
        self, bridge: AkuOkuBridge
    ):
        """Default consent context has no consent granted."""
        bridge._authority_gate.validate_authority.return_value = _authority_result(
            passed=False, category="a", individual=False,
        )
        elements = [DataElementInput(element_type="clinical_symptom")]
        result = bridge.evaluate(elements, ConsentContext())

        assert len(result.blocked_elements) == 1


# ---------------------------------------------------------------------------
# Coverage completeness — edge branches
# ---------------------------------------------------------------------------


class TestCoverageEdges:
    """Coverage edge cases for missing branches."""

    def test_split_directive_no_persistence(
        self, classifier: MagicMock, authority_gate: MagicMock, violation_writer: MagicMock
    ):
        """Split directive with persistence=None hits early return."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        classifier.classify_element.side_effect = None
        classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="nosink", primary_category=AkuOkuCategory.A,
            secondary_categories=(AkuOkuCategory.O,), confidence=0.85,
            classification_basis="Split", requires_split_handling=True,
            requires_collective_authority=True, classified_at=now,
        )
        authority_gate.validate_authority.return_value = _authority_result(
            passed=True, category="a", collective=True,
        )
        bridge = AkuOkuBridge(
            classifier=classifier,
            authority_gate=authority_gate,
            violation_writer=violation_writer,
            persistence=None,
        )
        elements = [DataElementInput(element_type="face_photo")]
        result = bridge.evaluate(elements, ConsentContext(
            individual_consent=True, collective_consent=True,
        ))
        assert len(result.passed_elements) == 1

    def test_trace_persist_failure_non_blocking(
        self, bridge: AkuOkuBridge, consent_all: ConsentContext
    ):
        """Trace persist failure is caught and logged."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        bridge._classifier.classify_element.side_effect = None
        bridge._classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="trace_fail", primary_category=AkuOkuCategory.O,
            secondary_categories=(), confidence=0.95,
            classification_basis="O-category", requires_split_handling=False,
            requires_collective_authority=True, classified_at=now,
        )
        bridge._authority_gate.validate_authority.return_value = _authority_result(
            passed=True, category="o", collective=True,
        )
        bridge._persistence.write_trace_record.side_effect = Exception("trace db down")

        elements = [DataElementInput(element_type="moko_kauae_image")]
        result = bridge.evaluate(elements, consent_all)
        assert len(result.passed_elements) == 1

    def test_build_auth_context_specific_authority_and_type(
        self, bridge: AkuOkuBridge
    ):
        """Consent with specific_authority and o_category_type flows through."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuClassificationResult
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        bridge._classifier.classify_element.side_effect = None
        bridge._classifier.classify_element.return_value = AkuOkuClassificationResult(
            data_element_id="auth_ctx", primary_category=AkuOkuCategory.O,
            secondary_categories=(), confidence=0.95,
            classification_basis="O-category", requires_split_handling=False,
            requires_collective_authority=True, classified_at=now,
        )
        bridge._authority_gate.validate_authority.return_value = _authority_result(
            passed=True, category="o", collective=True,
            body="Te Rarawa",
        )

        consent = ConsentContext(
            individual_consent=True,
            collective_consent=True,
            specific_authority="Te Rarawa",
            o_category_type="moko_kauae",
        )
        elements = [DataElementInput(element_type="moko_kauae_image")]
        result = bridge.evaluate(elements, consent)

        assert len(result.passed_elements) == 1
        # Verify authority_gate received the context with specific fields
        _, kwargs = bridge._authority_gate.validate_authority.call_args
        ctx = kwargs.get("context", {})
        assert ctx.get("collective_consent") is True
        assert ctx.get("specific_authority") == "Te Rarawa"
        assert ctx.get("o_category_type") == "moko_kauae"
