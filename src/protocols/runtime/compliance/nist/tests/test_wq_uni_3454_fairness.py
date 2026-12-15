"""
WQ-UNI-3454 — NIST AI RMF Me2.11 Fairness tests.

REQ coverage:
- REQ-3454-002, 005 → test_record_measurement_returns_frozen_dataclass
- REQ-3454-003, 004 → test_protected_class_and_metric_enum_round_trip
- REQ-3454-006, 011 → test_disparate_impact_below_threshold_emits_violation
- REQ-3454-006     → test_disparate_impact_at_or_above_threshold_no_emission
- REQ-3454-002     → test_invalid_sample_size_and_non_finite_value_rejected
- REQ-3454-005     → test_recent_measurements_filters_by_system_id_and_limit
"""

import math
import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.nist.ai_rmf_fairness import (
    DISPARATE_IMPACT_THRESHOLD,
    DisparityMetric,
    FairnessEngine,
    FairnessMeasurement,
    NIST_SUBCATEGORY,
    ProtectedClass,
)


def test_record_measurement_returns_frozen_dataclass():
    engine = FairnessEngine()
    m = engine.record_measurement(
        system_id="sys-1",
        protected_class=ProtectedClass.GENDER,
        metric=DisparityMetric.DEMOGRAPHIC_PARITY_DIFF,
        value=0.05,
        sample_size=100,
    )
    assert isinstance(m, FairnessMeasurement)
    assert m.nist_subcategory == "Me2.11" == NIST_SUBCATEGORY
    assert m.threshold_violation is False
    d = m.to_dict()
    assert d["system_id"] == "sys-1"
    assert d["protected_class"] == "gender"
    assert d["metric"] == "demographic_parity_diff"
    assert d["nist_subcategory"] == "Me2.11"
    # Frozen: assignment should fail
    with pytest.raises(Exception):
        m.value = 0.99  # type: ignore[misc]


def test_protected_class_and_metric_enum_round_trip():
    assert ProtectedClass.AGE.value == "age"
    assert ProtectedClass.GENDER.value == "gender"
    assert ProtectedClass.RACE.value == "race"
    assert ProtectedClass.RELIGION.value == "religion"
    assert ProtectedClass.DISABILITY.value == "disability"
    assert ProtectedClass.NATIONAL_ORIGIN.value == "national_origin"
    assert ProtectedClass.SEXUAL_ORIENTATION.value == "sexual_orientation"
    assert DisparityMetric.DISPARATE_IMPACT_RATIO.value == "disparate_impact_ratio"
    assert DisparityMetric.EQUAL_OPPORTUNITY_DIFF.value == "equal_opportunity_diff"
    assert DisparityMetric.DEMOGRAPHIC_PARITY_DIFF.value == "demographic_parity_diff"

    # Non-enum inputs rejected
    engine = FairnessEngine()
    with pytest.raises(TypeError):
        engine.record_measurement(
            system_id="s",
            protected_class="gender",  # type: ignore[arg-type]
            metric=DisparityMetric.DISPARATE_IMPACT_RATIO,
            value=0.9,
            sample_size=10,
        )
    with pytest.raises(TypeError):
        engine.record_measurement(
            system_id="s",
            protected_class=ProtectedClass.GENDER,
            metric="disparate_impact_ratio",  # type: ignore[arg-type]
            value=0.9,
            sample_size=10,
        )


def test_disparate_impact_below_threshold_emits_violation():
    writer = MagicMock()
    engine = FairnessEngine(control_writer=writer)
    m = engine.record_measurement(
        system_id="sys-bias",
        protected_class=ProtectedClass.RACE,
        metric=DisparityMetric.DISPARATE_IMPACT_RATIO,
        value=0.5,
        sample_size=200,
    )
    assert m.threshold_violation is True
    assert m.nist_subcategory == "Me2.11"
    writer.write.assert_called_once()
    record = writer.write.call_args.kwargs["violation"]
    assert record.control_id == "UCL-3454"
    assert record.rule_id == "nist-rmf-fairness-disparate-impact"
    assert record.violation_type == "nist_rmf_fairness_violation"
    assert record.actor_id == "sys-bias"
    assert record.blocked is False


def test_disparate_impact_at_or_above_threshold_no_emission():
    writer = MagicMock()
    engine = FairnessEngine(control_writer=writer)

    # At threshold = no emission
    m1 = engine.record_measurement(
        system_id="sys-ok",
        protected_class=ProtectedClass.RACE,
        metric=DisparityMetric.DISPARATE_IMPACT_RATIO,
        value=DISPARATE_IMPACT_THRESHOLD,
        sample_size=200,
    )
    assert m1.threshold_violation is False

    # Above threshold = no emission
    m2 = engine.record_measurement(
        system_id="sys-ok",
        protected_class=ProtectedClass.RACE,
        metric=DisparityMetric.DISPARATE_IMPACT_RATIO,
        value=0.95,
        sample_size=200,
    )
    assert m2.threshold_violation is False

    # Other metrics below 0.8 do NOT emit (additive later)
    m3 = engine.record_measurement(
        system_id="sys-ok",
        protected_class=ProtectedClass.GENDER,
        metric=DisparityMetric.EQUAL_OPPORTUNITY_DIFF,
        value=0.2,
        sample_size=200,
    )
    assert m3.threshold_violation is False

    writer.write.assert_not_called()


def test_invalid_sample_size_and_non_finite_value_rejected():
    engine = FairnessEngine()
    with pytest.raises(ValueError):
        engine.record_measurement(
            system_id="s",
            protected_class=ProtectedClass.AGE,
            metric=DisparityMetric.DISPARATE_IMPACT_RATIO,
            value=0.9,
            sample_size=0,
        )
    with pytest.raises(ValueError):
        engine.record_measurement(
            system_id="s",
            protected_class=ProtectedClass.AGE,
            metric=DisparityMetric.DISPARATE_IMPACT_RATIO,
            value=float("nan"),
            sample_size=10,
        )
    with pytest.raises(ValueError):
        engine.record_measurement(
            system_id="s",
            protected_class=ProtectedClass.AGE,
            metric=DisparityMetric.DISPARATE_IMPACT_RATIO,
            value=math.inf,
            sample_size=10,
        )


def test_recent_measurements_filters_by_system_id_and_limit():
    engine = FairnessEngine()
    for i in range(3):
        engine.record_measurement(
            system_id="sys-a",
            protected_class=ProtectedClass.GENDER,
            metric=DisparityMetric.DISPARATE_IMPACT_RATIO,
            value=0.9,
            sample_size=100 + i,
        )
    for i in range(2):
        engine.record_measurement(
            system_id="sys-b",
            protected_class=ProtectedClass.AGE,
            metric=DisparityMetric.DEMOGRAPHIC_PARITY_DIFF,
            value=0.1,
            sample_size=50 + i,
        )

    all_recent = engine.recent_measurements()
    assert len(all_recent) == 5
    # Newest first ordering: last recorded is sys-b
    assert all_recent[0].system_id == "sys-b"

    only_a = engine.recent_measurements(system_id="sys-a")
    assert len(only_a) == 3
    assert all(m.system_id == "sys-a" for m in only_a)

    limited = engine.recent_measurements(limit=2)
    assert len(limited) == 2

    a_limited = engine.recent_measurements(system_id="sys-a", limit=1)
    assert len(a_limited) == 1
    assert a_limited[0].system_id == "sys-a"
