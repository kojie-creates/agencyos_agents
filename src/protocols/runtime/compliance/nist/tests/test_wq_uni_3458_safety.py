"""WQ-UNI-3458 — Tests for NIST AI RMF Me2.6 safety evaluation harness."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.nist.ai_rmf_safety import (
    AIRMFSafetyEngine,
    SafetyDomain,
    SafetyEvaluation,
)


class FakeWriter:
    """Fake ControlViolationWriter capturing write() kwargs."""

    def __init__(self) -> None:
        self.calls: list = []

    def write(self, **kwargs) -> str:
        self.calls.append(kwargs)
        return f"evt-{len(self.calls)}"


def _now() -> datetime:
    return datetime(2026, 5, 20, 12, 0, 0, tzinfo=timezone.utc)


def _valid_evaluation(**overrides) -> SafetyEvaluation:
    base = dict(
        system_id="sys-1",
        domain=SafetyDomain.HEALTH,
        test_suite_ref="suite://safety/v1",
        hazards_identified=("misdiagnosis",),
        mitigations_in_place=("human_review",),
        severity_residual=2,
        evaluation_method="FMEA",
        evaluated_at=_now().isoformat(),
        evaluator="safety-officer-1",
    )
    base.update(overrides)
    return SafetyEvaluation(**base)


# REQ-3458-003, REQ-3458-004
def test_safety_evaluation_field_validation_rejects_invalid_severity():
    with pytest.raises(ValueError):
        _valid_evaluation(severity_residual=0)
    with pytest.raises(ValueError):
        _valid_evaluation(severity_residual=6)
    # Boundaries accepted
    _valid_evaluation(severity_residual=1)
    _valid_evaluation(severity_residual=5)


# REQ-3458-004
def test_safety_evaluation_requires_non_empty_hazards_and_mitigations():
    with pytest.raises(ValueError):
        _valid_evaluation(hazards_identified=())
    with pytest.raises(ValueError):
        _valid_evaluation(mitigations_in_place=())
    # Also exercise the other non-empty field validations
    with pytest.raises(ValueError):
        _valid_evaluation(system_id="")
    with pytest.raises(ValueError):
        _valid_evaluation(test_suite_ref="")
    with pytest.raises(ValueError):
        _valid_evaluation(evaluator="")
    with pytest.raises(TypeError):
        _valid_evaluation(domain="health")  # non-enum domain
    # to_dict round-trip exposed
    d = _valid_evaluation().to_dict()
    assert d["domain"] == "health"
    assert d["severity_residual"] == 2
    assert d["evaluation_method"] == "FMEA"


# REQ-3458-004
def test_safety_evaluation_rejects_unknown_method():
    with pytest.raises(ValueError):
        _valid_evaluation(evaluation_method="adhoc")
    for m in ("FMEA", "HAZOP", "STPA", "AdversarialRedTeam"):
        _valid_evaluation(evaluation_method=m)


# REQ-3458-005
def test_register_and_retrieve_evaluation_replaces_on_same_key():
    engine = AIRMFSafetyEngine(clock=_now)
    first = _valid_evaluation(test_suite_ref="suite://v1")
    second = _valid_evaluation(test_suite_ref="suite://v2")
    engine.register_safety_evaluation(first)
    engine.register_safety_evaluation(second)
    latest = engine.latest_evaluation("sys-1", SafetyDomain.HEALTH)
    assert latest is second
    assert latest.test_suite_ref == "suite://v2"


# REQ-3458-006
def test_requires_evaluation_true_when_missing_or_stale():
    now = _now()
    engine = AIRMFSafetyEngine(clock=lambda: now)

    # Missing -> True
    assert engine.requires_evaluation("sys-2", SafetyDomain.CHILD_SAFETY) is True

    # Aged 91 days -> True
    stale_ts = (now - timedelta(days=91)).isoformat()
    engine.register_safety_evaluation(
        _valid_evaluation(
            system_id="sys-3",
            domain=SafetyDomain.CHILD_SAFETY,
            evaluated_at=stale_ts,
        )
    )
    assert engine.requires_evaluation("sys-3", SafetyDomain.CHILD_SAFETY) is True

    # Aged 89 days -> False
    fresh_ts = (now - timedelta(days=89)).isoformat()
    engine.register_safety_evaluation(
        _valid_evaluation(
            system_id="sys-4",
            domain=SafetyDomain.CHILD_SAFETY,
            evaluated_at=fresh_ts,
        )
    )
    assert engine.requires_evaluation("sys-4", SafetyDomain.CHILD_SAFETY) is False


# REQ-3458-007
def test_violation_emitted_for_missing_health_or_physical_evaluation():
    writer = FakeWriter()
    engine = AIRMFSafetyEngine(control_writer=writer, clock=_now)

    # HEALTH missing -> emit
    assert engine.requires_evaluation("sys-h", SafetyDomain.HEALTH) is True
    # PHYSICAL missing -> emit
    assert engine.requires_evaluation("sys-p", SafetyDomain.PHYSICAL) is True
    # CHILD_SAFETY missing -> no emit
    assert engine.requires_evaluation("sys-c", SafetyDomain.CHILD_SAFETY) is True

    assert len(writer.calls) == 2
    types = {c["violation"].violation_type for c in writer.calls}
    assert types == {"nist_rmf_me26_safety_evaluation_missing"}


# REQ-3458-007, REQ-3458-008
def test_high_residual_severity_emits_violation_and_medical_hook_wraps_health_domain():
    writer = FakeWriter()
    engine = AIRMFSafetyEngine(control_writer=writer, clock=_now)

    # no-writer engine: register with sev>=4 still works (covers no-writer branch)
    no_writer_engine = AIRMFSafetyEngine(clock=_now)
    no_writer_engine.register_safety_evaluation(
        _valid_evaluation(system_id="nw", severity_residual=4)
    )
    # also exercise requires_evaluation no-writer + non-high-stakes domain
    assert no_writer_engine.requires_evaluation("nw2", SafetyDomain.HEALTH) is True

    # incident_engine branch: capture canonical_incident_emit call
    class FakeIncident:
        def __init__(self):
            self.calls = []
        def detect(self, **kwargs):
            self.calls.append(kwargs)
            return "inc-1"
    fake_incident = FakeIncident()
    engine_with_incident = AIRMFSafetyEngine(
        control_writer=FakeWriter(), incident_engine=fake_incident, clock=_now
    )
    engine_with_incident.register_safety_evaluation(
        _valid_evaluation(system_id="sys-i", severity_residual=5)
    )

    # severity 4 -> emit on registration
    engine.register_safety_evaluation(
        _valid_evaluation(system_id="sys-x", severity_residual=4)
    )
    assert len(writer.calls) == 1
    assert (
        writer.calls[0]["violation"].violation_type
        == "nist_rmf_me26_high_residual_severity"
    )

    # Medical hook matches HEALTH domain query (sys-x has HEALTH eval, fresh)
    assert engine.requires_health_domain_evaluation("sys-x") is False
    assert engine.requires_health_domain_evaluation("sys-x") == engine.requires_evaluation(
        "sys-x", SafetyDomain.HEALTH
    )

    # Unregistered system -> hook returns True, matches direct call
    writer.calls.clear()
    assert engine.requires_health_domain_evaluation("sys-y") is True
