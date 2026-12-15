# coding: utf-8
# WQ-UNI-3440
"""
Tests for deterministic complex-system / agentic-AI aggregation classification.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.eu_ai_act import (
    AggregationAssessment,
    AggregationClassifier,
    AggregationKind,
    classify_aggregation,
)


class TestAggregationAssessmentSchema:
    def test_assessment_to_dict(self):
        assessment = AggregationAssessment(
            aggregate_id="agg-3440",
            component_system_ids=("sys-a", "sys-b"),
            kind=AggregationKind.COMPLEX_SYSTEM,
            matched_signals=("shared purpose", "feeds into decision"),
            reasoning="Combined purpose materially influences decision.",
            assessed_at=datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc),
        )

        assert assessment.to_dict() == {
            "aggregate_id": "agg-3440",
            "component_system_ids": ["sys-a", "sys-b"],
            "kind": "COMPLEX_SYSTEM",
            "matched_signals": ["shared purpose", "feeds into decision"],
            "reasoning": "Combined purpose materially influences decision.",
            "assessed_at": "2026-05-19T12:00:00+00:00",
        }

    def test_enum_members(self):
        assert AggregationKind.STANDALONE.value == "STANDALONE"
        assert AggregationKind.COMPLEX_SYSTEM.value == "COMPLEX_SYSTEM"
        assert (
            AggregationKind.SPLIT_ARCHITECTURE_CIRCUMVENTION.value
            == "SPLIT_ARCHITECTURE_CIRCUMVENTION"
        )
        assert AggregationKind.AGENTIC_AGGREGATE.value == "AGENTIC_AGGREGATE"
        assert AggregationKind.UNKNOWN.value == "UNKNOWN"

    def test_empty_aggregate_id_rejected(self):
        with pytest.raises(ValueError, match="aggregate_id is required"):
            AggregationAssessment(
                aggregate_id="",
                component_system_ids=("sys-a", "sys-b"),
                kind=AggregationKind.STANDALONE,
                matched_signals=(),
                reasoning="ok",
                assessed_at=datetime.now(timezone.utc),
            )

    def test_empty_reasoning_rejected(self):
        with pytest.raises(ValueError, match="reasoning is required"):
            AggregationAssessment(
                aggregate_id="agg-3440",
                component_system_ids=("sys-a", "sys-b"),
                kind=AggregationKind.STANDALONE,
                matched_signals=(),
                reasoning="",
                assessed_at=datetime.now(timezone.utc),
            )

    def test_naive_timestamp_rejected(self):
        with pytest.raises(ValueError, match="assessed_at must be timezone-aware"):
            AggregationAssessment(
                aggregate_id="agg-3440",
                component_system_ids=("sys-a", "sys-b"),
                kind=AggregationKind.STANDALONE,
                matched_signals=(),
                reasoning="ok",
                assessed_at=datetime.now(),
            )

    def test_non_standalone_requires_two_components(self):
        with pytest.raises(ValueError, match="requires at least two component_system_ids"):
            AggregationAssessment(
                aggregate_id="agg-3440",
                component_system_ids=("sys-a",),
                kind=AggregationKind.COMPLEX_SYSTEM,
                matched_signals=("shared purpose",),
                reasoning="invalid",
                assessed_at=datetime.now(timezone.utc),
            )

    def test_aggregate_kind_requires_signals(self):
        with pytest.raises(ValueError, match="requires matched_signals"):
            AggregationAssessment(
                aggregate_id="agg-3440",
                component_system_ids=("sys-a", "sys-b"),
                kind=AggregationKind.AGENTIC_AGGREGATE,
                matched_signals=(),
                reasoning="invalid",
                assessed_at=datetime.now(timezone.utc),
            )


class TestAggregationClassifier:
    @pytest.fixture
    def classifier(self):
        return AggregationClassifier()

    def test_complex_system_detected(self, classifier):
        result = classifier.classify(
            aggregate_id="agg-001",
            component_system_ids=("triage-bot", "decision-engine"),
            combined_descriptor=(
                "The triage bot and the decision engine share a common purpose "
                "and the combined output feeds into the credit decision."
            ),
        )

        assert result.kind == AggregationKind.COMPLEX_SYSTEM
        assert result.component_system_ids == ("triage-bot", "decision-engine")
        assert any("purpose" in s for s in result.matched_signals)
        assert "complex system" in result.reasoning.lower()

    def test_split_architecture_circumvention_detected(self, classifier):
        result = classifier.classify(
            aggregate_id="agg-002",
            component_system_ids=("scorer-1", "scorer-2", "scorer-3"),
            combined_descriptor=(
                "Each component is described as below threshold and the "
                "high-risk creditworthiness assessment was decomposed across "
                "the three subsystems."
            ),
        )

        assert result.kind == AggregationKind.SPLIT_ARCHITECTURE_CIRCUMVENTION
        assert "below threshold" in result.matched_signals
        assert "decomposed" in result.matched_signals
        assert "creditworthiness" in " ".join(result.matched_signals)

    def test_agentic_aggregate_detected(self, classifier):
        result = classifier.classify(
            aggregate_id="agg-003",
            component_system_ids=("planner", "actor", "verifier"),
            combined_descriptor=(
                "An autonomous agent orchestrates linked actions across the "
                "planner, actor, and verifier to make a recruitment selection."
            ),
        )

        assert result.kind == AggregationKind.AGENTIC_AGGREGATE
        assert "autonomous agent" in result.matched_signals
        assert "linked actions" in result.matched_signals
        assert "recruitment" in " ".join(result.matched_signals)

    def test_agentic_outranks_split_when_both_present(self, classifier):
        result = classifier.classify(
            aggregate_id="agg-004",
            component_system_ids=("planner", "scorer"),
            combined_descriptor=(
                "A multi-agent system with linked actions; the underlying "
                "credit scoring is decomposed across components below threshold."
            ),
        )

        assert result.kind == AggregationKind.AGENTIC_AGGREGATE

    def test_single_component_returns_standalone(self, classifier):
        result = classifier.classify(
            aggregate_id="agg-005",
            component_system_ids=("only-one",),
            combined_descriptor="Multi-agent system with shared purpose.",
        )

        assert result.kind == AggregationKind.STANDALONE
        assert "single" in result.reasoning.lower() or "standalone" in result.reasoning.lower()

    def test_no_signals_returns_standalone(self, classifier):
        result = classifier.classify(
            aggregate_id="agg-006",
            component_system_ids=("sys-a", "sys-b"),
            combined_descriptor="Two unrelated systems used independently by different teams.",
        )

        assert result.kind == AggregationKind.STANDALONE

    def test_weak_split_signal_without_high_risk_returns_unknown(self, classifier):
        result = classifier.classify(
            aggregate_id="agg-007",
            component_system_ids=("sys-a", "sys-b"),
            combined_descriptor=(
                "The workload was decomposed across two subsystems for engineering reasons."
            ),
        )

        assert result.kind == AggregationKind.UNKNOWN
        assert "insufficient" in result.reasoning.lower()

    def test_convenience_function(self):
        result = classify_aggregation(
            aggregate_id="agg-008",
            component_system_ids=("a", "b"),
            combined_descriptor=(
                "Components share a combined purpose that feeds into the hiring decision."
            ),
        )

        assert result.kind == AggregationKind.COMPLEX_SYSTEM

    def test_empty_aggregate_id_raises(self, classifier):
        with pytest.raises(ValueError, match="aggregate_id is required"):
            classifier.classify(
                aggregate_id="",
                component_system_ids=("a", "b"),
                combined_descriptor="something",
            )

    def test_empty_descriptor_raises(self, classifier):
        with pytest.raises(ValueError, match="combined_descriptor is required"):
            classifier.classify(
                aggregate_id="agg-009",
                component_system_ids=("a", "b"),
                combined_descriptor="",
            )

    def test_blank_component_ids_rejected(self, classifier):
        with pytest.raises(ValueError, match="component_system_ids"):
            classifier.classify(
                aggregate_id="agg-010",
                component_system_ids=("a", ""),
                combined_descriptor="something",
            )
