"""WQ-299: Bias & Fairness Monitoring + Remediation Loop — QA tests.

Validates:
- Bias metrics are computed from group_counts
- disparity_ratio = max_rate / min_rate
- Threshold breaches are detected
- BiasAlert is generated on threshold breach
- Remediation actions are triggered
- Bias data is included in outputs (to_dict)
- No demographic data required (any group_attribute works)
- No fairness model enforcement (detection only)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.protocols.runtime.governance.bias_monitor import (
    DEFAULT_DISPARITY_THRESHOLD,
    BiasAlert,
    BiasMetric,
    BiasMetricStore,
    compute_bias_metric,
    trigger_remediation,
)


# ---------------------------------------------------------------------------
# compute_bias_metric
# ---------------------------------------------------------------------------

class TestComputeBiasMetric:
    def test_basic_computation(self):
        m = compute_bias_metric(
            workflow_id="wf-001",
            group_attribute="outcome_type",
            group_counts={"approved": 80, "denied": 20},
            threshold=2.0,
        )
        assert m.workflow_id == "wf-001"
        assert m.group_attribute == "outcome_type"
        assert m.sample_size == 100

    def test_group_rates_sum_to_one(self):
        m = compute_bias_metric(
            workflow_id="wf-001",
            group_attribute="outcome_type",
            group_counts={"approved": 60, "denied": 40},
        )
        total_rate = sum(m.group_rates.values())
        assert abs(total_rate - 1.0) < 1e-9

    def test_disparity_ratio_equal_groups(self):
        m = compute_bias_metric(
            workflow_id="wf-001",
            group_attribute="type",
            group_counts={"A": 50, "B": 50},
        )
        assert m.disparity_ratio == pytest.approx(1.0)
        assert m.threshold_breached is False

    def test_disparity_ratio_two_to_one(self):
        # A:60, B:30, C:10 — rates 0.6, 0.3, 0.1 — ratio = 0.6/0.1 = 6.0
        m = compute_bias_metric(
            workflow_id="wf-001",
            group_attribute="category",
            group_counts={"A": 60, "B": 30, "C": 10},
            threshold=2.0,
        )
        assert m.disparity_ratio == pytest.approx(6.0)
        assert m.threshold_breached is True

    def test_threshold_exactly_met_is_breached(self):
        # disparity_ratio == threshold should be considered breached
        m = compute_bias_metric(
            workflow_id="wf-001",
            group_attribute="type",
            group_counts={"A": 200, "B": 100},
            threshold=2.0,
        )
        # rates: 0.667, 0.333 => ratio = 0.667/0.333 ≈ 2.0
        assert m.threshold_breached is True

    def test_below_threshold_not_breached(self):
        m = compute_bias_metric(
            workflow_id="wf-001",
            group_attribute="type",
            group_counts={"A": 55, "B": 45},
            threshold=2.0,
        )
        assert m.threshold_breached is False

    def test_empty_group_counts_raises(self):
        with pytest.raises(ValueError):
            compute_bias_metric("wf-001", "type", {})

    def test_zero_sample_size_raises(self):
        with pytest.raises(ValueError):
            compute_bias_metric("wf-001", "type", {"A": 0, "B": 0})

    def test_no_demographic_data_required(self):
        """Any group_attribute should work — no protected class needed."""
        m = compute_bias_metric(
            workflow_id="wf-001",
            group_attribute="region",
            group_counts={"north": 100, "south": 50},
        )
        assert m.group_attribute == "region"
        assert "north" in m.group_rates

    def test_metric_has_metric_id(self):
        m = compute_bias_metric("wf-001", "type", {"A": 10, "B": 5})
        assert m.metric_id.startswith("bm_")

    def test_custom_threshold(self):
        m = compute_bias_metric("wf-001", "type", {"A": 100, "B": 10}, threshold=5.0)
        # ratio = 100/10 = 10.0 >= 5.0
        assert m.threshold_breached is True
        assert m.threshold_value == 5.0


# ---------------------------------------------------------------------------
# BiasMetric serialization
# ---------------------------------------------------------------------------

class TestBiasMetricSerialization:
    def test_to_dict_has_required_keys(self):
        m = compute_bias_metric("wf-001", "type", {"A": 10, "B": 5})
        d = m.to_dict()
        for key in ["metric_id", "workflow_id", "computed_at", "group_attribute",
                    "group_counts", "group_rates", "disparity_ratio", "sample_size",
                    "threshold_breached", "threshold_value"]:
            assert key in d

    def test_from_dict_round_trip(self):
        m = compute_bias_metric("wf-001", "type", {"A": 10, "B": 5})
        d = m.to_dict()
        m2 = BiasMetric.from_dict(d)
        assert m2.metric_id == m.metric_id
        assert m2.disparity_ratio == pytest.approx(m.disparity_ratio)
        assert m2.threshold_breached == m.threshold_breached


# ---------------------------------------------------------------------------
# BiasMetricStore
# ---------------------------------------------------------------------------

class TestBiasMetricStore:
    def test_record_and_retrieve(self):
        store = BiasMetricStore()
        m = compute_bias_metric("wf-001", "type", {"A": 50, "B": 50})
        alert = store.record(m)
        assert alert is None  # no breach
        assert store.get_latest("wf-001") is not None

    def test_record_breach_generates_alert(self):
        store = BiasMetricStore()
        m = compute_bias_metric("wf-001", "type", {"A": 90, "B": 10}, threshold=2.0)
        alert = store.record(m)
        assert alert is not None
        assert isinstance(alert, BiasAlert)
        assert alert.workflow_id == "wf-001"
        assert alert.disparity_ratio == pytest.approx(m.disparity_ratio)

    def test_list_by_workflow_empty(self):
        store = BiasMetricStore()
        assert store.list_by_workflow("wf-nonexistent") == []

    def test_list_by_workflow_multiple(self):
        store = BiasMetricStore()
        m1 = compute_bias_metric("wf-001", "type", {"A": 50, "B": 50})
        m2 = compute_bias_metric("wf-001", "type", {"A": 60, "B": 40})
        store.record(m1)
        store.record(m2)
        results = store.list_by_workflow("wf-001")
        assert len(results) == 2

    def test_list_alerts_filtered_by_workflow(self):
        store = BiasMetricStore()
        m1 = compute_bias_metric("wf-001", "type", {"A": 90, "B": 10})
        m2 = compute_bias_metric("wf-002", "type", {"A": 90, "B": 10})
        store.record(m1)
        store.record(m2)
        alerts_wf1 = store.list_alerts("wf-001")
        assert len(alerts_wf1) == 1
        assert alerts_wf1[0].workflow_id == "wf-001"


# ---------------------------------------------------------------------------
# BiasAlert serialization
# ---------------------------------------------------------------------------

class TestBiasAlertSerialization:
    def test_to_dict_has_required_keys(self):
        alert = BiasAlert(
            metric_id="bm_test",
            workflow_id="wf-001",
            disparity_ratio=3.0,
            group_attribute="type",
        )
        d = alert.to_dict()
        for key in ["alert_id", "metric_id", "workflow_id", "disparity_ratio",
                    "group_attribute", "triggered_at", "remediation_triggered",
                    "remediation_ref"]:
            assert key in d

    def test_alert_id_prefix(self):
        alert = BiasAlert(
            metric_id="bm_test", workflow_id="wf-001",
            disparity_ratio=3.0, group_attribute="type",
        )
        assert alert.alert_id.startswith("ba_")


# ---------------------------------------------------------------------------
# trigger_remediation
# ---------------------------------------------------------------------------

class TestTriggerRemediation:
    def test_returns_remediation_ref(self):
        alert = BiasAlert(
            metric_id="bm_test", workflow_id="wf-001",
            disparity_ratio=3.0, group_attribute="type",
        )
        ref = trigger_remediation(alert)
        assert ref.startswith("rem_")

    def test_sets_remediation_triggered(self):
        alert = BiasAlert(
            metric_id="bm_test", workflow_id="wf-001",
            disparity_ratio=3.0, group_attribute="type",
        )
        assert alert.remediation_triggered is False
        trigger_remediation(alert)
        assert alert.remediation_triggered is True

    def test_sets_remediation_ref_on_alert(self):
        alert = BiasAlert(
            metric_id="bm_test", workflow_id="wf-001",
            disparity_ratio=3.0, group_attribute="type",
        )
        ref = trigger_remediation(alert)
        assert alert.remediation_ref == ref

    def test_calls_handler_with_alert(self):
        received = []
        def handler(a: BiasAlert):
            received.append(a)

        alert = BiasAlert(
            metric_id="bm_test", workflow_id="wf-001",
            disparity_ratio=3.0, group_attribute="type",
        )
        trigger_remediation(alert, handler=handler)
        assert len(received) == 1
        assert received[0] is alert

    def test_no_handler_does_not_raise(self):
        alert = BiasAlert(
            metric_id="bm_test", workflow_id="wf-001",
            disparity_ratio=3.0, group_attribute="type",
        )
        try:
            trigger_remediation(alert, handler=None)
        except Exception as e:
            pytest.fail(f"trigger_remediation raised unexpectedly: {e}")

    def test_does_not_execute_remediation_logic(self):
        """trigger_remediation fires the handler — it does not implement remediation itself."""
        executed = []
        def handler(a: BiasAlert):
            executed.append("handler_called")

        alert = BiasAlert(
            metric_id="bm_test", workflow_id="wf-001",
            disparity_ratio=3.0, group_attribute="type",
        )
        trigger_remediation(alert, handler=handler)
        # Handler is called (not executed by trigger_remediation itself)
        assert executed == ["handler_called"]
