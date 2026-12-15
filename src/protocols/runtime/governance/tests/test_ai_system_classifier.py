"""
WQ-UNI-048 — AI System Classification Engine: Test Suite

Tests for schema, store, and service layers.

Admissibility criteria validated:
    - Deterministic: Same inputs produce same classifications
    - Explicit: No implicit or inferred classifications
    - Failure on missing: Missing data raises errors
    - Control applicability: Classification drives correct controls
"""

from __future__ import annotations

import pytest
from unittest.mock import Mock
from datetime import datetime, timezone

from src.protocols.runtime.governance.ai_system_schema import (
    AISystemType,
    RiskTier,
    AISystemClassification,
    ClassificationResult,
    ClassificationSummary,
    AI_SYSTEM_TYPES,
    RISK_TIERS,
)
from src.protocols.runtime.governance.ai_system_store import (
    AISystemClassificationStore,
    get_ai_classification_store,
)
from src.protocols.runtime.governance.ai_system_classifier import (
    AISystemClassifier,
    ClassificationError,
    ClassificationMissingDataError,
    ClassificationAmbiguousError,
)


# ---------------------------------------------------------------------------
# Schema Tests
# ---------------------------------------------------------------------------

class TestAISystemType:
    """Test closed taxonomy enum."""

    def test_all_system_types_defined(self):
        """All AI system types are present in closed taxonomy."""
        expected_types = {
            "diagnostic", "treatment", "monitoring",
            "operational", "billing", "workflow",
            "patient_engagement", "triage",
            "research", "quality_improvement", "infrastructure",
        }
        actual_types = {t.value for t in AI_SYSTEM_TYPES}
        assert expected_types == actual_types

    def test_enum_values_are_strings(self):
        """All enum values are strings for JSON serialization."""
        for system_type in AI_SYSTEM_TYPES:
            assert isinstance(system_type.value, str)

    def test_frozen_set_is_immutable(self):
        """AI_SYSTEM_TYPES is immutable."""
        with pytest.raises(AttributeError):
            AI_SYSTEM_TYPES.add("new_type")  # type: ignore


class TestRiskTier:
    """Test risk tier enum."""

    def test_all_risk_tiers_defined(self):
        """All risk tiers are present."""
        expected_tiers = {"high", "medium", "low"}
        actual_tiers = {t.value for t in RISK_TIERS}
        assert expected_tiers == actual_tiers

    def test_frozen_set_is_immutable(self):
        """RISK_TIERS is immutable."""
        with pytest.raises(AttributeError):
            RISK_TIERS.add("critical")  # type: ignore


class TestAISystemClassification:
    """Test immutable classification record."""

    def test_creation_with_required_fields(self):
        """Classification can be created with required fields."""
        classification = AISystemClassification(
            classification_id="cls_001",
            system_id="sys_001",
            system_type=AISystemType.DIAGNOSTIC,
            risk_tier=RiskTier.HIGH,
            applicable_controls=["CTRL-001", "CTRL-H001"],
            classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        assert classification.classification_id == "cls_001"
        assert classification.system_type == AISystemType.DIAGNOSTIC
        assert classification.risk_tier == RiskTier.HIGH

    def test_immutability(self):
        """Classification is frozen — cannot modify after creation."""
        classification = AISystemClassification(
            classification_id="cls_001",
            system_id="sys_001",
            system_type=AISystemType.DIAGNOSTIC,
            risk_tier=RiskTier.HIGH,
            applicable_controls=["CTRL-001"],
            classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        with pytest.raises(Exception):  # dataclass.FrozenInstanceError
            classification.system_id = "sys_002"  # type: ignore

    def test_to_dict_serializes_correctly(self):
        """to_dict() returns JSON-safe dict."""
        classification = AISystemClassification(
            classification_id="cls_001",
            system_id="sys_001",
            system_type=AISystemType.TREATMENT,
            risk_tier=RiskTier.MEDIUM,
            applicable_controls=["CTRL-001", "CTRL-M001"],
            classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
            temporal_validity="2026-04-14/2026-12-31",
        )
        d = classification.to_dict()
        assert d["classification_id"] == "cls_001"
        assert d["system_type"] == "treatment"  # Enum value serialized
        assert d["risk_tier"] == "medium"
        assert d["applicable_controls"] == ["CTRL-001", "CTRL-M001"]
        assert d["temporal_validity"] == "2026-04-14/2026-12-31"

    def test_optional_fields_default(self):
        """Optional fields have correct defaults."""
        classification = AISystemClassification(
            classification_id="cls_001",
            system_id="sys_001",
            system_type=AISystemType.OPERATIONAL,
            risk_tier=RiskTier.LOW,
            applicable_controls=["CTRL-001"],
            classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        assert classification.temporal_validity is None
        assert classification.classification_basis is None


class TestClassificationResult:
    """Test classification result envelope."""

    def test_success_result(self):
        """Success result contains classification."""
        classification = AISystemClassification(
            classification_id="cls_001",
            system_id="sys_001",
            system_type=AISystemType.DIAGNOSTIC,
            risk_tier=RiskTier.HIGH,
            applicable_controls=["CTRL-001"],
            classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        result = ClassificationResult(
            classification=classification,
            validation_errors=[],
            deterministic_hash="abc123",
            classification_status="success",
        )
        assert result.classification is not None
        assert result.classification_status == "success"
        assert len(result.validation_errors) == 0

    def test_failure_result(self):
        """Failure result contains errors."""
        result = ClassificationResult(
            classification=None,
            validation_errors=["system_id is required", "context is required"],
            deterministic_hash="",
            classification_status="failure",
        )
        assert result.classification is None
        assert len(result.validation_errors) == 2
        assert result.classification_status == "failure"

    def test_to_dict_handles_none_classification(self):
        """to_dict() handles None classification."""
        result = ClassificationResult(
            classification=None,
            validation_errors=["error"],
            deterministic_hash="",
            classification_status="failure",
        )
        d = result.to_dict()
        assert d["classification"] is None
        assert d["validation_errors"] == ["error"]


# ---------------------------------------------------------------------------
# Store Tests
# ---------------------------------------------------------------------------

class TestAISystemClassificationStore:
    """Test append-only classification store."""

    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create store with temp path."""
        store_path = tmp_path / "ai_classifications.jsonl"
        store = AISystemClassificationStore(storage_path=store_path)
        return store, store_path

    def test_append(self, temp_store):
        """Classification can be appended."""
        store, path = temp_store
        classification = AISystemClassification(
            classification_id="cls_001",
            system_id="sys_001",
            system_type=AISystemType.DIAGNOSTIC,
            risk_tier=RiskTier.HIGH,
            applicable_controls=["CTRL-001"],
            classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        store.append(classification)
        assert len(store.get_all()) == 1

    def test_get_by_system_id(self, temp_store):
        """Lookup by system_id works."""
        store, path = temp_store
        c1 = AISystemClassification(
            classification_id="cls_001", system_id="sys_001",
            system_type=AISystemType.DIAGNOSTIC, risk_tier=RiskTier.HIGH,
            applicable_controls=["CTRL-001"], classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        c2 = AISystemClassification(
            classification_id="cls_002", system_id="sys_001",
            system_type=AISystemType.TREATMENT, risk_tier=RiskTier.HIGH,
            applicable_controls=["CTRL-001"], classified_at="2026-04-15T00:00:00Z",
            classified_by="actor_001",
        )
        store.append(c1)
        store.append(c2)

        results = store.get_by_system_id("sys_001")
        assert len(results) == 2

    def test_get_by_type(self, temp_store):
        """Lookup by system type works."""
        store, path = temp_store
        c1 = AISystemClassification(
            classification_id="cls_001", system_id="sys_001",
            system_type=AISystemType.DIAGNOSTIC, risk_tier=RiskTier.HIGH,
            applicable_controls=["CTRL-001"], classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        c2 = AISystemClassification(
            classification_id="cls_002", system_id="sys_002",
            system_type=AISystemType.OPERATIONAL, risk_tier=RiskTier.LOW,
            applicable_controls=["CTRL-001"], classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        store.append(c1)
        store.append(c2)

        diagnostic = store.get_by_type(AISystemType.DIAGNOSTIC)
        assert len(diagnostic) == 1
        assert diagnostic[0].system_type == AISystemType.DIAGNOSTIC

    def test_get_by_risk_tier(self, temp_store):
        """Lookup by risk tier works."""
        store, path = temp_store
        c1 = AISystemClassification(
            classification_id="cls_001", system_id="sys_001",
            system_type=AISystemType.DIAGNOSTIC, risk_tier=RiskTier.HIGH,
            applicable_controls=["CTRL-001"], classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        c2 = AISystemClassification(
            classification_id="cls_002", system_id="sys_002",
            system_type=AISystemType.OPERATIONAL, risk_tier=RiskTier.LOW,
            applicable_controls=["CTRL-001"], classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        store.append(c1)
        store.append(c2)

        high_risk = store.get_by_risk_tier(RiskTier.HIGH)
        assert len(high_risk) == 1
        assert high_risk[0].risk_tier == RiskTier.HIGH

    def test_get_latest_for_system(self, temp_store):
        """Returns most recent classification for system."""
        store, path = temp_store
        c1 = AISystemClassification(
            classification_id="cls_001", system_id="sys_001",
            system_type=AISystemType.DIAGNOSTIC, risk_tier=RiskTier.HIGH,
            applicable_controls=["CTRL-001"], classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        c2 = AISystemClassification(
            classification_id="cls_002", system_id="sys_001",
            system_type=AISystemType.TREATMENT, risk_tier=RiskTier.HIGH,
            applicable_controls=["CTRL-001"], classified_at="2026-04-15T00:00:00Z",
            classified_by="actor_001",
        )
        store.append(c1)
        store.append(c2)

        latest = store.get_latest_for_system("sys_001")
        assert latest is not None
        assert latest.classification_id == "cls_002"

    def test_append_none_raises(self, temp_store):
        """Appending None raises ValueError."""
        store, path = temp_store
        with pytest.raises(ValueError, match="cannot be None"):
            store.append(None)  # type: ignore

    def test_coverage_summary(self, temp_store):
        """Coverage summary returns correct statistics."""
        store, path = temp_store
        c1 = AISystemClassification(
            classification_id="cls_001", system_id="sys_001",
            system_type=AISystemType.DIAGNOSTIC, risk_tier=RiskTier.HIGH,
            applicable_controls=["CTRL-001"], classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        c2 = AISystemClassification(
            classification_id="cls_002", system_id="sys_002",
            system_type=AISystemType.DIAGNOSTIC, risk_tier=RiskTier.MEDIUM,
            applicable_controls=["CTRL-001"], classified_at="2026-04-14T00:00:00Z",
            classified_by="actor_001",
        )
        store.append(c1)
        store.append(c2)

        summary = store.get_coverage_summary()
        assert summary["total_systems"] == 2
        assert summary["type_distribution"]["diagnostic"] == 2
        assert summary["risk_distribution"]["high"] == 1
        assert summary["risk_distribution"]["medium"] == 1


# ---------------------------------------------------------------------------
# Service Tests
# ---------------------------------------------------------------------------

class TestAISystemClassifier:
    """Test classification service."""

    @pytest.fixture
    def classifier(self, tmp_path):
        """Create classifier with temp store and mock trace emitter."""
        store_path = tmp_path / "ai_classifications.jsonl"
        store = AISystemClassificationStore(storage_path=store_path)
        mock_trace = Mock()
        return AISystemClassifier(store=store, trace_emitter=mock_trace), mock_trace, store

    def test_classify_diagnostic_system(self, classifier):
        """Clinical diagnostic systems classified correctly."""
        cls, mock_trace, store = classifier
        result = cls.classify(
            system_id="sys_001",
            system_capabilities={
                "capabilities": ["diagnosis", "clinical_decision_support"],
            },
            context={
                "deployment": {"clinical": True},
                "handles_phi": True,
            },
            classified_by="actor_001",
        )
        assert result.classification_status == "success"
        assert result.classification is not None
        assert result.classification.system_type == AISystemType.DIAGNOSTIC
        assert result.classification.risk_tier == RiskTier.HIGH

    def test_classify_treatment_system(self, classifier):
        """Treatment recommendation systems classified correctly."""
        cls, mock_trace, store = classifier
        result = cls.classify(
            system_id="sys_002",
            system_capabilities={
                "capabilities": ["treatment_recommendation", "therapy_planning"],
            },
            context={
                "deployment": {"clinical": True},
                "handles_phi": True,
            },
            classified_by="actor_001",
        )
        assert result.classification_status == "success"
        assert result.classification is not None
        assert result.classification.system_type == AISystemType.TREATMENT
        assert result.classification.risk_tier == RiskTier.HIGH

    def test_classify_billing_system(self, classifier):
        """Billing systems classified as MEDIUM risk."""
        cls, mock_trace, store = classifier
        result = cls.classify(
            system_id="sys_003",
            system_capabilities={
                "capabilities": ["billing", "coding"],
            },
            context={
                "deployment": {"clinical": False},
                "handles_phi": True,
            },
            classified_by="actor_001",
        )
        assert result.classification_status == "success"
        assert result.classification is not None
        assert result.classification.system_type == AISystemType.BILLING
        assert result.classification.risk_tier == RiskTier.MEDIUM

    def test_classify_infrastructure_system(self, classifier):
        """Infrastructure systems classified as LOW risk."""
        cls, mock_trace, store = classifier
        result = cls.classify(
            system_id="sys_004",
            system_capabilities={
                "capabilities": ["infrastructure", "it_operations"],
            },
            context={
                "deployment": {"clinical": False},
                "handles_phi": False,
            },
            classified_by="actor_001",
        )
        assert result.classification_status == "success"
        assert result.classification is not None
        assert result.classification.system_type == AISystemType.INFRASTRUCTURE
        assert result.classification.risk_tier == RiskTier.LOW

    def test_missing_system_id_returns_failure(self, classifier):
        """Missing system_id returns failure result."""
        cls, mock_trace, store = classifier
        result = cls.classify(
            system_id="",
            system_capabilities={"capabilities": ["diagnosis"]},
            context={"deployment": {"clinical": True}},
            classified_by="actor_001",
        )
        assert result.classification_status == "failure"
        assert len(result.validation_errors) > 0
        assert "system_id is required" in result.validation_errors

    def test_missing_capabilities_returns_failure(self, classifier):
        """Missing capabilities returns failure result."""
        cls, mock_trace, store = classifier
        result = cls.classify(
            system_id="sys_001",
            system_capabilities={},
            context={"deployment": {"clinical": True}},
            classified_by="actor_001",
        )
        assert result.classification_status == "failure"
        assert any("system_capabilities" in e for e in result.validation_errors)

    def test_missing_context_returns_failure(self, classifier):
        """Missing context returns failure result."""
        cls, mock_trace, store = classifier
        result = cls.classify(
            system_id="sys_001",
            system_capabilities={"capabilities": ["diagnosis"]},
            context={},
            classified_by="actor_001",
        )
        assert result.classification_status == "failure"
        assert any("context" in e for e in result.validation_errors)

    def test_deterministic_classification(self, classifier):
        """Same inputs produce same classification (determinism)."""
        cls, mock_trace, store = classifier
        r1 = cls.classify(
            system_id="sys_001",
            system_capabilities={"capabilities": ["diagnosis"]},
            context={"deployment": {"clinical": True}},
            classified_by="actor_001",
        )
        r2 = cls.classify(
            system_id="sys_001",
            system_capabilities={"capabilities": ["diagnosis"]},
            context={"deployment": {"clinical": True}},
            classified_by="actor_001",
        )
        assert r1.classification is not None
        assert r2.classification is not None
        assert r1.classification.system_type == r2.classification.system_type
        assert r1.classification.risk_tier == r2.classification.risk_tier
        assert r1.deterministic_hash == r2.deterministic_hash

    def test_trace_emitted_on_classification(self, classifier):
        """Classification emits trace event."""
        cls, mock_trace, store = classifier
        cls.classify(
            system_id="sys_001",
            system_capabilities={"capabilities": ["diagnosis"]},
            context={"deployment": {"clinical": True}},
            classified_by="actor_001",
        )
        assert mock_trace.emit.called
        call_args = mock_trace.emit.call_args
        assert call_args[1]["event_type"] == "ai_system_classified"

    def test_applicable_controls_assigned(self, classifier):
        """Classification includes applicable controls."""
        cls, mock_trace, store = classifier
        result = cls.classify(
            system_id="sys_001",
            system_capabilities={"capabilities": ["diagnosis"]},
            context={"deployment": {"clinical": True}},
            classified_by="actor_001",
        )
        assert result.classification is not None
        assert len(result.classification.applicable_controls) > 0
        assert "CTRL-001" in result.classification.applicable_controls

    def test_ambiguous_classification_raises(self, classifier):
        """System with no matching capabilities raises ambiguity error."""
        cls, mock_trace, store = classifier
        # This should return None from _determine_system_type and raise
        with pytest.raises(ClassificationAmbiguousError):
            cls.classify(
                system_id="sys_unknown",
                system_capabilities={"capabilities": ["unknown_capability"]},
                context={"deployment": {"clinical": False}},
                classified_by="actor_001",
            )


# ---------------------------------------------------------------------------
# Integration Tests
# ---------------------------------------------------------------------------

class TestClassificationWorkflow:
    """Full workflow integration tests."""

    @pytest.fixture
    def classifier(self, tmp_path):
        """Create classifier with temp store."""
        store_path = tmp_path / "ai_classifications.jsonl"
        store = AISystemClassificationStore(storage_path=store_path)
        return AISystemClassifier(store=store, trace_emitter=None)

    def test_full_classification_workflow(self, classifier):
        """Full classification: classify, store, retrieve."""
        # Classify
        result = classifier.classify(
            system_id="sys_integration",
            system_capabilities={
                "capabilities": ["triage", "symptom_checker"],
            },
            context={
                "deployment": {"clinical": True},
                "handles_phi": True,
            },
            classified_by="test_actor",
        )

        # Verify result
        assert result.classification_status == "success"
        assert result.classification is not None
        assert result.classification.system_type == AISystemType.TRIAGE

        # Retrieve from store
        store = classifier._store
        retrieved = store.get_by_system_id("sys_integration")
        assert len(retrieved) == 1
        assert retrieved[0].system_type == AISystemType.TRIAGE

    def test_multiple_systems_summary(self, classifier):
        """Multiple classifications produce correct summary."""
        # Classify multiple systems
        classifier.classify(
            system_id="sys_001",
            system_capabilities={"capabilities": ["diagnosis"]},
            context={"deployment": {"clinical": True}},
            classified_by="test_actor",
        )
        classifier.classify(
            system_id="sys_002",
            system_capabilities={"capabilities": ["billing"]},
            context={"deployment": {"clinical": False}},
            classified_by="test_actor",
        )
        classifier.classify(
            system_id="sys_003",
            system_capabilities={"capabilities": ["infrastructure"]},
            context={"deployment": {"clinical": False}},
            classified_by="test_actor",
        )

        # Get summary
        summary = classifier._store.generate_summary()
        assert summary.total_systems == 3
        assert summary.by_type.get("diagnostic", 0) >= 1
        assert summary.by_risk_tier.get("high", 0) >= 1
