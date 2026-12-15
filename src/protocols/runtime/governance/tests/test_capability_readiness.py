"""
WQ-UNI-056 — Capability Risk vs Governance Readiness: Test Suite

Tests for schema, store, and service layers.

Admissibility criteria validated:
    - Deterministic: Same inputs produce same readiness verdict
    - Explicit: No implicit or inferred readiness determinations
    - Failure on missing: Missing data results in NOT_READY with explicit gaps
    - Temporal validity: All assessments include temporal context
"""

from __future__ import annotations

import pytest
from unittest.mock import Mock

from src.protocols.runtime.governance.capability_readiness_schema import (
    CapabilityRiskLevel,
    GovernanceMaturityLevel,
    ReadinessVerdict,
    CapabilityReadinessAssessment,
    ReadinessSummary,
    CAPABILITY_RISK_LEVELS,
    GOVERNANCE_MATURITY_LEVELS,
    READINESS_VERDICTS,
)
from src.protocols.runtime.governance.capability_readiness_store import (
    CapabilityReadinessStore,
    get_capability_readiness_store,
)
from src.protocols.runtime.governance.capability_readiness_evaluator import (
    CapabilityReadinessEvaluator,
    ReadinessEvaluationError,
    ReadinessMissingDataError,
)


# ---------------------------------------------------------------------------
# Schema Tests
# ---------------------------------------------------------------------------

class TestCapabilityRiskLevel:
    """Test closed taxonomy for capability risk levels."""

    def test_all_risk_levels_defined(self):
        """All capability risk levels are present in closed taxonomy."""
        expected_levels = {"critical", "high", "medium", "low"}
        actual_levels = {level.value for level in CAPABILITY_RISK_LEVELS}
        assert expected_levels == actual_levels

    def test_frozen_set_is_immutable(self):
        """CAPABILITY_RISK_LEVELS is immutable."""
        with pytest.raises(AttributeError):
            CAPABILITY_RISK_LEVELS.add("extreme")  # type: ignore


class TestGovernanceMaturityLevel:
    """Test closed taxonomy for governance maturity levels."""

    def test_all_maturity_levels_defined(self):
        """All governance maturity levels are present."""
        expected_levels = {"level_0", "level_1", "level_2", "level_3", "level_4"}
        actual_levels = {level.value for level in GOVERNANCE_MATURITY_LEVELS}
        assert expected_levels == actual_levels

    def test_frozen_set_is_immutable(self):
        """GOVERNANCE_MATURITY_LEVELS is immutable."""
        with pytest.raises(AttributeError):
            GOVERNANCE_MATURITY_LEVELS.add("level_5")  # type: ignore


class TestReadinessVerdict:
    """Test readiness verdict enum."""

    def test_all_verdicts_defined(self):
        """All readiness verdicts are present."""
        expected_verdicts = {"ready", "conditional", "not_ready"}
        actual_verdicts = {v.value for v in READINESS_VERDICTS}
        assert expected_verdicts == actual_verdicts


class TestCapabilityReadinessAssessment:
    """Test immutable assessment record."""

    def test_creation_with_required_fields(self):
        """Assessment can be created with required fields."""
        assessment = CapabilityReadinessAssessment(
            assessment_id="readiness_001",
            capability_id="cap_001",
            capability_risk_level=CapabilityRiskLevel.HIGH,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_3,
            verdict=ReadinessVerdict.READY,
            gap_analysis=[],
            required_mitigations=[],
            assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001",
            deterministic_hash="abc123",
        )
        assert assessment.assessment_id == "readiness_001"
        assert assessment.capability_risk_level == CapabilityRiskLevel.HIGH
        assert assessment.verdict == ReadinessVerdict.READY

    def test_immutability(self):
        """Assessment is frozen — cannot modify after creation."""
        assessment = CapabilityReadinessAssessment(
            assessment_id="readiness_001",
            capability_id="cap_001",
            capability_risk_level=CapabilityRiskLevel.HIGH,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_3,
            verdict=ReadinessVerdict.READY,
            gap_analysis=[],
            required_mitigations=[],
            assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001",
            deterministic_hash="abc123",
        )
        with pytest.raises(Exception):  # dataclass.FrozenInstanceError
            assessment.verdict = ReadinessVerdict.NOT_READY  # type: ignore

    def test_to_dict_serializes_correctly(self):
        """to_dict() returns JSON-safe dict."""
        assessment = CapabilityReadinessAssessment(
            assessment_id="readiness_001",
            capability_id="cap_001",
            capability_risk_level=CapabilityRiskLevel.CRITICAL,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_4,
            verdict=ReadinessVerdict.CONDITIONAL,
            gap_analysis=["Gap 1", "Gap 2"],
            required_mitigations=["Mitigation 1"],
            assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001",
            temporal_validity="2026-04-14/2026-12-31",
            deterministic_hash="abc123",
        )
        d = assessment.to_dict()
        assert d["assessment_id"] == "readiness_001"
        assert d["capability_risk_level"] == "critical"
        assert d["governance_maturity_level"] == "level_4"
        assert d["verdict"] == "conditional"
        assert d["gap_analysis"] == ["Gap 1", "Gap 2"]
        assert d["temporal_validity"] == "2026-04-14/2026-12-31"


# ---------------------------------------------------------------------------
# Store Tests
# ---------------------------------------------------------------------------

class TestCapabilityReadinessStore:
    """Test append-only readiness store."""

    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create store with temp path."""
        store_path = tmp_path / "capability_readiness.jsonl"
        store = CapabilityReadinessStore(storage_path=store_path)
        return store, store_path

    def test_append(self, temp_store):
        """Assessment can be appended."""
        store, path = temp_store
        assessment = CapabilityReadinessAssessment(
            assessment_id="readiness_001",
            capability_id="cap_001",
            capability_risk_level=CapabilityRiskLevel.HIGH,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_3,
            verdict=ReadinessVerdict.READY,
            gap_analysis=[],
            required_mitigations=[],
            assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001",
            deterministic_hash="abc123",
        )
        store.append(assessment)
        assert len(store.get_all()) == 1

    def test_get_by_capability_id(self, temp_store):
        """Lookup by capability_id works."""
        store, path = temp_store
        a1 = CapabilityReadinessAssessment(
            assessment_id="readiness_001", capability_id="cap_001",
            capability_risk_level=CapabilityRiskLevel.HIGH,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_3,
            verdict=ReadinessVerdict.READY, gap_analysis=[],
            required_mitigations=[], assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="abc123",
        )
        a2 = CapabilityReadinessAssessment(
            assessment_id="readiness_002", capability_id="cap_001",
            capability_risk_level=CapabilityRiskLevel.MEDIUM,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_2,
            verdict=ReadinessVerdict.READY, gap_analysis=[],
            required_mitigations=[], assessed_at="2026-04-15T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="def456",
        )
        store.append(a1)
        store.append(a2)

        results = store.get_by_capability_id("cap_001")
        assert len(results) == 2

    def test_get_by_verdict(self, temp_store):
        """Lookup by verdict works."""
        store, path = temp_store
        a1 = CapabilityReadinessAssessment(
            assessment_id="readiness_001", capability_id="cap_001",
            capability_risk_level=CapabilityRiskLevel.HIGH,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_2,
            verdict=ReadinessVerdict.NOT_READY, gap_analysis=["Gap"],
            required_mitigations=["Mitigation"], assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="abc123",
        )
        a2 = CapabilityReadinessAssessment(
            assessment_id="readiness_002", capability_id="cap_002",
            capability_risk_level=CapabilityRiskLevel.LOW,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_2,
            verdict=ReadinessVerdict.READY, gap_analysis=[],
            required_mitigations=[], assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="def456",
        )
        store.append(a1)
        store.append(a2)

        not_ready = store.get_by_verdict(ReadinessVerdict.NOT_READY)
        assert len(not_ready) == 1
        assert not_ready[0].verdict == ReadinessVerdict.NOT_READY

    def test_get_by_risk_level(self, temp_store):
        """Lookup by risk level works."""
        store, path = temp_store
        a1 = CapabilityReadinessAssessment(
            assessment_id="readiness_001", capability_id="cap_001",
            capability_risk_level=CapabilityRiskLevel.CRITICAL,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_4,
            verdict=ReadinessVerdict.READY, gap_analysis=[],
            required_mitigations=[], assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="abc123",
        )
        a2 = CapabilityReadinessAssessment(
            assessment_id="readiness_002", capability_id="cap_002",
            capability_risk_level=CapabilityRiskLevel.LOW,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_1,
            verdict=ReadinessVerdict.READY, gap_analysis=[],
            required_mitigations=[], assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="def456",
        )
        store.append(a1)
        store.append(a2)

        critical = store.get_by_risk_level(CapabilityRiskLevel.CRITICAL)
        assert len(critical) == 1
        assert critical[0].capability_risk_level == CapabilityRiskLevel.CRITICAL

    def test_get_latest_assessment(self, temp_store):
        """Returns most recent assessment for capability."""
        store, path = temp_store
        a1 = CapabilityReadinessAssessment(
            assessment_id="readiness_001", capability_id="cap_001",
            capability_risk_level=CapabilityRiskLevel.HIGH,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_2,
            verdict=ReadinessVerdict.NOT_READY, gap_analysis=["Gap"],
            required_mitigations=[], assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="abc123",
        )
        a2 = CapabilityReadinessAssessment(
            assessment_id="readiness_002", capability_id="cap_001",
            capability_risk_level=CapabilityRiskLevel.HIGH,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_3,
            verdict=ReadinessVerdict.READY, gap_analysis=[],
            required_mitigations=[], assessed_at="2026-04-15T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="def456",
        )
        store.append(a1)
        store.append(a2)

        latest = store.get_latest_assessment("cap_001")
        assert latest is not None
        assert latest.assessment_id == "readiness_002"
        assert latest.verdict == ReadinessVerdict.READY

    def test_get_blocking_capabilities(self, temp_store):
        """Returns list of capabilities with NOT_READY verdict."""
        store, path = temp_store
        a1 = CapabilityReadinessAssessment(
            assessment_id="readiness_001", capability_id="cap_block_1",
            capability_risk_level=CapabilityRiskLevel.CRITICAL,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_2,
            verdict=ReadinessVerdict.NOT_READY, gap_analysis=["Gap"],
            required_mitigations=[], assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="abc123",
        )
        a2 = CapabilityReadinessAssessment(
            assessment_id="readiness_002", capability_id="cap_ready",
            capability_risk_level=CapabilityRiskLevel.LOW,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_2,
            verdict=ReadinessVerdict.READY, gap_analysis=[],
            required_mitigations=[], assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="def456",
        )
        a3 = CapabilityReadinessAssessment(
            assessment_id="readiness_003", capability_id="cap_block_2",
            capability_risk_level=CapabilityRiskLevel.HIGH,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_1,
            verdict=ReadinessVerdict.NOT_READY, gap_analysis=["Gap"],
            required_mitigations=[], assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="ghi789",
        )
        store.append(a1)
        store.append(a2)
        store.append(a3)

        blocking = store.get_blocking_capabilities()
        assert len(blocking) == 2
        assert "cap_block_1" in blocking
        assert "cap_block_2" in blocking

    def test_append_none_raises(self, temp_store):
        """Appending None raises ValueError."""
        store, path = temp_store
        with pytest.raises(ValueError, match="cannot be None"):
            store.append(None)  # type: ignore

    def test_coverage_summary(self, temp_store):
        """Coverage summary returns correct statistics."""
        store, path = temp_store
        a1 = CapabilityReadinessAssessment(
            assessment_id="readiness_001", capability_id="cap_001",
            capability_risk_level=CapabilityRiskLevel.HIGH,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_3,
            verdict=ReadinessVerdict.READY, gap_analysis=[],
            required_mitigations=[], assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="abc123",
        )
        a2 = CapabilityReadinessAssessment(
            assessment_id="readiness_002", capability_id="cap_002",
            capability_risk_level=CapabilityRiskLevel.HIGH,
            governance_maturity_level=GovernanceMaturityLevel.LEVEL_2,
            verdict=ReadinessVerdict.NOT_READY, gap_analysis=["Gap"],
            required_mitigations=[], assessed_at="2026-04-14T00:00:00Z",
            assessed_by="actor_001", deterministic_hash="def456",
        )
        store.append(a1)
        store.append(a2)

        summary = store.get_coverage_summary()
        assert summary["total_assessments"] == 2
        assert summary["verdict_distribution"]["ready"] == 1
        assert summary["verdict_distribution"]["not_ready"] == 1
        assert summary["risk_distribution"]["high"] == 2


# ---------------------------------------------------------------------------
# Service Tests
# ---------------------------------------------------------------------------

class TestCapabilityReadinessEvaluator:
    """Test readiness evaluation service."""

    @pytest.fixture
    def evaluator(self, tmp_path):
        """Create evaluator with temp store and mock trace emitter."""
        store_path = tmp_path / "capability_readiness.jsonl"
        store = CapabilityReadinessStore(storage_path=store_path)
        mock_trace = Mock()
        return CapabilityReadinessEvaluator(store=store, trace_emitter=mock_trace), mock_trace, store

    def test_evaluate_ready_critical_capability(self, evaluator):
        """Critical capability with L4 governance is READY."""
        eval, mock_trace, store = evaluator
        assessment = eval.evaluate(
            capability_id="cap_critical",
            capability_spec={
                "autonomy_level": "full_autonomy",
                "impact_domain": "clinical",
                "reversibility": "irreversible",
            },
            governance_context={
                "controls_in_place": ["automated_controls", "audit_logging", "continuous_monitoring", "predictive_governance"],
                "automation_level": "full",
                "monitoring": "continuous",
            },
            assessed_by="actor_001",
        )
        assert assessment.verdict == ReadinessVerdict.READY
        assert assessment.capability_risk_level == CapabilityRiskLevel.CRITICAL
        assert assessment.governance_maturity_level == GovernanceMaturityLevel.LEVEL_4

    def test_evaluate_not_ready_critical_capability(self, evaluator):
        """Critical capability with L2 governance is NOT_READY."""
        eval, mock_trace, store = evaluator
        assessment = eval.evaluate(
            capability_id="cap_critical",
            capability_spec={
                "autonomy_level": "full_autonomy",
                "impact_domain": "clinical",
                "reversibility": "irreversible",
            },
            governance_context={
                "controls_in_place": ["automated_controls", "audit_logging"],
                "automation_level": "partial",
                "monitoring": "none",
            },
            assessed_by="actor_001",
        )
        assert assessment.verdict == ReadinessVerdict.NOT_READY
        assert len(assessment.gap_analysis) > 0

    def test_evaluate_conditional_high_capability(self, evaluator):
        """High risk capability with L2 governance is CONDITIONAL."""
        eval, mock_trace, store = evaluator
        assessment = eval.evaluate(
            capability_id="cap_high",
            capability_spec={
                "autonomy_level": "high_autonomy",
                "impact_domain": "financial",
                "reversibility": "reversible",
            },
            governance_context={
                "controls_in_place": ["automated_controls", "audit_logging"],
                "automation_level": "partial",
                "monitoring": "none",
            },
            assessed_by="actor_001",
        )
        # HIGH risk needs L3, L2 is one below → CONDITIONAL
        assert assessment.verdict == ReadinessVerdict.CONDITIONAL
        assert len(assessment.required_mitigations) > 0

    def test_evaluate_ready_low_capability(self, evaluator):
        """Low risk capability with L1+ governance is READY."""
        eval, mock_trace, store = evaluator
        # LOW risk: human_supervised + administrative (more restrictive than human_in_loop)
        assessment = eval.evaluate(
            capability_id="cap_low",
            capability_spec={
                "autonomy_level": "human_supervised",
                "impact_domain": "administrative",
                "reversibility": "reversible",
            },
            governance_context={
                "controls_in_place": ["documentation"],
                "automation_level": "manual",
                "monitoring": "none",
            },
            assessed_by="actor_001",
        )
        assert assessment.verdict == ReadinessVerdict.READY
        assert assessment.capability_risk_level == CapabilityRiskLevel.LOW
        assert assessment.governance_maturity_level == GovernanceMaturityLevel.LEVEL_1

    def test_missing_capability_spec_returns_not_ready(self, evaluator):
        """Missing capability_spec returns NOT_READY with explicit gaps."""
        eval, mock_trace, store = evaluator
        assessment = eval.evaluate(
            capability_id="cap_001",
            capability_spec={},
            governance_context={"controls_in_place": ["documentation"]},
            assessed_by="actor_001",
        )
        assert assessment.verdict == ReadinessVerdict.NOT_READY
        assert len(assessment.gap_analysis) > 0
        assert any("capability_spec" in g for g in assessment.gap_analysis)

    def test_missing_governance_context_returns_not_ready(self, evaluator):
        """Missing governance_context returns NOT_READY with explicit gaps."""
        eval, mock_trace, store = evaluator
        assessment = eval.evaluate(
            capability_id="cap_001",
            capability_spec={"autonomy_level": "human_in_loop", "impact_domain": "administrative"},
            governance_context={},
            assessed_by="actor_001",
        )
        assert assessment.verdict == ReadinessVerdict.NOT_READY
        assert len(assessment.gap_analysis) > 0
        assert any("governance_context" in g for g in assessment.gap_analysis)

    def test_deterministic_assessment(self, evaluator):
        """Same inputs produce same assessment (determinism)."""
        eval, mock_trace, store = evaluator
        a1 = eval.evaluate(
            capability_id="cap_001",
            capability_spec={
                "autonomy_level": "moderate_autonomy",
                "impact_domain": "operational",
                "reversibility": "reversible",
            },
            governance_context={
                "controls_in_place": ["automated_controls", "audit_logging"],
                "automation_level": "partial",
                "monitoring": "none",
            },
            assessed_by="actor_001",
        )
        a2 = eval.evaluate(
            capability_id="cap_001",
            capability_spec={
                "autonomy_level": "moderate_autonomy",
                "impact_domain": "operational",
                "reversibility": "reversible",
            },
            governance_context={
                "controls_in_place": ["automated_controls", "audit_logging"],
                "automation_level": "partial",
                "monitoring": "none",
            },
            assessed_by="actor_001",
        )
        assert a1.verdict == a2.verdict
        assert a1.capability_risk_level == a2.capability_risk_level
        assert a1.governance_maturity_level == a2.governance_maturity_level
        assert a1.deterministic_hash == a2.deterministic_hash

    def test_trace_emitted_on_assessment(self, evaluator):
        """Assessment emits trace event."""
        eval, mock_trace, store = evaluator
        eval.evaluate(
            capability_id="cap_001",
            capability_spec={
                "autonomy_level": "human_in_loop",
                "impact_domain": "administrative",
                "reversibility": "reversible",
            },
            governance_context={
                "controls_in_place": ["documentation"],
                "automation_level": "manual",
                "monitoring": "none",
            },
            assessed_by="actor_001",
        )
        assert mock_trace.emit.called
        call_args = mock_trace.emit.call_args
        assert call_args[1]["event_type"] == "capability_readiness_evaluated"

    def test_gap_analysis_populated_for_not_ready(self, evaluator):
        """NOT_READY verdict includes specific gap analysis."""
        eval, mock_trace, store = evaluator
        assessment = eval.evaluate(
            capability_id="cap_critical",
            capability_spec={
                "autonomy_level": "full_autonomy",
                "impact_domain": "clinical",
                "reversibility": "irreversible",
            },
            governance_context={
                "controls_in_place": ["documentation"],
                "automation_level": "manual",
                "monitoring": "none",
            },
            assessed_by="actor_001",
        )
        assert assessment.verdict == ReadinessVerdict.NOT_READY
        assert len(assessment.gap_analysis) > 0
        assert any("maturity" in g.lower() or "gap" in g.lower() for g in assessment.gap_analysis)

    def test_mitigations_generated_for_conditional(self, evaluator):
        """CONDITIONAL verdict includes required mitigations."""
        eval, mock_trace, store = evaluator
        assessment = eval.evaluate(
            capability_id="cap_high",
            capability_spec={
                "autonomy_level": "high_autonomy",
                "impact_domain": "financial",
                "reversibility": "reversible",
            },
            governance_context={
                "controls_in_place": ["automated_controls", "audit_logging"],
                "automation_level": "partial",
                "monitoring": "none",
            },
            assessed_by="actor_001",
        )
        assert assessment.verdict == ReadinessVerdict.CONDITIONAL
        assert len(assessment.required_mitigations) > 0


# ---------------------------------------------------------------------------
# Integration Tests
# ---------------------------------------------------------------------------

class TestReadinessWorkflow:
    """Full workflow integration tests."""

    @pytest.fixture
    def evaluator(self, tmp_path):
        """Create evaluator with temp store."""
        store_path = tmp_path / "capability_readiness.jsonl"
        store = CapabilityReadinessStore(storage_path=store_path)
        return CapabilityReadinessEvaluator(store=store, trace_emitter=None)

    def test_full_assessment_workflow(self, evaluator):
        """Full assessment: evaluate, store, retrieve."""
        # Evaluate
        assessment = evaluator.evaluate(
            capability_id="cap_integration",
            capability_spec={
                "autonomy_level": "moderate_autonomy",
                "impact_domain": "operational",
                "reversibility": "reversible",
            },
            governance_context={
                "controls_in_place": ["automated_controls", "audit_logging"],
                "automation_level": "partial",
                "monitoring": "none",
            },
            assessed_by="test_actor",
        )

        # Verify assessment
        assert assessment.assessment_id is not None
        assert assessment.capability_risk_level == CapabilityRiskLevel.MEDIUM

        # Retrieve from store
        store = evaluator._store
        retrieved = store.get_by_capability_id("cap_integration")
        assert len(retrieved) == 1
        assert retrieved[0].capability_id == "cap_integration"

    def test_multiple_capabilities_summary(self, evaluator):
        """Multiple assessments produce correct summary."""
        # Assess multiple capabilities
        evaluator.evaluate(
            capability_id="cap_low",
            capability_spec={"autonomy_level": "human_supervised", "impact_domain": "administrative"},
            governance_context={"controls_in_place": ["documentation"]},
            assessed_by="test_actor",
        )
        # CRITICAL requires: full_autonomy + clinical/safety/legal/financial_critical + irreversible
        evaluator.evaluate(
            capability_id="cap_critical",
            capability_spec={"autonomy_level": "full_autonomy", "impact_domain": "clinical", "reversibility": "irreversible"},
            governance_context={"controls_in_place": ["documentation"]},
            assessed_by="test_actor",
        )
        evaluator.evaluate(
            capability_id="cap_high",
            capability_spec={"autonomy_level": "high_autonomy", "impact_domain": "financial"},
            governance_context={"controls_in_place": ["automated_controls", "audit_logging"]},
            assessed_by="test_actor",
        )

        # Get summary
        summary = evaluator._store.generate_summary()
        assert summary.total_assessments == 3
        # At least one should be ready or conditional
        total_ready_conditional = summary.by_verdict.get("ready", 0) + summary.by_verdict.get("conditional", 0)
        assert total_ready_conditional >= 1
        assert summary.by_risk_level.get("critical", 0) >= 1
