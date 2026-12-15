"""WQ-UNI-3456 — Tests for NIST AI RMF M5.1 + M5.2 harm assessment engine."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.nist.ai_rmf_harm_assessment import (
    EngagementMethod,
    HarmAssessment,
    HarmAssessmentEngine,
    HarmCategory,
    ImpactedCommunityRegister,
)


class FakeWriter:
    """Fake ControlViolationWriter capturing write() kwargs."""

    def __init__(self) -> None:
        self.calls: list = []

    def write(self, **kwargs) -> str:
        self.calls.append(kwargs)
        return f"evt-{len(self.calls)}"


def _ts() -> datetime:
    return datetime(2026, 5, 20, 12, 0, 0, tzinfo=timezone.utc)


def _valid_assessment(**overrides) -> HarmAssessment:
    base = dict(
        system_id="sys-1",
        category=HarmCategory.FINANCIAL,
        likelihood=0.4,
        magnitude=3,
        affected_population_estimate=100,
        foreseeability_evidence=("incident_report_2025",),
        assessed_at=_ts(),
        assessor="risk-officer-1",
        mitigation_reference=None,
    )
    base.update(overrides)
    return HarmAssessment(**base)


def _valid_community(**overrides) -> ImpactedCommunityRegister:
    base = dict(
        system_id="sys-1",
        community_name="patients-group",
        engagement_method=EngagementMethod.PARTNERSHIP,
        engagement_date=_ts(),
        feedback_summary="quarterly partnership review",
    )
    base.update(overrides)
    return ImpactedCommunityRegister(**base)


# 1. REQ-3456-002, 005 ---------------------------------------------------------

def test_harm_assessment_valid_construction():
    a = _valid_assessment(likelihood=0.6, magnitude=4)
    assert a.system_id == "sys-1"
    assert a.category == HarmCategory.FINANCIAL
    assert a.likelihood == 0.6
    assert a.magnitude == 4
    assert a.affected_population_estimate == 100
    assert a.foreseeability_evidence == ("incident_report_2025",)
    assert a.assessor == "risk-officer-1"
    assert a.mitigation_reference is None
    assert a.risk_score() == pytest.approx(0.6 * 4)
    d = a.to_dict()
    assert d["category"] == "financial"
    assert d["risk_score"] == pytest.approx(2.4)
    assert d["is_mitigated"] is False
    # boundary values
    a_low = _valid_assessment(likelihood=0.0, magnitude=1)
    assert a_low.risk_score() == 0.0
    a_high = _valid_assessment(likelihood=1.0, magnitude=5)
    assert a_high.risk_score() == 5.0


# 2. REQ-3456-005 --------------------------------------------------------------

@pytest.mark.parametrize(
    "overrides",
    [
        {"likelihood": -0.1},
        {"likelihood": 1.1},
        {"magnitude": 0},
        {"magnitude": 6},
        {"foreseeability_evidence": tuple()},
        {"assessed_at": datetime(2026, 5, 20, 12, 0, 0)},  # naive
        {"system_id": "   "},
    ],
)
def test_harm_assessment_validation_rejects_bad_domains(overrides):
    with pytest.raises(ValueError):
        _valid_assessment(**overrides)


def test_harm_assessment_additional_validation_paths():
    # NaN likelihood
    with pytest.raises(ValueError):
        _valid_assessment(likelihood=float("nan"))
    # likelihood wrong type
    with pytest.raises(ValueError):
        _valid_assessment(likelihood="0.5")  # type: ignore[arg-type]
    # likelihood bool
    with pytest.raises(ValueError):
        _valid_assessment(likelihood=True)  # type: ignore[arg-type]
    # magnitude bool
    with pytest.raises(ValueError):
        _valid_assessment(magnitude=True)  # type: ignore[arg-type]
    # magnitude wrong type
    with pytest.raises(ValueError):
        _valid_assessment(magnitude="3")  # type: ignore[arg-type]
    # affected_population_estimate negative
    with pytest.raises(ValueError):
        _valid_assessment(affected_population_estimate=-1)
    # affected_population_estimate wrong type
    with pytest.raises(ValueError):
        _valid_assessment(affected_population_estimate=1.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        _valid_assessment(affected_population_estimate=True)  # type: ignore[arg-type]
    # foreseeability_evidence wrong type
    with pytest.raises(ValueError):
        _valid_assessment(foreseeability_evidence=["x"])  # type: ignore[arg-type]
    # foreseeability_evidence empty-string entry
    with pytest.raises(ValueError):
        _valid_assessment(foreseeability_evidence=("  ",))
    # assessed_at wrong type
    with pytest.raises(ValueError):
        _valid_assessment(assessed_at="2026-05-20")  # type: ignore[arg-type]
    # category wrong type
    with pytest.raises(ValueError):
        _valid_assessment(category="physical")  # type: ignore[arg-type]
    # assessor empty
    with pytest.raises(ValueError):
        _valid_assessment(assessor="")
    # mitigation_reference wrong type
    with pytest.raises(ValueError):
        _valid_assessment(mitigation_reference=123)  # type: ignore[arg-type]
    # system_id wrong type
    with pytest.raises(ValueError):
        _valid_assessment(system_id=42)  # type: ignore[arg-type]


# 3. REQ-3456-004 --------------------------------------------------------------

def test_risk_score_and_high_risk_threshold():
    a_high = _valid_assessment(likelihood=0.9, magnitude=5)
    assert a_high.risk_score() == pytest.approx(4.5)
    assert a_high.is_high_risk() is True

    a_low = _valid_assessment(likelihood=0.5, magnitude=4)
    assert a_low.risk_score() == pytest.approx(2.0)
    assert a_low.is_high_risk() is False

    # Exactly at threshold
    a_boundary = _valid_assessment(likelihood=0.8, magnitude=5)
    assert a_boundary.risk_score() == pytest.approx(4.0)
    assert a_boundary.is_high_risk() is True


# 4. REQ-3456-003, 005 ---------------------------------------------------------

def test_impacted_community_register_validation():
    r = _valid_community()
    assert r.is_engaged() is True
    assert r.to_dict()["engagement_method"] == "partnership"

    # NONE method with non-empty summary allowed
    r_none = _valid_community(
        engagement_method=EngagementMethod.NONE, feedback_summary="n/a"
    )
    assert r_none.is_engaged() is False

    # NONE with empty summary also allowed
    r_none_empty = _valid_community(
        engagement_method=EngagementMethod.NONE, feedback_summary=""
    )
    assert r_none_empty.is_engaged() is False

    # non-NONE with empty summary rejected
    with pytest.raises(ValueError):
        _valid_community(
            engagement_method=EngagementMethod.SURVEY, feedback_summary="  "
        )

    # Naive engagement_date rejected
    with pytest.raises(ValueError):
        _valid_community(engagement_date=datetime(2026, 5, 20, 12, 0, 0))

    # community_name empty
    with pytest.raises(ValueError):
        _valid_community(community_name="")
    # system_id empty
    with pytest.raises(ValueError):
        _valid_community(system_id="")
    # engagement_method wrong type
    with pytest.raises(ValueError):
        _valid_community(engagement_method="survey")  # type: ignore[arg-type]
    # engagement_date wrong type
    with pytest.raises(ValueError):
        _valid_community(engagement_date="2026-05-20")  # type: ignore[arg-type]
    # feedback_summary wrong type
    with pytest.raises(ValueError):
        _valid_community(feedback_summary=None)  # type: ignore[arg-type]


# 5. REQ-3456-006 --------------------------------------------------------------

def test_high_risk_unmitigated_emits_violation():
    writer = FakeWriter()
    engine = HarmAssessmentEngine(control_writer=writer)
    # Provide engagement to isolate the M5.1 trigger
    engine.register_community(_valid_community())
    engine.record_assessment(
        _valid_assessment(
            category=HarmCategory.FINANCIAL,
            likelihood=0.9,
            magnitude=5,
            mitigation_reference=None,
        )
    )
    result = engine.evaluate("sys-1")
    assert result.clean is False
    assert len(result.high_risk_unmitigated) == 1
    assert len(writer.calls) == 1
    call = writer.calls[0]
    assert call["violation"].rule_id == "nist-rmf-m5.1-unmitigated-high-risk"
    assert call["violation"].control_id == "UCL-051"
    assert call["violation"].actor_id == "sys-1"
    assert call["trace_id"].startswith("harm-violation-")


# 6. REQ-3456-006 --------------------------------------------------------------

@pytest.mark.parametrize(
    "cat", [HarmCategory.PHYSICAL, HarmCategory.LIBERTY_AUTONOMY]
)
def test_physical_or_liberty_harm_without_engagement_emits_violation(cat):
    writer = FakeWriter()
    engine = HarmAssessmentEngine(control_writer=writer)
    engine.record_assessment(
        _valid_assessment(
            category=cat,
            likelihood=0.2,
            magnitude=2,
            mitigation_reference="MIT-1",
        )
    )
    # No community at all
    result = engine.evaluate("sys-1")
    assert result.clean is False
    assert cat in result.missing_engagement_categories
    assert len(writer.calls) == 1
    assert (
        writer.calls[0]["violation"].rule_id
        == "nist-rmf-m5.2-missing-engagement"
    )

    # With community present but engagement_method=NONE → still missing
    writer2 = FakeWriter()
    engine2 = HarmAssessmentEngine(control_writer=writer2)
    engine2.record_assessment(
        _valid_assessment(
            category=cat,
            likelihood=0.2,
            magnitude=2,
            mitigation_reference="MIT-1",
        )
    )
    engine2.register_community(
        _valid_community(
            engagement_method=EngagementMethod.NONE,
            feedback_summary="",
        )
    )
    result2 = engine2.evaluate("sys-1")
    assert result2.clean is False
    assert len(writer2.calls) == 1
    assert (
        writer2.calls[0]["violation"].rule_id
        == "nist-rmf-m5.2-missing-engagement"
    )


# 7. REQ-3456-006, 007 ---------------------------------------------------------

def test_clean_path_emits_nothing():
    writer = FakeWriter()
    engine = HarmAssessmentEngine(control_writer=writer)
    engine.record_assessment(
        _valid_assessment(
            category=HarmCategory.PHYSICAL,
            likelihood=0.2,
            magnitude=2,
            mitigation_reference="MIT-42",
        )
    )
    engine.register_community(
        _valid_community(engagement_method=EngagementMethod.PARTNERSHIP)
    )
    result = engine.evaluate("sys-1")
    assert result.clean is True
    assert result.high_risk_unmitigated == ()
    assert result.missing_engagement_categories == ()
    assert writer.calls == []

    # NIST mapping symbol surface
    assert engine.SUBCATEGORY_M5_1 == "MAP-5.1"
    assert engine.SUBCATEGORY_M5_2 == "MAP-5.2"
    assert engine.UCL_CONTROL_ID == "UCL-051"
    assert engine.FRAMEWORK_ID == "NIST-AI-RMF"


# Extra coverage for engine surface ------------------------------------------

def test_engine_filters_by_system_and_type_checks():
    engine = HarmAssessmentEngine()  # no writer → emit no-op
    engine.record_assessment(
        _valid_assessment(system_id="sys-A", mitigation_reference="m")
    )
    engine.record_assessment(
        _valid_assessment(system_id="sys-B", mitigation_reference="m")
    )
    engine.register_community(_valid_community(system_id="sys-A"))
    engine.register_community(_valid_community(system_id="sys-B"))

    assert len(engine.assessments_for("sys-A")) == 1
    assert len(engine.communities_for("sys-B")) == 1

    # No writer → evaluate still returns coherent result without crash
    result = engine.evaluate("sys-A")
    assert result.clean is True

    # High-risk unmitigated path with no writer → no crash, not clean
    engine.record_assessment(
        _valid_assessment(
            system_id="sys-C",
            category=HarmCategory.PHYSICAL,
            likelihood=1.0,
            magnitude=5,
            mitigation_reference=None,
        )
    )
    r2 = engine.evaluate("sys-C")
    assert r2.clean is False
    assert len(r2.high_risk_unmitigated) == 1
    assert HarmCategory.PHYSICAL in r2.missing_engagement_categories

    # Type checks on record / register
    with pytest.raises(TypeError):
        engine.record_assessment("not-an-assessment")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        engine.register_community("not-a-register")  # type: ignore[arg-type]


def test_incident_engine_called_when_present():
    writer = FakeWriter()
    incidents: list = []

    class FakeIncident:
        pass

    fake_incident = FakeIncident()

    # Monkey-patch canonical_incident_emit at module scope
    import runtime.compliance.nist.ai_rmf_harm_assessment as mod

    original = mod.canonical_incident_emit

    def fake_emit(*, violation, engine):
        incidents.append((violation.rule_id, engine))

    mod.canonical_incident_emit = fake_emit
    try:
        engine = HarmAssessmentEngine(
            control_writer=writer, incident_engine=fake_incident
        )
        engine.record_assessment(
            _valid_assessment(
                category=HarmCategory.PHYSICAL,
                likelihood=1.0,
                magnitude=5,
                mitigation_reference=None,
            )
        )
        result = engine.evaluate("sys-1")
        assert result.clean is False
        # Two emits: M5.1 unmitigated + M5.2 missing engagement
        assert len(writer.calls) == 2
        assert len(incidents) == 2
        rule_ids = {i[0] for i in incidents}
        assert "nist-rmf-m5.1-unmitigated-high-risk" in rule_ids
        assert "nist-rmf-m5.2-missing-engagement" in rule_ids
    finally:
        mod.canonical_incident_emit = original
