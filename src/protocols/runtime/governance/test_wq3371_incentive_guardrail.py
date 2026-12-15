"""
WQ-UNI-3371 tests: Incentive Alignment and Metrics Guardrail.
"""

import pytest
from datetime import datetime, timezone
from src.protocols.runtime.governance.incentive_guardrail import (
    AntiMetricFamily,
    GuardrailSeverity,
    IncentiveGuardrailEvaluator,
    AntiMetricEntry,
    MetricGuardrailEvaluation,
    IncentiveAlignmentSignal,
)


class TestAntiMetricFamily:
    def test_four_families(self):
        assert len(AntiMetricFamily) == 4

    def test_values(self):
        assert AntiMetricFamily.THROUGHPUT_PRESSURE.value == "throughput_pressure"
        assert AntiMetricFamily.COSMETIC_COMPLIANCE.value == "cosmetic_compliance"
        assert AntiMetricFamily.RISK_SUPPRESSION.value == "risk_suppression"
        assert AntiMetricFamily.ENGAGEMENT_VOLUME.value == "engagement_volume"


class TestIncentiveGuardrailEvaluator:
    def test_banned_metric_detected(self):
        evaluator = IncentiveGuardrailEvaluator()
        evaluation = evaluator.evaluate_metric("decisions_per_reviewer")

        assert evaluation.risk_detected
        assert evaluation.severity == GuardrailSeverity.BLOCK.value
        assert "BANNED" in evaluation.recommendation

    def test_banned_compliance_score(self):
        evaluator = IncentiveGuardrailEvaluator()
        evaluation = evaluator.evaluate_metric("compliance_score")

        assert evaluation.risk_detected
        assert evaluation.severity == GuardrailSeverity.BLOCK.value
        assert evaluation.entry is not None

    def test_warn_metric(self):
        evaluator = IncentiveGuardrailEvaluator()
        evaluation = evaluator.evaluate_metric("approval_rate")

        assert evaluation.risk_detected
        assert evaluation.severity == GuardrailSeverity.WARN.value
        assert "CAUTION" in evaluation.recommendation

    def test_unknown_metric_no_risk(self):
        evaluator = IncentiveGuardrailEvaluator()
        evaluation = evaluator.evaluate_metric("total_api_calls")

        assert not evaluation.risk_detected
        assert evaluation.severity == GuardrailSeverity.INFO.value
        assert evaluation.entry is None

    def test_batch_evaluation(self):
        evaluator = IncentiveGuardrailEvaluator()
        results = evaluator.evaluate_batch([
            "decisions_per_reviewer",
            "approval_rate",
            "total_api_calls",
            "time_to_review",
        ])

        assert len(results) == 4
        assert results[0].risk_detected  # decisions_per_reviewer
        assert results[1].risk_detected  # approval_rate
        assert not results[2].risk_detected  # total_api_calls
        assert results[3].risk_detected  # time_to_review

    def test_get_banned_metrics(self):
        evaluator = IncentiveGuardrailEvaluator()
        banned = evaluator.get_banned_metrics()
        assert len(banned) >= 2
        metric_names = [m.metric_name for m in banned]
        assert "decisions_per_reviewer" in metric_names
        assert "compliance_score" in metric_names

    def test_get_metrics_by_family(self):
        evaluator = IncentiveGuardrailEvaluator()
        throughput = evaluator.get_metrics_by_family(AntiMetricFamily.THROUGHPUT_PRESSURE.value)

        assert len(throughput) >= 1
        names = [m.metric_name for m in throughput]
        assert "decisions_per_reviewer" in names
        assert "time_to_review" in names

    def test_register_custom_metric(self):
        evaluator = IncentiveGuardrailEvaluator()
        evaluator.register_custom_metric(
            metric_name="reviews_completed_per_hour",
            family=AntiMetricFamily.THROUGHPUT_PRESSURE.value,
            severity=GuardrailSeverity.WARN.value,
            risk_description="Rewards speed over quality",
            banned=False,
        )

        evaluation = evaluator.evaluate_metric("reviews_completed_per_hour")
        assert evaluation.risk_detected
        assert evaluation.severity == GuardrailSeverity.WARN.value

    def test_generate_signal_returns_signal(self):
        evaluator = IncentiveGuardrailEvaluator()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        signal = evaluator.generate_signal(
            metric_name="decisions_per_reviewer",
            description="Observed in team performance dashboard",
            source="dashboard_audit",
            now_fn=lambda: now,
        )

        assert signal is not None
        assert signal.metric_name == "decisions_per_reviewer"
        assert signal.severity == GuardrailSeverity.BLOCK.value
        assert signal.family == AntiMetricFamily.THROUGHPUT_PRESSURE.value

    def test_generate_signal_returns_none_for_safe_metric(self):
        evaluator = IncentiveGuardrailEvaluator()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        signal = evaluator.generate_signal(
            metric_name="total_api_calls",
            description="Observed in infrastructure dashboard",
            source="dashboard_audit",
            now_fn=lambda: now,
        )

        assert signal is None

    def test_list_registry(self):
        evaluator = IncentiveGuardrailEvaluator()
        registry = evaluator.list_registry()
        assert len(registry) >= 7

    def test_evaluate_batch_ordering(self):
        """Verify batch results correspond to input order."""
        evaluator = IncentiveGuardrailEvaluator()
        results = evaluator.evaluate_batch([
            "compliance_score",
            "unknown_metric",
        ])

        assert results[0].metric_name == "compliance_score"
        assert results[0].risk_detected
        assert results[1].metric_name == "unknown_metric"
        assert not results[1].risk_detected
