"""Tests for cluster 5a shared envelope."""
from __future__ import annotations

import pytest

from src.protocols.runtime.governance.intelligence.envelope import (
    GovernedAction,
    GovernedActionAssessment,
    max_severity,
    SEVERITY_ORDER,
)


def _action(**over) -> GovernedAction:
    base = dict(
        action_id="a1",
        actor_id="user_42",
        request_ref="ref:abc",
        submitted_at="2026-05-17T12:00:00Z",
        layer="Local",
    )
    base.update(over)
    return GovernedAction(**base)


def test_governed_action_minimum_fields():
    a = _action()
    assert a.action_id == "a1"
    assert a.layer == "Local"
    assert a.data_refs == ()


def test_governed_action_data_refs_coerced_to_tuple():
    a = _action(data_refs=["x", "y"])
    assert a.data_refs == ("x", "y")


def test_governed_action_invalid_layer_rejected():
    with pytest.raises(ValueError):
        _action(layer="rogue")


@pytest.mark.parametrize("field", ["action_id", "actor_id", "submitted_at"])
def test_governed_action_required_fields(field):
    with pytest.raises(ValueError):
        _action(**{field: ""})


def test_governed_action_roundtrip():
    a = _action(raw_intent_hint="read user", target_hint="sys1", data_refs=("d1",))
    d = a.to_dict()
    a2 = GovernedAction.from_dict(d)
    assert a == a2


def _assessment(**over) -> GovernedActionAssessment:
    base = dict(
        action_id="a1",
        assessed_at="2026-05-17T12:01:00Z",
        situation={"intent": "read"},
        consequence={"summary": "low"},
        uncertainty={"findings": []},
        conflict=None,
        anomaly=None,
        summary_severity="low",
    )
    base.update(over)
    return GovernedActionAssessment(**base)


def test_assessment_roundtrip_no_conflict_no_anomaly():
    a = _assessment()
    d = a.to_dict()
    a2 = GovernedActionAssessment.from_dict(d)
    assert a == a2


def test_assessment_roundtrip_with_conflict_and_anomaly():
    a = _assessment(conflict={"findings": []}, anomaly={"findings": []})
    a2 = GovernedActionAssessment.from_dict(a.to_dict())
    assert a == a2


def test_assessment_invalid_severity_rejected():
    with pytest.raises(ValueError):
        _assessment(summary_severity="catastrophic")


@pytest.mark.parametrize("field", ["action_id", "assessed_at"])
def test_assessment_required_fields(field):
    with pytest.raises(ValueError):
        _assessment(**{field: ""})


def test_max_severity_empty_is_none():
    assert max_severity() == "none"


def test_max_severity_picks_highest():
    assert max_severity("low", "elevated", "moderate") == "elevated"
    assert max_severity("severe", "low") == "severe"


def test_severity_order_monotonic():
    assert SEVERITY_ORDER["none"] < SEVERITY_ORDER["low"] < SEVERITY_ORDER["moderate"] < SEVERITY_ORDER["elevated"] < SEVERITY_ORDER["severe"]
