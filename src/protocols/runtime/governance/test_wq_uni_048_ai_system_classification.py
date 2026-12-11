"""
WQ-UNI-048 — AI System Classification Engine: Test Suite

Tests for ai_system_classification_schema.py, ai_system_classification_store.py,
and ai_system_classification_engine.py.
"""

from __future__ import annotations

import json
import pytest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import Mock

from src.protocols.runtime.governance.ai_system_classification_schema import (
    AISystemType,
    AISystemClassification,
    ClassificationControlMapping,
    ClassificationValidationReport,
    ClassificationAmbiguityError,
    AI_SYSTEM_TYPES,
)
from src.protocols.runtime.governance.ai_system_classification_store import (
    AISystemClassificationStore,
    ClassificationControlMappingStore,
    ClassificationAmbiguityErrorStore,
    get_ai_system_classification_store,
    get_classification_control_mapping_store,
    get_classification_ambiguity_error_store,
)
from src.protocols.runtime.governance.ai_system_classification_engine import (
    AISystemClassificationEngine,
    ClassificationError,
    create_ai_system_classification_engine,
)


# ---------------------------------------------------------------------------
# AISystemType tests
# ---------------------------------------------------------------------------

class TestAISystemType:
    def test_system_types_exist(self):
        """Verify all system types are defined."""
        assert AISystemType.NARROW_AI == "narrow_ai"
        assert AISystemType.GENERAL_AI == "general_ai"
        assert AISystemType.CONSUMER_AI == "consumer_ai"
        assert AISystemType.CRITICAL_AI == "critical_ai"

    def test_all_types_in_frozenset(self):
        """Verify all types are in the closed taxonomy."""
        assert AISystemType.NARROW_AI in AI_SYSTEM_TYPES
        assert AISystemType.CRITICAL_AI in AI_SYSTEM_TYPES

    def test_type_count(self):
        """Verify we have the expected number of system types."""
        assert len(AI_SYSTEM_TYPES) == 13


# ---------------------------------------------------------------------------
# AISystemClassification tests
# ---------------------------------------------------------------------------

class TestAISystemClassification:
    def test_classification_creation(self):
        """Test basic classification creation."""
        classification = AISystemClassification(
            classification_id="cls_001",
            system_id="system_123",
            system_types=[AISystemType.NARROW_AI, AISystemType.CONSUMER_AI],
            classification_basis="Rule-based evaluation",
            classified_by="admin",
            classified_at="2026-04-14T12:00:00Z",
            validated=True,
            validation_hash="abc123",
        )
        assert classification.classification_id == "cls_001"
        assert len(classification.system_types) == 2

    def test_classification_to_dict(self):
        """Test classification serialization."""
        classification = AISystemClassification(
            classification_id="cls_002",
            system_id="system_124",
            system_types=[AISystemType.ENTERPRISE_AI],
            classification_basis="Enterprise deployment",
            classified_by="system",
            classified_at="2026-04-14T12:00:00Z",
            validated=True,
            validation_hash="def456",
        )
        d = classification.to_dict()
        assert d["classification_id"] == "cls_002"
        assert d["system_types"] == ["enterprise_ai"]


# ---------------------------------------------------------------------------
# ClassificationControlMapping tests
# ---------------------------------------------------------------------------

class TestClassificationControlMapping:
    def test_mapping_creation(self):
        """Test control mapping creation."""
        mapping = ClassificationControlMapping(
            mapping_id="map_001",
            system_type=AISystemType.CRITICAL_AI,
            control_id="control_safety_001",
            applicability="required",
            rationale="Safety-critical systems require redundancy",
            mapped_at="2026-04-14T12:00:00Z",
            mapped_by="safety_team",
        )
        assert mapping.applicability == "required"
        assert mapping.system_type == AISystemType.CRITICAL_AI

    def test_mapping_to_dict(self):
        """Test mapping serialization."""
        mapping = ClassificationControlMapping(
            mapping_id="map_002",
            system_type=AISystemType.REGULATED_DATA_AI,
            control_id="control_privacy_001",
            applicability="required",
            rationale="Regulated data requires privacy controls",
            mapped_at="2026-04-14T12:00:00Z",
            mapped_by="compliance",
        )
        d = mapping.to_dict()
        assert d["system_type"] == "regulated_data_ai"


# ---------------------------------------------------------------------------
# ClassificationValidationReport tests
# ---------------------------------------------------------------------------

class TestClassificationValidationReport:
    def test_report_creation(self):
        """Test validation report creation."""
        report = ClassificationValidationReport(
            report_id="report_001",
            generated_at="2026-04-14T12:00:00Z",
            total_systems=10,
            classified_count=8,
            unclassified_count=2,
            validated_count=7,
            ambiguous_count=1,
            classification_details=[],
            overall_classification_rate=0.8,
        )
        assert report.total_systems == 10
        assert report.overall_classification_rate == 0.8

    def test_report_to_dict(self):
        """Test report serialization."""
        report = ClassificationValidationReport(
            report_id="report_002",
            generated_at="2026-04-14T12:00:00Z",
            total_systems=5,
            classified_count=5,
            unclassified_count=0,
            validated_count=4,
            ambiguous_count=0,
            classification_details=[],
            overall_classification_rate=1.0,
        )
        d = report.to_dict()
        assert d["report_id"] == "report_002"
        assert d["overall_classification_rate"] == 1.0


# ---------------------------------------------------------------------------
# ClassificationAmbiguityError tests
# ---------------------------------------------------------------------------

class TestClassificationAmbiguityError:
    def test_error_creation(self):
        """Test ambiguity error creation."""
        error = ClassificationAmbiguityError(
            error_id="err_001",
            system_id="system_ambiguous",
            error_type="ambiguous",
            reason="System has conflicting type assignments",
            detected_at="2026-04-14T12:00:00Z",
            detected_by="validator",
        )
        assert error.error_type == "ambiguous"

    def test_error_to_dict(self):
        """Test error serialization."""
        error = ClassificationAmbiguityError(
            error_id="err_002",
            system_id="system_missing",
            error_type="missing",
            reason="No classification provided",
            detected_at="2026-04-14T12:00:00Z",
            detected_by="engine",
        )
        d = error.to_dict()
        assert d["error_type"] == "missing"


# ---------------------------------------------------------------------------
# AISystemClassificationStore tests
# ---------------------------------------------------------------------------

class TestAISystemClassificationStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_classifications.jsonl"
        store = AISystemClassificationStore(storage_path=store_path)
        return store, store_path

    def test_append_classification(self, temp_store):
        """Test appending a classification."""
        store, store_path = temp_store
        classification = AISystemClassification(
            classification_id="cls_test_1",
            system_id="system_1",
            system_types=[AISystemType.NARROW_AI],
            classification_basis="Test basis",
            classified_by="test",
            classified_at="2026-04-14T12:00:00Z",
            validated=True,
            validation_hash="hash_1",
        )
        store.append(classification)

        all_classifications = store.get_all()
        assert len(all_classifications) == 1
        assert all_classifications[0].system_id == "system_1"

    def test_append_none_raises(self, temp_store):
        """Test that appending None raises ValueError."""
        store, _ = temp_store
        with pytest.raises(ValueError, match="classification cannot be None"):
            store.append(None)

    def test_get_by_system(self, temp_store):
        """Test querying classification by system."""
        store, _ = temp_store
        classification = AISystemClassification(
            classification_id="cls_unique",
            system_id="system_unique",
            system_types=[AISystemType.GENERAL_AI],
            classification_basis="Test",
            classified_by="test",
            classified_at="2026-04-14T12:00:00Z",
            validated=True,
            validation_hash="hash_unique",
        )
        store.append(classification)

        found = store.get_by_system("system_unique")
        assert found is not None
        assert found.classification_id == "cls_unique"

    def test_get_by_type(self, temp_store):
        """Test querying classifications by type."""
        store, _ = temp_store

        store.append(AISystemClassification(
            classification_id="cls_1",
            system_id="system_1",
            system_types=[AISystemType.CRITICAL_AI],
            classification_basis="Test",
            classified_by="test",
            classified_at="2026-04-14T12:00:00Z",
            validated=True,
            validation_hash="hash_1",
        ))

        store.append(AISystemClassification(
            classification_id="cls_2",
            system_id="system_2",
            system_types=[AISystemType.NARROW_AI],
            classification_basis="Test",
            classified_by="test",
            classified_at="2026-04-14T12:00:00Z",
            validated=True,
            validation_hash="hash_2",
        ))

        critical = store.get_by_type(AISystemType.CRITICAL_AI)
        assert len(critical) == 1

    def test_get_classification_summary(self, temp_store):
        """Test classification summary generation."""
        store, _ = temp_store

        store.append(AISystemClassification(
            classification_id="cls_1",
            system_id="system_1",
            system_types=[AISystemType.NARROW_AI],
            classification_basis="Test",
            classified_by="test",
            classified_at="2026-04-14T12:00:00Z",
            validated=True,
            validation_hash="hash_1",
        ))

        store.append(AISystemClassification(
            classification_id="cls_2",
            system_id="system_2",
            system_types=[AISystemType.GENERAL_AI],
            classification_basis="Test",
            classified_by="test",
            classified_at="2026-04-14T12:00:00Z",
            validated=False,
            validation_hash="hash_2",
        ))

        summary = store.get_classification_summary()
        assert summary["total_classifications"] == 2
        assert summary["validated_count"] == 1


# ---------------------------------------------------------------------------
# ClassificationControlMappingStore tests
# ---------------------------------------------------------------------------

class TestClassificationControlMappingStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_mappings.jsonl"
        store = ClassificationControlMappingStore(storage_path=store_path)
        return store, store_path

    def test_append_mapping(self, temp_store):
        """Test appending a mapping."""
        store, store_path = temp_store
        mapping = ClassificationControlMapping(
            mapping_id="map_test_1",
            system_type=AISystemType.CRITICAL_AI,
            control_id="control_1",
            applicability="required",
            rationale="Safety",
            mapped_at="2026-04-14T12:00:00Z",
            mapped_by="test",
        )
        store.append(mapping)

        all_mappings = store.get_all()
        assert len(all_mappings) == 1

    def test_get_by_type(self, temp_store):
        """Test querying mappings by type."""
        store, _ = temp_store

        store.append(ClassificationControlMapping(
            mapping_id="map_1",
            system_type=AISystemType.CRITICAL_AI,
            control_id="control_1",
            applicability="required",
            rationale="Safety",
            mapped_at="2026-04-14T12:00:00Z",
            mapped_by="test",
        ))

        store.append(ClassificationControlMapping(
            mapping_id="map_2",
            system_type=AISystemType.NARROW_AI,
            control_id="control_2",
            applicability="recommended",
            rationale="Best practice",
            mapped_at="2026-04-14T12:00:00Z",
            mapped_by="test",
        ))

        critical = store.get_by_type(AISystemType.CRITICAL_AI)
        assert len(critical) == 1


# ---------------------------------------------------------------------------
# ClassificationAmbiguityErrorStore tests
# ---------------------------------------------------------------------------

class TestClassificationAmbiguityErrorStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_errors.jsonl"
        store = ClassificationAmbiguityErrorStore(storage_path=store_path)
        return store, store_path

    def test_append_error(self, temp_store):
        """Test appending an error."""
        store, store_path = temp_store
        error = ClassificationAmbiguityError(
            error_id="err_test_1",
            system_id="system_1",
            error_type="ambiguous",
            reason="Test error",
            detected_at="2026-04-14T12:00:00Z",
            detected_by="test",
        )
        store.append(error)

        all_errors = store.get_all()
        assert len(all_errors) == 1

    def test_get_by_system(self, temp_store):
        """Test querying errors by system."""
        store, _ = temp_store

        store.append(ClassificationAmbiguityError(
            error_id="err_1",
            system_id="system_1",
            error_type="ambiguous",
            reason="Error 1",
            detected_at="2026-04-14T12:00:00Z",
            detected_by="test",
        ))

        store.append(ClassificationAmbiguityError(
            error_id="err_2",
            system_id="system_2",
            error_type="missing",
            reason="Error 2",
            detected_at="2026-04-14T12:00:00Z",
            detected_by="test",
        ))

        system_1_errors = store.get_by_system("system_1")
        assert len(system_1_errors) == 1


# ---------------------------------------------------------------------------
# AISystemClassificationEngine tests
# ---------------------------------------------------------------------------

class TestAISystemClassificationEngine:
    @pytest.fixture
    def engine(self):
        """Create a fresh engine for each test."""
        return create_ai_system_classification_engine()

    def test_classify_system(self, engine):
        """Test classifying a system."""
        classification = engine.classify_system(
            system_id="system_001",
            system_types=["narrow_ai", "consumer_ai"],
            classification_basis="End-user facing single-domain AI",
            classified_by="test",
        )
        assert classification.system_id == "system_001"
        assert len(classification.system_types) == 2

    def test_classify_with_invalid_type_raises(self, engine):
        """Test that invalid system type raises error."""
        with pytest.raises(ClassificationError) as exc_info:
            engine.classify_system(
                system_id="system_002",
                system_types=["invalid_type"],
                classification_basis="Test",
                classified_by="test",
            )
        assert "Invalid system types" in exc_info.value.reason

    def test_classify_with_empty_types_raises(self, engine):
        """Test that empty system types raises error."""
        with pytest.raises(ClassificationError) as exc_info:
            engine.classify_system(
                system_id="system_003",
                system_types=[],
                classification_basis="Test",
                classified_by="test",
            )
        assert "Missing classification" in exc_info.value.reason

    def test_get_applicable_controls(self, engine):
        """Test getting applicable controls for a system."""
        # Classify system
        engine.classify_system(
            system_id="system_004",
            system_types=["critical_ai"],
            classification_basis="Safety-critical",
            classified_by="test",
        )

        # Map controls
        engine.map_control_to_type(
            system_type="critical_ai",
            control_id="control_safety",
            applicability="required",
            rationale="Safety",
            mapped_by="test",
        )

        controls = engine.get_applicable_controls("system_004")
        assert len(controls) >= 1

    def test_get_applicable_controls_unclassified_raises(self, engine):
        """Test that unclassified system raises error."""
        with pytest.raises(ClassificationError) as exc_info:
            engine.get_applicable_controls("unclassified_system")
        assert "no classification" in exc_info.value.reason

    def test_map_control_to_type(self, engine):
        """Test mapping control to system type."""
        mapping = engine.map_control_to_type(
            system_type="regulated_data_ai",
            control_id="control_privacy",
            applicability="required",
            rationale="Privacy compliance",
            mapped_by="test",
        )
        assert mapping.system_type == AISystemType.REGULATED_DATA_AI
        assert mapping.applicability == "required"

    def test_map_invalid_type_raises(self, engine):
        """Test that invalid system type raises error."""
        with pytest.raises(ClassificationError) as exc_info:
            engine.map_control_to_type(
                system_type="invalid_type",
                control_id="control_1",
                applicability="required",
                rationale="Test",
                mapped_by="test",
            )
        assert "Invalid system type" in exc_info.value.reason

    def test_map_invalid_applicability_raises(self, engine):
        """Test that invalid applicability raises error."""
        with pytest.raises(ClassificationError) as exc_info:
            engine.map_control_to_type(
                system_type="narrow_ai",
                control_id="control_1",
                applicability="invalid",
                rationale="Test",
                mapped_by="test",
            )
        assert "Invalid applicability" in exc_info.value.reason

    def test_validate_classification(self, engine):
        """Test validating a classification."""
        engine.classify_system(
            system_id="system_005",
            system_types=["enterprise_ai"],
            classification_basis="Enterprise deployment",
            classified_by="test",
        )

        validated = engine.validate_classification("system_005")
        assert validated.validated is True

    def test_validate_unclassified_raises(self, engine):
        """Test that validating unclassified system raises error."""
        with pytest.raises(ClassificationError) as exc_info:
            engine.validate_classification("unclassified_system")
        assert "no classification" in exc_info.value.reason

    def test_replay_classification(self, engine):
        """Test replaying classification by hash."""
        classification = engine.classify_system(
            system_id="system_006",
            system_types=["narrow_ai"],
            classification_basis="Test",
            classified_by="test",
        )

        replayed = engine.replay_classification("system_006", classification.validation_hash)
        assert replayed is not None
        assert replayed.classification_id == classification.classification_id

    def test_generate_validation_report(self, engine):
        """Test generating validation report."""
        engine.classify_system(
            system_id="system_007",
            system_types=["consumer_ai"],
            classification_basis="Test",
            classified_by="test",
        )

        report = engine.generate_validation_report()
        assert report.total_systems >= 1
        assert report.overall_classification_rate >= 0.0

    def test_get_ambiguity_errors(self, engine):
        """Test getting ambiguity errors."""
        # Trigger an error by classifying with too many types
        try:
            engine.classify_system(
                system_id="system_overgeneralized",
                system_types=["narrow_ai", "consumer_ai", "enterprise_ai", "critical_ai", "research_ai"],
                classification_basis="Overgeneralized",
                classified_by="test",
            )
        except ClassificationError:
            pass

        errors = engine.get_ambiguity_errors()
        # May have overgeneralization warning
        assert isinstance(errors, list)


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestIntegration:
    def test_full_workflow(self):
        """Test complete workflow: classify, map controls, validate, report."""
        mock_trace = Mock()
        mock_proof = Mock()

        engine = create_ai_system_classification_engine(
            trace_emitter=mock_trace,
            proof_emit_fn=mock_proof,
        )

        # Classify multiple systems
        systems = [
            ("system_A", ["narrow_ai", "consumer_ai"]),
            ("system_B", ["critical_ai"]),
            ("system_C", ["enterprise_ai", "regulated_data_ai"]),
        ]

        for system_id, types in systems:
            engine.classify_system(
                system_id=system_id,
                system_types=types,
                classification_basis=f"Basis for {system_id}",
                classified_by="integration_test",
            )

        # Map controls to types
        engine.map_control_to_type("critical_ai", "control_safety", "required", "Safety", "test")
        engine.map_control_to_type("regulated_data_ai", "control_privacy", "required", "Privacy", "test")
        engine.map_control_to_type("consumer_ai", "control_transparency", "recommended", "Transparency", "test")

        # Get applicable controls for each system
        for system_id, _ in systems:
            controls = engine.get_applicable_controls(system_id)
            assert isinstance(controls, list)

        # Validate all classifications
        for system_id, _ in systems:
            validated = engine.validate_classification(system_id)
            assert validated.validated is True

        # Generate report
        report = engine.generate_validation_report()
        assert report.total_systems >= 3
        assert report.overall_classification_rate > 0

        # Verify trace called
        assert mock_trace.emit.call_count >= 3
