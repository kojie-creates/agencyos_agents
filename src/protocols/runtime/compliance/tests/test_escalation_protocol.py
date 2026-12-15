"""Protocol conformance tests — WQ-UNI-3475 Step 6."""
from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.aku_oku.escalation import (
    AkuOkuClassificationView,
    GovernanceEscalationEngine,
    GovernanceEscalationLevel,
    OperationContext,
)
from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
    AkuOkuClassificationResult,
    AuthorityValidationResult,
)
from src.protocols.runtime.compliance.escalation_protocol import (
    AuthorityResult,
    ClassificationProtocol,
    EscalationResult,
    UnknownDomainError,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_classification(**overrides) -> AkuOkuClassificationResult:
    kw: dict = dict(
        data_element_id="elem-1",
        primary_category=AkuOkuCategory.A,
        secondary_categories=(),
        confidence=0.95,
        classification_basis="test",
        requires_split_handling=False,
        requires_collective_authority=False,
        classified_at="2026-05-20T00:00:00+00:00",
    )
    kw.update(overrides)
    return AkuOkuClassificationResult(**kw)


def _make_authority(**overrides) -> AuthorityValidationResult:
    kw: dict = dict(
        data_element_id="elem-1",
        category=AkuOkuCategory.A,
        individual_consent_granted=True,
        collective_authority_granted=None,
        collective_authority_body=None,
        authority_basis="test",
        validated_at="2026-05-20T00:00:00+00:00",
        passed=True,
    )
    kw.update(overrides)
    return AuthorityValidationResult(**kw)


def _make_op(**overrides) -> OperationContext:
    kw: dict = dict(
        operation_type="clinical_use",
        scope="local",
        purpose="test",
    )
    kw.update(overrides)
    return OperationContext(**kw)


# ---------------------------------------------------------------------------
# AkuOkuClassificationView satisfies ClassificationProtocol
# ---------------------------------------------------------------------------

class TestViewSatisfiesClassificationProtocol:
    def test_data_category(self):
        c = _make_classification(primary_category=AkuOkuCategory.O)
        a = _make_authority(category=AkuOkuCategory.O)
        view = AkuOkuClassificationView(c, a)
        assert view.data_category == "o"

    def test_requires_collective_authority(self):
        c = _make_classification(
            primary_category=AkuOkuCategory.O,
            requires_collective_authority=True,
        )
        a = _make_authority(category=AkuOkuCategory.O)
        view = AkuOkuClassificationView(c, a)
        assert view.requires_collective_authority is True

    def test_authority_passed(self):
        c = _make_classification()
        a = _make_authority(passed=True)
        view = AkuOkuClassificationView(c, a)
        assert view.authority_passed is True

    def test_authority_not_passed(self):
        c = _make_classification()
        a = _make_authority(passed=False, individual_consent_granted=False)
        view = AkuOkuClassificationView(c, a)
        assert view.authority_passed is False

    def test_severity_indicators_minimal(self):
        c = _make_classification(confidence=0.88)
        a = _make_authority()
        view = AkuOkuClassificationView(c, a)
        assert view.severity_indicators["confidence"] == 0.88
        assert "requires_split_handling" not in view.severity_indicators

    def test_severity_indicators_with_split(self):
        c = _make_classification(requires_split_handling=True)
        a = _make_authority()
        view = AkuOkuClassificationView(c, a)
        assert view.severity_indicators["requires_split_handling"] is True

    def test_severity_indicators_with_secondary(self):
        c = _make_classification(
            primary_category=AkuOkuCategory.A,
            secondary_categories=(AkuOkuCategory.O,),
        )
        a = _make_authority()
        view = AkuOkuClassificationView(c, a)
        assert "o" in view.severity_indicators["secondary_categories"]

    def test_domain(self):
        c = _make_classification()
        a = _make_authority()
        view = AkuOkuClassificationView(c, a)
        assert view.domain == "aku_oku"

    def test_data_element_id_property(self):
        c = _make_classification(data_element_id="elem-42")
        a = _make_authority(data_element_id="elem-42")
        view = AkuOkuClassificationView(c, a)
        assert view.data_element_id == "elem-42"

    def test_element_id_property(self):
        c = _make_classification(data_element_id="elem-42")
        a = _make_authority(data_element_id="elem-42")
        view = AkuOkuClassificationView(c, a)
        assert view.element_id == "elem-42"

    def test_conforms_to_classification_protocol(self):
        """Structural conformance: view satisfies ClassificationProtocol."""
        c = _make_classification(primary_category=AkuOkuCategory.O)
        a = _make_authority(category=AkuOkuCategory.O)
        view = AkuOkuClassificationView(c, a)
        # All 5 protocol attributes present
        assert isinstance(view.data_category, str)
        assert isinstance(view.requires_collective_authority, bool)
        assert isinstance(view.authority_passed, bool)
        assert isinstance(view.severity_indicators, dict)
        assert isinstance(view.domain, str)


# ---------------------------------------------------------------------------
# AuthorityValidationResult satisfies AuthorityResult
# ---------------------------------------------------------------------------

class TestAuthorityResultConformance:
    def test_passed_true(self):
        a = _make_authority(passed=True)
        assert a.passed is True

    def test_passed_false(self):
        a = _make_authority(passed=False)
        assert a.passed is False

    def test_conforms_to_authority_result_protocol(self):
        """Structural conformance: AuthorityValidationResult satisfies AuthorityResult."""
        a = _make_authority(passed=True)
        assert isinstance(a.passed, bool)


# ---------------------------------------------------------------------------
# Unknown domain
# ---------------------------------------------------------------------------

class TestUnknownDomain:
    def test_raises_unknown_domain_error(self, engine):
        """Engine raises UnknownDomainError for unregistered domain."""
        c = _make_classification()
        a = _make_authority()
        op = _make_op()
        view = AkuOkuClassificationView(c, a)
        # Override domain to something unregistered
        view = AkuOkuClassificationView(c, a)  # domain is "aku_oku" (registered)
        # Use a mock-like approach: create a view-like object with unknown domain

        class FakeUnknownClassification:
            data_category = "unknown"
            requires_collective_authority = False
            authority_passed = True
            severity_indicators = {}
            domain = "nonexistent_domain"
            data_element_id = "elem-1"

        with pytest.raises(UnknownDomainError) as exc:
            engine.determine_level(FakeUnknownClassification(), a, op)
        assert "nonexistent_domain" in str(exc.value)


# ---------------------------------------------------------------------------
# Custom domain registration + dispatch
# ---------------------------------------------------------------------------

class TestCustomDomainRegistration:
    def test_register_custom_domain(self, engine):
        """Register a custom domain and dispatch through it."""
        def always_green(c, a, op):
            return GovernanceEscalationLevel.GREEN

        engine.register_domain("custom_test", [always_green])

        class FakeCustomClassification:
            data_category = "custom"
            requires_collective_authority = False
            authority_passed = True
            severity_indicators = {}
            domain = "custom_test"
            data_element_id = "elem-custom"

        a = _make_authority()
        op = _make_op()
        r = engine.determine_level(FakeCustomClassification(), a, op)
        assert r.level == GovernanceEscalationLevel.GREEN
        assert r.element_id == "elem-custom"

    def test_register_empty_rules_raises(self, engine):
        with pytest.raises(ValueError, match="at least one"):
            engine.register_domain("empty_domain", [])

    def test_register_overrides_existing(self, engine):
        """Re-registering a domain replaces its rules."""
        def always_black(c, a, op):
            return GovernanceEscalationLevel.BLACK

        engine.register_domain("aku_oku", [always_black])

        c = _make_classification(
            primary_category=AkuOkuCategory.A,
        )
        a = _make_authority(passed=True, individual_consent_granted=True)
        op = _make_op(operation_type="clinical_use", scope="local")
        view = AkuOkuClassificationView(c, a)

        r = engine.determine_level(view, a, op)
        # Normally this would be GREEN (row 12), but we overrode to always BLACK
        assert r.level == GovernanceEscalationLevel.BLACK

    def test_domain_isolation(self, engine):
        """Custom domain rules don't leak into other domains."""
        def always_red(c, a, op):
            return GovernanceEscalationLevel.RED

        engine.register_domain("isolated_domain", [always_red])

        # aku_oku still uses its own rules
        c = _make_classification(
            primary_category=AkuOkuCategory.A,
        )
        a = _make_authority(passed=True, individual_consent_granted=True)
        op = _make_op(operation_type="clinical_use", scope="local")
        view = AkuOkuClassificationView(c, a)

        r = engine.determine_level(view, a, op)
        assert r.level == GovernanceEscalationLevel.GREEN


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def engine() -> GovernanceEscalationEngine:
    return GovernanceEscalationEngine()
