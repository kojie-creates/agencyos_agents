"""
Tests for WQ-UNI-100 — SR 11-7 Model Risk Tiering.

Covers:
  - RiskLevel enum values (high, medium, low, undetermined)
  - ValidationIntensity and MonitoringIntensity enums
  - TierCriteria frozen dataclass immutability
  - ModelRiskTier frozen dataclass immutability
  - TierRequirements frozen dataclass immutability
  - ModelRiskTieringEngine.define_tier_criteria()
  - ModelRiskTieringEngine.define_tier_requirements()
  - ModelRiskTieringEngine.assign_tier()
  - ModelRiskTieringEngine.get_tier_requirements()
  - ModelRiskTieringEngine.list_model_tiers()
  - ModelRiskTieringEngine.get_model_tier()
  - ModelRiskTieringEngine.get_models_by_risk_level()
  - TierStore persistence and lookup methods
  - ISO8601 UTC timestamps on all records
  - Deterministic and reproducible outputs
  - Default tier criteria and requirements helpers
  - Error handling for invalid criteria_id
  - Error handling for risk level mismatch

SR 11-7 Section II Coverage:
  - Risk proportionality principle enforced
  - Validation intensity mapped to tier level
  - Monitoring intensity mapped to tier level
  - Tier assignments traceable and reviewable
"""

from __future__ import annotations

import pytest
import uuid
from datetime import datetime, timezone

from src.protocols.runtime.compliance.sr_11_7.model_risk_tiering import (
    RiskLevel,
    ValidationIntensity,
    MonitoringIntensity,
    TierCriteria,
    ModelRiskTier,
    TierRequirements,
    TierStore,
    ModelRiskTieringEngine,
    create_default_tier_criteria,
    create_default_tier_requirements,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_engine() -> tuple[ModelRiskTieringEngine, TierStore]:
    """Create a fresh engine and store pair."""
    store = TierStore()
    engine = ModelRiskTieringEngine(store)
    return engine, store


def _make_tier_criteria(
    engine: ModelRiskTieringEngine,
    risk_level: RiskLevel = RiskLevel.HIGH,
) -> TierCriteria:
    """Create a tier criteria for testing."""
    return engine.define_tier_criteria(
        risk_level=risk_level,
        impact_threshold="Test impact threshold",
        complexity_level="Test complexity",
        usage_scope="Test scope",
        validation_intensity=ValidationIntensity.RIGOROUS,
        monitoring_intensity=MonitoringIntensity.CONTINUOUS,
        review_frequency="quarterly",
    )


def _make_tier_requirements(
    engine: ModelRiskTieringEngine,
    risk_level: RiskLevel = RiskLevel.HIGH,
) -> TierRequirements:
    """Create tier requirements for testing."""
    return engine.define_tier_requirements(
        risk_level=risk_level,
        validation_requirements=["Validation requirement 1"],
        monitoring_requirements=["Monitoring requirement 1"],
        documentation_requirements=["Documentation requirement 1"],
        review_frequency="quarterly",
        independent_validation=True,
    )


# ---------------------------------------------------------------------------
# RiskLevel enum
# ---------------------------------------------------------------------------

class TestRiskLevelEnum:

    def test_high_value(self) -> None:
        assert RiskLevel.HIGH.value == "high"

    def test_medium_value(self) -> None:
        assert RiskLevel.MEDIUM.value == "medium"

    def test_low_value(self) -> None:
        assert RiskLevel.LOW.value == "low"

    def test_undetermined_value(self) -> None:
        assert RiskLevel.UNDETERMINED.value == "undetermined"

    def test_all_values_are_strings(self) -> None:
        for level in RiskLevel:
            assert isinstance(level.value, str)


# ---------------------------------------------------------------------------
# ValidationIntensity enum
# ---------------------------------------------------------------------------

class TestValidationIntensityEnum:

    def test_rigorous_value(self) -> None:
        assert ValidationIntensity.RIGOROUS.value == "rigorous"

    def test_standard_value(self) -> None:
        assert ValidationIntensity.STANDARD.value == "standard"

    def test_minimal_value(self) -> None:
        assert ValidationIntensity.MINIMAL.value == "minimal"

    def test_pending_value(self) -> None:
        assert ValidationIntensity.PENDING.value == "pending"


# ---------------------------------------------------------------------------
# MonitoringIntensity enum
# ---------------------------------------------------------------------------

class TestMonitoringIntensityEnum:

    def test_continuous_value(self) -> None:
        assert MonitoringIntensity.CONTINUOUS.value == "continuous"

    def test_periodic_value(self) -> None:
        assert MonitoringIntensity.PERIODIC.value == "periodic"

    def test_basic_value(self) -> None:
        assert MonitoringIntensity.BASIC.value == "basic"

    def test_pending_value(self) -> None:
        assert MonitoringIntensity.PENDING.value == "pending"


# ---------------------------------------------------------------------------
# TierCriteria dataclass
# ---------------------------------------------------------------------------

class TestTierCriteria:

    def test_frozen_dataclass_cannot_be_modified(self) -> None:
        """Verify TierCriteria is frozen and cannot be modified."""
        criteria = TierCriteria(
            tier_id="test-id",
            risk_level=RiskLevel.HIGH,
            impact_threshold="Test threshold",
            complexity_level="High",
            usage_scope="Enterprise",
            validation_intensity=ValidationIntensity.RIGOROUS,
            monitoring_intensity=MonitoringIntensity.CONTINUOUS,
            review_frequency="quarterly",
            defined_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises(Exception):  # dataclasses.FrozenInstanceError
            criteria.tier_id = "modified-id"

    def test_to_dict_contains_all_fields(self) -> None:
        criteria = TierCriteria(
            tier_id="test-id",
            risk_level=RiskLevel.HIGH,
            impact_threshold="Test threshold",
            complexity_level="High",
            usage_scope="Enterprise",
            validation_intensity=ValidationIntensity.RIGOROUS,
            monitoring_intensity=MonitoringIntensity.CONTINUOUS,
            review_frequency="quarterly",
            defined_at="2026-04-14T00:00:00+00:00",
        )
        d = criteria.to_dict()
        assert d["tier_id"] == "test-id"
        assert d["risk_level"] == "high"
        assert d["impact_threshold"] == "Test threshold"
        assert d["complexity_level"] == "High"
        assert d["usage_scope"] == "Enterprise"
        assert d["validation_intensity"] == "rigorous"
        assert d["monitoring_intensity"] == "continuous"
        assert d["review_frequency"] == "quarterly"
        assert d["defined_at"] == "2026-04-14T00:00:00+00:00"


# ---------------------------------------------------------------------------
# ModelRiskTier dataclass
# ---------------------------------------------------------------------------

class TestModelRiskTier:

    def test_frozen_dataclass_cannot_be_modified(self) -> None:
        """Verify ModelRiskTier is frozen and cannot be modified."""
        assignment = ModelRiskTier(
            assignment_id="assign-001",
            model_id="model-001",
            model_name="Test Model",
            risk_level=RiskLevel.HIGH,
            criteria_id="criteria-001",
            justification="Test justification",
            assigned_by="tester",
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises(Exception):  # FrozenInstanceError
            assignment.model_id = "modified-id"

    def test_to_dict_contains_all_fields(self) -> None:
        assignment = ModelRiskTier(
            assignment_id="assign-001",
            model_id="model-001",
            model_name="Test Model",
            risk_level=RiskLevel.HIGH,
            criteria_id="criteria-001",
            justification="Test justification",
            assigned_by="tester",
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        d = assignment.to_dict()
        assert d["assignment_id"] == "assign-001"
        assert d["model_id"] == "model-001"
        assert d["model_name"] == "Test Model"
        assert d["risk_level"] == "high"
        assert d["criteria_id"] == "criteria-001"
        assert d["justification"] == "Test justification"
        assert d["assigned_by"] == "tester"
        assert d["recorded_at"] == "2026-04-14T00:00:00+00:00"


# ---------------------------------------------------------------------------
# TierRequirements dataclass
# ---------------------------------------------------------------------------

class TestTierRequirements:

    def test_frozen_dataclass_cannot_be_modified(self) -> None:
        """Verify TierRequirements is frozen and cannot be modified."""
        reqs = TierRequirements(
            tier_id="req-001",
            risk_level=RiskLevel.HIGH,
            validation_requirements=("Validation 1", "Validation 2"),
            monitoring_requirements=("Monitoring 1",),
            documentation_requirements=("Doc 1",),
            review_frequency="quarterly",
            independent_validation=True,
            defined_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises(Exception):  # FrozenInstanceError
            reqs.review_frequency = "annual"

    def test_to_dict_contains_all_fields(self) -> None:
        reqs = TierRequirements(
            tier_id="req-001",
            risk_level=RiskLevel.HIGH,
            validation_requirements=("Validation 1", "Validation 2"),
            monitoring_requirements=("Monitoring 1",),
            documentation_requirements=("Doc 1",),
            review_frequency="quarterly",
            independent_validation=True,
            defined_at="2026-04-14T00:00:00+00:00",
        )
        d = reqs.to_dict()
        assert d["tier_id"] == "req-001"
        assert d["risk_level"] == "high"
        assert d["validation_requirements"] == ["Validation 1", "Validation 2"]
        assert d["monitoring_requirements"] == ["Monitoring 1"]
        assert d["documentation_requirements"] == ["Doc 1"]
        assert d["review_frequency"] == "quarterly"
        assert d["independent_validation"] is True
        assert d["defined_at"] == "2026-04-14T00:00:00+00:00"


# ---------------------------------------------------------------------------
# TierStore
# ---------------------------------------------------------------------------

class TestTierStore:

    def test_store_and_retrieve_tier_criteria(self) -> None:
        store = TierStore()
        criteria = TierCriteria(
            tier_id="criteria-001",
            risk_level=RiskLevel.HIGH,
            impact_threshold="Test",
            complexity_level="High",
            usage_scope="Enterprise",
            validation_intensity=ValidationIntensity.RIGOROUS,
            monitoring_intensity=MonitoringIntensity.CONTINUOUS,
            review_frequency="quarterly",
            defined_at="2026-04-14T00:00:00+00:00",
        )
        store.store_tier_criteria(criteria)
        retrieved = store.get_tier_criteria("criteria-001")
        assert retrieved is not None
        assert retrieved.tier_id == "criteria-001"

    def test_get_nonexistent_criteria_returns_none(self) -> None:
        store = TierStore()
        result = store.get_tier_criteria("nonexistent")
        assert result is None

    def test_list_all_tier_criteria(self) -> None:
        store = TierStore()
        for i, level in enumerate([RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW]):
            criteria = TierCriteria(
                tier_id=f"criteria-{i}",
                risk_level=level,
                impact_threshold="Test",
                complexity_level="High",
                usage_scope="Enterprise",
                validation_intensity=ValidationIntensity.RIGOROUS,
                monitoring_intensity=MonitoringIntensity.CONTINUOUS,
                review_frequency="quarterly",
                defined_at="2026-04-14T00:00:00+00:00",
            )
            store.store_tier_criteria(criteria)
        all_criteria = store.list_all_tier_criteria()
        assert len(all_criteria) == 3

    def test_store_and_retrieve_tier_requirements(self) -> None:
        store = TierStore()
        reqs = TierRequirements(
            tier_id="req-001",
            risk_level=RiskLevel.HIGH,
            validation_requirements=("V1",),
            monitoring_requirements=("M1",),
            documentation_requirements=("D1",),
            review_frequency="quarterly",
            independent_validation=True,
            defined_at="2026-04-14T00:00:00+00:00",
        )
        store.store_tier_requirements(reqs)
        retrieved = store.get_tier_requirements("req-001")
        assert retrieved is not None
        assert retrieved.tier_id == "req-001"

    def test_store_and_retrieve_assignment(self) -> None:
        store = TierStore()
        assignment = ModelRiskTier(
            assignment_id="assign-001",
            model_id="model-001",
            model_name="Test Model",
            risk_level=RiskLevel.HIGH,
            criteria_id="criteria-001",
            justification="Test",
            assigned_by="tester",
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        store.store_assignment(assignment)
        retrieved = store.get_assignment("model-001")
        assert retrieved is not None
        assert retrieved.model_id == "model-001"

    def test_get_nonexistent_assignment_returns_none(self) -> None:
        store = TierStore()
        result = store.get_assignment("nonexistent")
        assert result is None

    def test_has_assignment(self) -> None:
        store = TierStore()
        assignment = ModelRiskTier(
            assignment_id="assign-001",
            model_id="model-001",
            model_name="Test Model",
            risk_level=RiskLevel.HIGH,
            criteria_id="criteria-001",
            justification="Test",
            assigned_by="tester",
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        store.store_assignment(assignment)
        assert store.has_assignment("model-001") is True
        assert store.has_assignment("nonexistent") is False

    def test_get_assignments_by_risk_level(self) -> None:
        store = TierStore()
        for i in range(3):
            assignment = ModelRiskTier(
                assignment_id=f"assign-{i}",
                model_id=f"model-{i}",
                model_name=f"Model {i}",
                risk_level=RiskLevel.HIGH,
                criteria_id="criteria-001",
                justification="Test",
                assigned_by="tester",
                recorded_at="2026-04-14T00:00:00+00:00",
            )
            store.store_assignment(assignment)
        # Add one medium
        assignment_med = ModelRiskTier(
            assignment_id="assign-med",
            model_id="model-med",
            model_name="Model Med",
            risk_level=RiskLevel.MEDIUM,
            criteria_id="criteria-002",
            justification="Test",
            assigned_by="tester",
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        store.store_assignment(assignment_med)

        high_assignments = store.get_assignments_by_risk_level(RiskLevel.HIGH)
        assert len(high_assignments) == 3
        med_assignments = store.get_assignments_by_risk_level(RiskLevel.MEDIUM)
        assert len(med_assignments) == 1


# ---------------------------------------------------------------------------
# ModelRiskTieringEngine.define_tier_criteria
# ---------------------------------------------------------------------------

class TestEngineDefineTierCriteria:

    def test_define_criteria_returns_tier_criteria(self) -> None:
        engine, _ = _make_engine()
        criteria = engine.define_tier_criteria(
            risk_level=RiskLevel.HIGH,
            impact_threshold="Test threshold",
            complexity_level="High complexity",
            usage_scope="Enterprise",
            validation_intensity=ValidationIntensity.RIGOROUS,
            monitoring_intensity=MonitoringIntensity.CONTINUOUS,
            review_frequency="quarterly",
        )
        assert isinstance(criteria, TierCriteria)
        assert criteria.risk_level == RiskLevel.HIGH

    def test_define_criteria_auto_generates_tier_id(self) -> None:
        engine, _ = _make_engine()
        criteria = engine.define_tier_criteria(
            risk_level=RiskLevel.MEDIUM,
            impact_threshold="Test",
            complexity_level="Medium",
            usage_scope="Department",
            validation_intensity=ValidationIntensity.STANDARD,
            monitoring_intensity=MonitoringIntensity.PERIODIC,
            review_frequency="semi-annual",
        )
        assert criteria.tier_id  # non-empty uuid

    def test_define_criteria_with_explicit_tier_id(self) -> None:
        engine, _ = _make_engine()
        criteria = engine.define_tier_criteria(
            risk_level=RiskLevel.LOW,
            impact_threshold="Test",
            complexity_level="Low",
            usage_scope="Limited",
            validation_intensity=ValidationIntensity.MINIMAL,
            monitoring_intensity=MonitoringIntensity.BASIC,
            review_frequency="annual",
            tier_id="explicit-id",
        )
        assert criteria.tier_id == "explicit-id"

    def test_define_criteria_has_iso8601_timestamp(self) -> None:
        engine, _ = _make_engine()
        criteria = engine.define_tier_criteria(
            risk_level=RiskLevel.HIGH,
            impact_threshold="Test",
            complexity_level="High",
            usage_scope="Enterprise",
            validation_intensity=ValidationIntensity.RIGOROUS,
            monitoring_intensity=MonitoringIntensity.CONTINUOUS,
            review_frequency="quarterly",
        )
        # Verify timestamp is valid ISO8601
        assert criteria.defined_at is not None
        # Parse to verify format
        parsed = datetime.fromisoformat(criteria.defined_at)
        assert parsed.tzinfo == timezone.utc


# ---------------------------------------------------------------------------
# ModelRiskTieringEngine.define_tier_requirements
# ---------------------------------------------------------------------------

class TestEngineDefineTierRequirements:

    def test_define_requirements_returns_tier_requirements(self) -> None:
        engine, _ = _make_engine()
        reqs = engine.define_tier_requirements(
            risk_level=RiskLevel.HIGH,
            validation_requirements=["Validation 1"],
            monitoring_requirements=["Monitoring 1"],
            documentation_requirements=["Doc 1"],
            review_frequency="quarterly",
            independent_validation=True,
        )
        assert isinstance(reqs, TierRequirements)
        assert reqs.risk_level == RiskLevel.HIGH

    def test_define_requirements_stores_in_store(self) -> None:
        engine, store = _make_engine()
        reqs = engine.define_tier_requirements(
            risk_level=RiskLevel.MEDIUM,
            validation_requirements=["Validation 1"],
            monitoring_requirements=["Monitoring 1"],
            documentation_requirements=["Doc 1"],
            review_frequency="semi-annual",
            independent_validation=True,
        )
        retrieved = store.get_tier_requirements(reqs.tier_id)
        assert retrieved is not None
        assert retrieved.tier_id == reqs.tier_id


# ---------------------------------------------------------------------------
# ModelRiskTieringEngine.assign_tier
# ---------------------------------------------------------------------------

class TestEngineAssignTier:

    def test_assign_tier_returns_model_risk_tier(self) -> None:
        engine, _ = _make_engine()
        criteria = _make_tier_criteria(engine, RiskLevel.HIGH)
        assignment = engine.assign_tier(
            model_id="model-001",
            model_name="Credit Risk Model",
            risk_level=RiskLevel.HIGH,
            criteria_id=criteria.tier_id,
            justification="High impact on lending decisions",
            assigned_by="risk-team",
        )
        assert isinstance(assignment, ModelRiskTier)
        assert assignment.model_id == "model-001"
        assert assignment.risk_level == RiskLevel.HIGH

    def test_assign_tier_auto_generates_assignment_id(self) -> None:
        engine, _ = _make_engine()
        criteria = _make_tier_criteria(engine, RiskLevel.HIGH)
        assignment = engine.assign_tier(
            model_id="model-001",
            model_name="Test Model",
            risk_level=RiskLevel.HIGH,
            criteria_id=criteria.tier_id,
            justification="Test",
            assigned_by="tester",
        )
        assert assignment.assignment_id  # non-empty uuid

    def test_assign_tier_with_explicit_assignment_id(self) -> None:
        engine, _ = _make_engine()
        criteria = _make_tier_criteria(engine, RiskLevel.HIGH)
        assignment = engine.assign_tier(
            model_id="model-001",
            model_name="Test Model",
            risk_level=RiskLevel.HIGH,
            criteria_id=criteria.tier_id,
            justification="Test",
            assigned_by="tester",
            assignment_id="explicit-assign",
        )
        assert assignment.assignment_id == "explicit-assign"

    def test_assign_tier_has_iso8601_timestamp(self) -> None:
        engine, _ = _make_engine()
        criteria = _make_tier_criteria(engine, RiskLevel.HIGH)
        assignment = engine.assign_tier(
            model_id="model-001",
            model_name="Test Model",
            risk_level=RiskLevel.HIGH,
            criteria_id=criteria.tier_id,
            justification="Test",
            assigned_by="tester",
        )
        assert assignment.recorded_at is not None
        parsed = datetime.fromisoformat(assignment.recorded_at)
        assert parsed.tzinfo == timezone.utc

    def test_assign_tier_raises_on_invalid_criteria_id(self) -> None:
        engine, _ = _make_engine()
        with pytest.raises(ValueError, match="not found"):
            engine.assign_tier(
                model_id="model-001",
                model_name="Test Model",
                risk_level=RiskLevel.HIGH,
                criteria_id="nonexistent",
                justification="Test",
                assigned_by="tester",
            )

    def test_assign_tier_raises_on_risk_level_mismatch(self) -> None:
        engine, _ = _make_engine()
        # Create criteria for HIGH risk
        criteria = _make_tier_criteria(engine, RiskLevel.HIGH)
        # Try to assign MEDIUM risk with HIGH criteria
        with pytest.raises(ValueError, match="does not match"):
            engine.assign_tier(
                model_id="model-001",
                model_name="Test Model",
                risk_level=RiskLevel.MEDIUM,
                criteria_id=criteria.tier_id,
                justification="Test",
                assigned_by="tester",
            )


# ---------------------------------------------------------------------------
# ModelRiskTieringEngine.get_tier_requirements
# ---------------------------------------------------------------------------

class TestEngineGetTierRequirements:

    def test_get_requirements_returns_tier_requirements(self) -> None:
        engine, _ = _make_engine()
        _make_tier_criteria(engine, RiskLevel.HIGH)
        expected = _make_tier_requirements(engine, RiskLevel.HIGH)
        result = engine.get_tier_requirements(RiskLevel.HIGH)
        assert result is not None
        assert result.tier_id == expected.tier_id

    def test_get_requirements_returns_none_if_not_defined(self) -> None:
        engine, _ = _make_engine()
        # Define criteria but not requirements
        _make_tier_criteria(engine, RiskLevel.LOW)
        result = engine.get_tier_requirements(RiskLevel.LOW)
        assert result is None

    def test_get_requirements_for_undetermined(self) -> None:
        engine, _ = _make_engine()
        # No criteria defined for UNDETERMINED
        result = engine.get_tier_requirements(RiskLevel.UNDETERMINED)
        assert result is None


# ---------------------------------------------------------------------------
# ModelRiskTieringEngine.list_model_tiers
# ---------------------------------------------------------------------------

class TestEngineListModelTiers:

    def test_list_model_tiers_empty(self) -> None:
        engine, _ = _make_engine()
        result = engine.list_model_tiers()
        assert result == []

    def test_list_model_tiers_with_assignments(self) -> None:
        engine, _ = _make_engine()
        criteria = _make_tier_criteria(engine, RiskLevel.HIGH)
        for i in range(3):
            engine.assign_tier(
                model_id=f"model-{i}",
                model_name=f"Model {i}",
                risk_level=RiskLevel.HIGH,
                criteria_id=criteria.tier_id,
                justification="Test",
                assigned_by="tester",
            )
        result = engine.list_model_tiers()
        assert len(result) == 3

    def test_list_model_tiers_deterministic_order(self) -> None:
        """Verify list_model_tiers returns consistent ordering."""
        engine, _ = _make_engine()
        criteria = _make_tier_criteria(engine, RiskLevel.HIGH)
        # Assign in specific order
        engine.assign_tier(
            model_id="model-a",
            model_name="Model A",
            risk_level=RiskLevel.HIGH,
            criteria_id=criteria.tier_id,
            justification="Test",
            assigned_by="tester",
        )
        engine.assign_tier(
            model_id="model-b",
            model_name="Model B",
            risk_level=RiskLevel.HIGH,
            criteria_id=criteria.tier_id,
            justification="Test",
            assigned_by="tester",
        )
        result1 = engine.list_model_tiers()
        result2 = engine.list_model_tiers()
        # Same order on repeated calls
        assert [r.model_id for r in result1] == [r.model_id for r in result2]


# ---------------------------------------------------------------------------
# ModelRiskTieringEngine.get_model_tier
# ---------------------------------------------------------------------------

class TestEngineGetModelTier:

    def test_get_model_tier_returns_assignment(self) -> None:
        engine, _ = _make_engine()
        criteria = _make_tier_criteria(engine, RiskLevel.HIGH)
        expected = engine.assign_tier(
            model_id="model-001",
            model_name="Test Model",
            risk_level=RiskLevel.HIGH,
            criteria_id=criteria.tier_id,
            justification="Test",
            assigned_by="tester",
        )
        result = engine.get_model_tier("model-001")
        assert result is not None
        assert result.assignment_id == expected.assignment_id

    def test_get_model_tier_returns_none_for_unknown(self) -> None:
        engine, _ = _make_engine()
        result = engine.get_model_tier("nonexistent")
        assert result is None


# ---------------------------------------------------------------------------
# ModelRiskTieringEngine.get_models_by_risk_level
# ---------------------------------------------------------------------------

class TestEngineGetModelsByRiskLevel:

    def test_get_models_by_risk_level(self) -> None:
        engine, _ = _make_engine()
        criteria_high = _make_tier_criteria(engine, RiskLevel.HIGH)
        criteria_med = _make_tier_criteria(engine, RiskLevel.MEDIUM)

        # Assign 2 high, 1 medium
        engine.assign_tier(
            model_id="model-h1",
            model_name="High Model 1",
            risk_level=RiskLevel.HIGH,
            criteria_id=criteria_high.tier_id,
            justification="Test",
            assigned_by="tester",
        )
        engine.assign_tier(
            model_id="model-h2",
            model_name="High Model 2",
            risk_level=RiskLevel.HIGH,
            criteria_id=criteria_high.tier_id,
            justification="Test",
            assigned_by="tester",
        )
        engine.assign_tier(
            model_id="model-m1",
            model_name="Medium Model 1",
            risk_level=RiskLevel.MEDIUM,
            criteria_id=criteria_med.tier_id,
            justification="Test",
            assigned_by="tester",
        )

        high_models = engine.get_models_by_risk_level(RiskLevel.HIGH)
        assert len(high_models) == 2
        med_models = engine.get_models_by_risk_level(RiskLevel.MEDIUM)
        assert len(med_models) == 1


# ---------------------------------------------------------------------------
# Default tier criteria and requirements helpers
# ---------------------------------------------------------------------------

class TestDefaultTierHelpers:

    def test_create_default_tier_criteria_creates_all_levels(self) -> None:
        engine, _ = _make_engine()
        criteria = create_default_tier_criteria(engine)
        assert RiskLevel.HIGH in criteria
        assert RiskLevel.MEDIUM in criteria
        assert RiskLevel.LOW in criteria

    def test_create_default_tier_criteria_high_has_rigorous_validation(self) -> None:
        engine, _ = _make_engine()
        criteria = create_default_tier_criteria(engine)
        high_criteria = criteria[RiskLevel.HIGH]
        assert high_criteria.validation_intensity == ValidationIntensity.RIGOROUS
        assert high_criteria.monitoring_intensity == MonitoringIntensity.CONTINUOUS
        assert high_criteria.review_frequency == "quarterly"

    def test_create_default_tier_criteria_medium_has_standard_validation(self) -> None:
        engine, _ = _make_engine()
        criteria = create_default_tier_criteria(engine)
        med_criteria = criteria[RiskLevel.MEDIUM]
        assert med_criteria.validation_intensity == ValidationIntensity.STANDARD
        assert med_criteria.monitoring_intensity == MonitoringIntensity.PERIODIC

    def test_create_default_tier_criteria_low_has_minimal_validation(self) -> None:
        engine, _ = _make_engine()
        criteria = create_default_tier_criteria(engine)
        low_criteria = criteria[RiskLevel.LOW]
        assert low_criteria.validation_intensity == ValidationIntensity.MINIMAL
        assert low_criteria.monitoring_intensity == MonitoringIntensity.BASIC

    def test_create_default_tier_requirements_creates_all_levels(self) -> None:
        engine, _ = _make_engine()
        reqs = create_default_tier_requirements(engine)
        assert RiskLevel.HIGH in reqs
        assert RiskLevel.MEDIUM in reqs
        assert RiskLevel.LOW in reqs

    def test_create_default_tier_requirements_high_has_independent_validation(self) -> None:
        engine, _ = _make_engine()
        reqs = create_default_tier_requirements(engine)
        high_reqs = reqs[RiskLevel.HIGH]
        assert high_reqs.independent_validation is True
        assert len(high_reqs.validation_requirements) >= 3
        assert len(high_reqs.monitoring_requirements) >= 3

    def test_create_default_tier_requirements_low_no_independent_validation(self) -> None:
        engine, _ = _make_engine()
        reqs = create_default_tier_requirements(engine)
        low_reqs = reqs[RiskLevel.LOW]
        assert low_reqs.independent_validation is False


# ---------------------------------------------------------------------------
# has_undetermined_models
# ---------------------------------------------------------------------------

class TestEngineHasUndeterminedModels:

    def test_has_undetermined_models_false_when_none(self) -> None:
        engine, _ = _make_engine()
        assert engine.has_undetermined_models() is False

    def test_has_undetermined_models_true_when_assigned(self) -> None:
        engine, _ = _make_engine()
        criteria = engine.define_tier_criteria(
            risk_level=RiskLevel.UNDETERMINED,
            impact_threshold="Not yet assessed",
            complexity_level="Unknown",
            usage_scope="Pending review",
            validation_intensity=ValidationIntensity.PENDING,
            monitoring_intensity=MonitoringIntensity.PENDING,
            review_frequency="pending",
        )
        engine.assign_tier(
            model_id="model-pending",
            model_name="Pending Model",
            risk_level=RiskLevel.UNDETERMINED,
            criteria_id=criteria.tier_id,
            justification="Awaiting assessment",
            assigned_by="risk-team",
        )
        assert engine.has_undetermined_models() is True


# ---------------------------------------------------------------------------
# Integration test — Full workflow with 7 models
# ---------------------------------------------------------------------------

class TestFullWorkflowSevenModels:
    """
    Integration test verifying all 7 models from WQ-UNI-004 can be
    assigned risk tiers with traceable and reviewable assignments.
    """

    def test_all_seven_models_assigned_tiers(self) -> None:
        """
        Simulates WQ-UNI-004 model inventory with 7 models being
        assigned to risk tiers per SR 11-7 Section II.
        """
        engine, store = _make_engine()

        # Setup default tier criteria and requirements
        criteria = create_default_tier_criteria(engine)
        create_default_tier_requirements(engine)

        # Define 7 models (representative of WQ-UNI-004 inventory)
        models = [
            ("model-001", "Credit Scoring Model", RiskLevel.HIGH,
             "Direct impact on lending decisions and regulatory compliance"),
            ("model-002", "Fraud Detection Model", RiskLevel.HIGH,
             "Financial loss prevention and regulatory reporting"),
            ("model-003", "Customer Segmentation Model", RiskLevel.MEDIUM,
             "Marketing optimization with moderate business impact"),
            ("model-004", "Churn Prediction Model", RiskLevel.MEDIUM,
             "Customer retention with moderate financial impact"),
            ("model-005", "Recommendation Engine", RiskLevel.LOW,
             "Auxiliary feature with minimal direct impact"),
            ("model-006", "Internal Reporting Dashboard", RiskLevel.LOW,
             "Informational only, no automated decisions"),
            ("model-007", "Data Quality Checker", RiskLevel.LOW,
             "Supporting utility function"),
        ]

        # Assign tiers for all models
        for model_id, model_name, risk_level, justification in models:
            engine.assign_tier(
                model_id=model_id,
                model_name=model_name,
                risk_level=risk_level,
                criteria_id=criteria[risk_level].tier_id,
                justification=justification,
                assigned_by="risk-governance-team",
            )

        # Verify all 7 models have assignments
        all_tiers = engine.list_model_tiers()
        assert len(all_tiers) == 7

        # Verify distribution across risk levels
        high_models = engine.get_models_by_risk_level(RiskLevel.HIGH)
        med_models = engine.get_models_by_risk_level(RiskLevel.MEDIUM)
        low_models = engine.get_models_by_risk_level(RiskLevel.LOW)

        assert len(high_models) == 2
        assert len(med_models) == 2
        assert len(low_models) == 3

        # Verify each model is traceable (has all required fields)
        for assignment in all_tiers:
            assert assignment.assignment_id
            assert assignment.model_id
            assert assignment.model_name
            assert assignment.risk_level
            assert assignment.criteria_id
            assert assignment.justification
            assert assignment.assigned_by
            assert assignment.recorded_at
            # Verify ISO8601 timestamp
            parsed = datetime.fromisoformat(assignment.recorded_at)
            assert parsed.tzinfo == timezone.utc

        # Verify requirements are available for each tier
        for risk_level in [RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW]:
            reqs = engine.get_tier_requirements(risk_level)
            assert reqs is not None
            assert reqs.risk_level == risk_level
            assert len(reqs.validation_requirements) > 0
            assert len(reqs.monitoring_requirements) > 0


# ---------------------------------------------------------------------------
# Determinism and reproducibility tests
# ---------------------------------------------------------------------------

class TestDeterminism:

    def test_same_inputs_produce_same_assignment(self) -> None:
        """
        Verify that assigning a tier with identical inputs produces
        consistent results (except for auto-generated IDs/timestamps).
        """
        # Use a fixed criteria_id for both assignments
        fixed_criteria_id = "fixed-criteria-id"

        def create_assignment():
            engine, store = _make_engine()
            # Create criteria with explicit ID for determinism
            criteria = engine.define_tier_criteria(
                risk_level=RiskLevel.HIGH,
                impact_threshold="Test threshold",
                complexity_level="High complexity",
                usage_scope="Enterprise",
                validation_intensity=ValidationIntensity.RIGOROUS,
                monitoring_intensity=MonitoringIntensity.CONTINUOUS,
                review_frequency="quarterly",
                tier_id=fixed_criteria_id,
            )
            return engine.assign_tier(
                model_id="model-001",
                model_name="Test Model",
                risk_level=RiskLevel.HIGH,
                criteria_id=criteria.tier_id,
                justification="Test justification",
                assigned_by="tester",
            )

        a1 = create_assignment()
        a2 = create_assignment()

        # Auto-generated fields differ, but core fields match
        assert a1.model_id == a2.model_id
        assert a1.model_name == a2.model_name
        assert a1.risk_level == a2.risk_level
        assert a1.criteria_id == a2.criteria_id == fixed_criteria_id
        assert a1.justification == a2.justification
        assert a1.assigned_by == a2.assigned_by

    def test_tier_requirements_deterministic(self) -> None:
        """Verify tier requirements are deterministic."""
        engine, _ = _make_engine()
        create_default_tier_requirements(engine)

        reqs1 = engine.get_tier_requirements(RiskLevel.HIGH)
        reqs2 = engine.get_tier_requirements(RiskLevel.HIGH)

        assert reqs1.validation_requirements == reqs2.validation_requirements
        assert reqs1.monitoring_requirements == reqs2.monitoring_requirements
        assert reqs1.documentation_requirements == reqs2.documentation_requirements


# ---------------------------------------------------------------------------
# Module exports
# ---------------------------------------------------------------------------

__all__ = [
    "TestRiskLevelEnum",
    "TestValidationIntensityEnum",
    "TestMonitoringIntensityEnum",
    "TestTierCriteria",
    "TestModelRiskTier",
    "TestTierRequirements",
    "TestTierStore",
    "TestEngineDefineTierCriteria",
    "TestEngineDefineTierRequirements",
    "TestEngineAssignTier",
    "TestEngineGetTierRequirements",
    "TestEngineListModelTiers",
    "TestEngineGetModelTier",
    "TestEngineGetModelsByRiskLevel",
    "TestDefaultTierHelpers",
    "TestEngineHasUndeterminedModels",
    "TestFullWorkflowSevenModels",
    "TestDeterminism",
]
