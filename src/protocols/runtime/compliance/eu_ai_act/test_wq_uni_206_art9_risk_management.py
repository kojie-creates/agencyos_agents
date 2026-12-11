# coding: utf-8
# WQ-UNI-206
"""
Tests for EU AI Act Article 9 Risk Management System engine (WQ-UNI-206).

Tests cover:
    - All four lifecycle phases (identify, estimate, evaluate, mitigate)
    - Annex III binding via classify_and_admit()
    - Immutability: no delete, superseded_by is set correctly
    - consequence_owner validation: raises if invalid
    - Review trigger registration and firing
    - generate_package() produces valid ART9RiskManagementPackage
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.eu_ai_act.annex_iii_schema import (
    AnnexIIICategory,
    AnnexIIIClassificationResult,
)
from src.protocols.runtime.compliance.eu_ai_act.art9_risk_management import ART9RiskManagementEngine
from src.protocols.runtime.compliance.eu_ai_act.art9_risk_management_schema import (
    ART9RiskManagementPackage,
    RiskAssessment,
    RiskEntry,
    RiskManagementPhase,
)


# ---------------------------------------------------------------------------
# In-memory mock ImmutableEventLog for testing
# ---------------------------------------------------------------------------

class MockImmutableEventLog:
    """
    In-memory ImmutableEventLog mock for testing.

    Provides the minimal interface needed by ART9RiskManagementEngine:
        - append_event()
        - get_events()
    """

    def __init__(self) -> None:
        self._events: list = []
        self._lock = threading.Lock()

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
        ai_system_id: str = "test-system",
        event_id: str | None = None,
    ) -> str:
        import uuid as _uuid
        eid = event_id or str(_uuid.uuid4())
        from dataclasses import dataclass
        from datetime import datetime, timezone

        @dataclass(frozen=True)
        class _MockEventRecord:
            event_id: str
            trace_id: str
            turn_number: int
            sequence: int
            event_type: str
            payload: dict
            timestamp: str
            region: str
            jurisdiction: str

        record = _MockEventRecord(
            event_id=eid,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=dict(payload),
            timestamp=datetime.now(timezone.utc).isoformat(),
            region=region,
            jurisdiction=jurisdiction,
        )
        with self._lock:
            self._events.append(record)
        return eid

    def get_events(
        self,
        trace_id: str | None = None,
        org_id: str | None = None,
        workflow_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> list:
        with self._lock:
            events = list(self._events)
        if trace_id is not None:
            events = [e for e in events if e.trace_id == trace_id]
        if start_date is not None:
            events = [e for e in events if e.timestamp >= start_date]
        if end_date is not None:
            events = [e for e in events if e.timestamp <= end_date]
        return events


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def event_log():
    """Provide an in-memory mock ImmutableEventLog for testing."""
    return MockImmutableEventLog()


@pytest.fixture
def engine(event_log):
    """Provide a configured ART9RiskManagementEngine instance."""
    return ART9RiskManagementEngine(
        event_log=event_log,
        provider_name="Test Provider",
        system_id="test-system-001",
    )


# ---------------------------------------------------------------------------
# Helper builders
# ---------------------------------------------------------------------------

def make_classification_result(
    category: AnnexIIICategory,
    system_id: str = "test-system-001",
) -> AnnexIIIClassificationResult:
    """Build a valid AnnexIIIClassificationResult for the given category."""
    bullet_map = {
        AnnexIIICategory.BIOMETRIC: "Annex III(1)(a)",
        AnnexIIICategory.CRITICAL_INFRASTRUCTURE: "Annex III(2)",
        AnnexIIICategory.EDUCATION: "Annex III(3)(a)",
        AnnexIIICategory.EMPLOYMENT: "Annex III(4)(a)",
        AnnexIIICategory.ESSENTIAL_SERVICES: "Annex III(5)(a)",
        AnnexIIICategory.LAW_ENFORCEMENT: "Annex III(6)(a)",
        AnnexIIICategory.MIGRATION_ASYLUM: "Annex III(7)(a)",
        AnnexIIICategory.JUSTICE_DEMOCRATIC: "Annex III(8)(a)",
        AnnexIIICategory.NOT_HIGH_RISK: None,
        AnnexIIICategory.UNCLASSIFIABLE: None,
    }
    return AnnexIIIClassificationResult(
        system_id=system_id,
        category=category,
        bullet_ref=bullet_map.get(category),
        classification_basis=f"Test classification for {category.value}",
        evaluated_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# Tests: classify_and_admit()
# ---------------------------------------------------------------------------

class TestClassifyAndAdmit:
    def test_high_risk_annex_iii_category_returns_true(self, engine):
        """classify_and_admit() returns True for high-risk Annex III categories."""
        for category in [
            AnnexIIICategory.BIOMETRIC,
            AnnexIIICategory.EMPLOYMENT,
            AnnexIIICategory.CRITICAL_INFRASTRUCTURE,
            AnnexIIICategory.EDUCATION,
            AnnexIIICategory.LAW_ENFORCEMENT,
            AnnexIIICategory.MIGRATION_ASYLUM,
            AnnexIIICategory.JUSTICE_DEMOCRATIC,
            AnnexIIICategory.ESSENTIAL_SERVICES,
        ]:
            result = make_classification_result(category)
            assert engine.classify_and_admit(result) is True

    def test_not_high_risk_returns_false(self, engine):
        """classify_and_admit() returns False for NOT_HIGH_RISK category."""
        result = make_classification_result(AnnexIIICategory.NOT_HIGH_RISK)
        assert engine.classify_and_admit(result) is False

    def test_unclassifiable_returns_false(self, engine):
        """classify_and_admit() returns False for UNCLASSIFIABLE category."""
        result = make_classification_result(AnnexIIICategory.UNCLASSIFIABLE)
        assert engine.classify_and_admit(result) is False


# ---------------------------------------------------------------------------
# Tests: Phase 1 — identify_risk()
# ---------------------------------------------------------------------------

class TestIdentifyRisk:
    def test_returns_risk_entry(self, engine):
        """identify_risk() returns a RiskEntry."""
        entry = engine.identify_risk(
            description="Biased hiring recommendations due to skewed training data",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Engineering owns downstream bias remediation",
        )
        assert isinstance(entry, RiskEntry)
        assert entry.risk_id != ""
        assert entry.phase == RiskManagementPhase.IDENTIFICATION
        assert entry.likelihood == 0.0
        assert entry.severity == 0.0

    def test_consequence_owner_valid_role(self, engine):
        """identify_risk() accepts valid role names."""
        for role in ["Engineering", "QA-Tester", "Runtime-Truth-Keeper", "Product Steward"]:
            entry = engine.identify_risk(
                description="Test risk",
                annex_category=AnnexIIICategory.EDUCATION.value,
                consequence_owner=role,
                ownership_basis="Test basis",
            )
            assert entry.consequence_owner == role

    def test_consequence_owner_invalid_role_raises(self, engine):
        """identify_risk() raises ValueError for invalid role names."""
        with pytest.raises(ValueError, match="Invalid role"):
            engine.identify_risk(
                description="Test risk",
                annex_category=AnnexIIICategory.EDUCATION.value,
                consequence_owner="NotAValidRole",
                ownership_basis="Test basis",
            )

    def test_entry_hash_set(self, engine):
        """identify_risk() sets entry_hash on the returned entry."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EDUCATION.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        assert entry.entry_hash != ""
        assert len(entry.entry_hash) == 64  # SHA-256 hex

    def test_created_at_is_iso8601_utc(self, engine):
        """identify_risk() sets created_at to an ISO8601 UTC timestamp."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EDUCATION.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        # Should not raise
        datetime.fromisoformat(entry.created_at.replace("Z", "+00:00"))

    def test_emits_ucl_event(self, engine, event_log):
        """identify_risk() emits a risk_identified event to the ImmutableEventLog with consequence_owner as a first-class field."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        events = event_log.get_events()
        risk_event = next(e for e in events if e.event_type == "risk_identified")
        assert risk_event.payload["consequence_owner"] == entry.consequence_owner
        assert risk_event.payload["consequence_owner"] == "Engineering"


# ---------------------------------------------------------------------------
# Tests: Phase 2 — estimate_risk()
# ---------------------------------------------------------------------------

class TestEstimateRisk:
    def test_updates_likelihood_and_severity(self, engine):
        """estimate_risk() returns entry with estimated likelihood and severity."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        estimated = engine.estimate_risk(
            risk_id=entry.risk_id,
            likelihood=0.7,
            severity=0.5,
        )
        assert estimated.phase == RiskManagementPhase.ESTIMATION
        assert estimated.likelihood == 0.7
        assert estimated.severity == 0.5

    def test_supersedes_previous_entry(self, engine):
        """estimate_risk() marks the old entry as superseded."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        estimated = engine.estimate_risk(
            risk_id=entry.risk_id,
            likelihood=0.7,
            severity=0.5,
        )
        # Find the original entry in the register — it should now be superseded
        superseded_entry = None
        for e in engine._risk_register:
            if e.risk_id == entry.risk_id:
                superseded_entry = e
                break
        assert superseded_entry is not None
        assert superseded_entry.superseded_by == estimated.risk_id
        # Estimated entry should NOT be superseded
        assert estimated.superseded_by is None

    def test_unknown_risk_id_raises(self, engine):
        """estimate_risk() raises ValueError for unknown risk_id."""
        with pytest.raises(ValueError, match="not found or already superseded"):
            engine.estimate_risk(
                risk_id="not-a-real-id",
                likelihood=0.7,
                severity=0.5,
            )

    def test_emits_ucl_event(self, engine, event_log):
        """estimate_risk() emits a risk_estimated event."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        engine.estimate_risk(risk_id=entry.risk_id, likelihood=0.7, severity=0.5)
        events = event_log.get_events()
        assert any(e.event_type == "risk_estimated" for e in events)


# ---------------------------------------------------------------------------
# Tests: Phase 3 — evaluate_risk()
# ---------------------------------------------------------------------------

class TestEvaluateRisk:
    def test_updates_phase_and_values(self, engine):
        """evaluate_risk() returns entry with EVALUATION phase and new values."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        engine.estimate_risk(entry.risk_id, likelihood=0.7, severity=0.5)
        evaluated = engine.evaluate_risk(
            risk_id=entry.risk_id,
            likelihood=0.8,
            severity=0.6,
        )
        assert evaluated.phase == RiskManagementPhase.EVALUATION
        assert evaluated.likelihood == 0.8
        assert evaluated.severity == 0.6

    def test_supersedes_previous_entry(self, engine):
        """evaluate_risk() marks the old entry as superseded."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        estimated = engine.estimate_risk(entry.risk_id, likelihood=0.7, severity=0.5)
        evaluated = engine.evaluate_risk(
            risk_id=entry.risk_id,
            likelihood=0.8,
            severity=0.6,
        )
        # Find the estimated entry in the register — it should now be superseded
        superseded_entry = None
        for e in engine._risk_register:
            if e.risk_id == entry.risk_id and e.phase == RiskManagementPhase.ESTIMATION:
                superseded_entry = e
                break
        assert superseded_entry is not None
        assert superseded_entry.superseded_by == evaluated.risk_id
        assert evaluated.superseded_by is None

    def test_emits_ucl_event(self, engine, event_log):
        """evaluate_risk() emits a risk_evaluated event."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        engine.estimate_risk(entry.risk_id, likelihood=0.7, severity=0.5)
        engine.evaluate_risk(entry.risk_id, likelihood=0.8, severity=0.6)
        events = event_log.get_events()
        assert any(e.event_type == "risk_evaluated" for e in events)


# ---------------------------------------------------------------------------
# Tests: Phase 4 — mitigate_risk()
# ---------------------------------------------------------------------------

class TestMitigateRisk:
    def test_appends_mitigation_to_description(self, engine):
        """mitigate_risk() appends [MITIGATION: ...] to the risk description."""
        entry = engine.identify_risk(
            description="Risk of bias in hiring recommendations",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        mitigated = engine.mitigate_risk(
            risk_id=entry.risk_id,
            mitigation_description="Added diversity auditing layer",
        )
        assert "[MITIGATION: Added diversity auditing layer]" in mitigated.description
        assert mitigated.phase == RiskManagementPhase.MITIGATION

    def test_supersedes_previous_entry(self, engine):
        """mitigate_risk() marks the old entry as superseded."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        estimated = engine.estimate_risk(entry.risk_id, likelihood=0.7, severity=0.5)
        mitigated = engine.mitigate_risk(
            risk_id=entry.risk_id,
            mitigation_description="Test mitigation",
        )
        # Find the estimated entry in the register — it should now be superseded
        superseded_entry = None
        for e in engine._risk_register:
            if e.risk_id == entry.risk_id and e.phase == RiskManagementPhase.ESTIMATION:
                superseded_entry = e
                break
        assert superseded_entry is not None
        assert superseded_entry.superseded_by == mitigated.risk_id
        assert mitigated.superseded_by is None

    def test_emits_ucl_event(self, engine, event_log):
        """mitigate_risk() emits a risk_mitigated event."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        engine.mitigate_risk(entry.risk_id, mitigation_description="Test mitigation")
        events = event_log.get_events()
        assert any(e.event_type == "risk_mitigated" for e in events)


# ---------------------------------------------------------------------------
# Tests: Immutability
# ---------------------------------------------------------------------------

class TestImmutability:
    def test_no_delete_operation(self, engine):
        """Risk entries cannot be deleted from the register."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        # find all entries for this risk_id — one exists
        active = engine._find_active_entry(entry.risk_id)
        assert active.risk_id == entry.risk_id

    def test_superseded_entries_remain_in_register(self, engine):
        """Superseded entries remain in the register (no deletion)."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        estimated = engine.estimate_risk(entry.risk_id, likelihood=0.7, severity=0.5)

        # Both entries should be in the register
        register_ids = [e.risk_id for e in engine._risk_register]
        assert entry.risk_id in register_ids
        assert estimated.risk_id in register_ids

    def test_superseded_by_set_on_old_entry(self, engine):
        """Superseded entry has superseded_by set to new entry's risk_id."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        estimated = engine.estimate_risk(entry.risk_id, likelihood=0.7, severity=0.5)

        # Find the old entry in register (it was replaced)
        superseded_entry = None
        for e in engine._risk_register:
            if e.risk_id == entry.risk_id:
                superseded_entry = e
                break
        assert superseded_entry is not None
        assert superseded_entry.superseded_by == estimated.risk_id

    def test_superseded_entry_has_correct_superseded_by_chain(self, engine):
        """Multiple phases create correct supersession chain."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        estimated = engine.estimate_risk(entry.risk_id, likelihood=0.7, severity=0.5)
        evaluated = engine.evaluate_risk(entry.risk_id, likelihood=0.8, severity=0.6)
        mitigated = engine.mitigate_risk(
            risk_id=entry.risk_id,
            mitigation_description="Test mitigation",
        )

        # Check chain by looking up each entry in the register
        register_by_phase = {}
        for e in engine._risk_register:
            if e.risk_id == entry.risk_id:
                register_by_phase[e.phase] = e

        # estimated superseded_by -> evaluated
        assert register_by_phase[RiskManagementPhase.ESTIMATION].superseded_by == evaluated.risk_id
        # evaluated superseded_by -> mitigated
        assert register_by_phase[RiskManagementPhase.EVALUATION].superseded_by == mitigated.risk_id
        # Mitigated should be the active entry
        assert mitigated.superseded_by is None

        # Final active entry should be the mitigated one
        active = engine._find_active_entry(entry.risk_id)
        assert active.risk_id == mitigated.risk_id


# ---------------------------------------------------------------------------
# Tests: Review triggers (WQ-UNI-210 interface)
# ---------------------------------------------------------------------------

class TestReviewTriggers:
    def test_register_review_trigger(self, engine):
        """register_review_trigger() stores the callback."""
        callback = lambda: None
        engine.register_review_trigger("incident_report", callback)
        assert engine._review_triggers.get("incident_report") is callback

    def test_trigger_review_fires_callback(self, engine):
        """trigger_review() invokes the registered callback."""
        triggered = threading.Event()
        result_entry = RiskEntry(
            risk_id="review-001",
            phase=RiskManagementPhase.IDENTIFICATION,
            description="Post-incident risk",
            likelihood=0.0,
            severity=0.0,
            consequence_owner="Engineering",
            ownership_basis="Post-incident review",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            created_at=datetime.now(timezone.utc).isoformat(),
            superseded_by=None,
            entry_hash="",
        )

        def callback():
            triggered.set()
            return result_entry

        engine.register_review_trigger("incident_report", callback)
        returned = engine.trigger_review("incident_report")

        assert triggered.is_set()
        assert returned is result_entry

    def test_trigger_review_unknown_signal_returns_none(self, engine):
        """trigger_review() returns None for unregistered signal types."""
        result = engine.trigger_review("unknown_signal_type")
        assert result is None

    def test_trigger_review_sets_phase_to_identification(self, engine):
        """trigger_review() sets current_phase to IDENTIFICATION when callback returns."""
        entry = RiskEntry(
            risk_id="review-002",
            phase=RiskManagementPhase.IDENTIFICATION,
            description="Field feedback risk",
            likelihood=0.0,
            severity=0.0,
            consequence_owner="Engineering",
            ownership_basis="Field feedback review",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            created_at=datetime.now(timezone.utc).isoformat(),
            superseded_by=None,
            entry_hash="",
        )

        engine.register_review_trigger("field_feedback", lambda: entry)
        engine.trigger_review("field_feedback")
        assert engine._current_phase == RiskManagementPhase.IDENTIFICATION

    def test_trigger_review_callback_returns_none(self, engine):
        """trigger_review() returns None when callback returns None."""
        engine.register_review_trigger("empty_trigger", lambda: None)
        result = engine.trigger_review("empty_trigger")
        assert result is None


# ---------------------------------------------------------------------------
# Tests: generate_package()
# ---------------------------------------------------------------------------

class TestGeneratePackage:
    def test_returns_art9_risk_management_package(self, engine):
        """generate_package() returns an ART9RiskManagementPackage."""
        package = engine.generate_package()
        assert isinstance(package, ART9RiskManagementPackage)
        assert package.package_id != ""
        assert package.provider_name == "Test Provider"
        assert package.system_id == "test-system-001"

    def test_package_has_current_phase(self, engine):
        """generate_package() includes the current lifecycle phase."""
        package = engine.generate_package()
        assert isinstance(package.current_phase, RiskManagementPhase)

    def test_package_generated_at_is_iso8601_utc(self, engine):
        """generate_package() sets generated_at to an ISO8601 UTC timestamp."""
        package = engine.generate_package()
        # Should not raise
        datetime.fromisoformat(package.generated_at.replace("Z", "+00:00"))

    def test_package_with_no_risks_has_empty_assessments(self, engine):
        """generate_package() with no risks returns empty risk_assessments."""
        package = engine.generate_package()
        assert package.risk_assessments == ()

    def test_package_with_risks_contains_assessments(self, engine):
        """generate_package() with identified risks returns non-empty assessments."""
        engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        package = engine.generate_package()
        assert len(package.risk_assessments) >= 1

    def test_assessment_groups_by_annex_category(self, engine):
        """Risks from different Annex III categories are in separate assessments."""
        engine.identify_risk(
            description="Employment risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        engine.identify_risk(
            description="Education risk",
            annex_category=AnnexIIICategory.EDUCATION.value,
            consequence_owner="QA-Tester",
            ownership_basis="Test basis",
        )
        package = engine.generate_package()
        categories = {a.annex_classification for a in package.risk_assessments}
        assert AnnexIIICategory.EMPLOYMENT.value in categories
        assert AnnexIIICategory.EDUCATION.value in categories

    def test_overall_residual_risk_computed(self, engine):
        """RiskAssessment.overall_residual_risk is likelihood × severity of active entries."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        engine.estimate_risk(entry.risk_id, likelihood=0.8, severity=0.5)
        package = engine.generate_package()
        assessment = next(
            a for a in package.risk_assessments
            if a.annex_classification == AnnexIIICategory.EMPLOYMENT.value
        )
        assert assessment.overall_residual_risk == pytest.approx(0.8 * 0.5)

    def test_package_emits_ucl_event(self, engine, event_log):
        """generate_package() emits an art9_package_generated event."""
        engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        engine.generate_package()
        events = event_log.get_events()
        assert any(e.event_type == "art9_package_generated" for e in events)

    def test_package_current_phase_reflects_lifecycle(self, engine):
        """current_phase in package reflects the engine's current phase."""
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Test basis",
        )
        engine.estimate_risk(entry.risk_id, likelihood=0.7, severity=0.5)
        package = engine.generate_package()
        assert package.current_phase == RiskManagementPhase.ESTIMATION


# ---------------------------------------------------------------------------
# Tests: Full lifecycle integration
# ---------------------------------------------------------------------------

class TestFullLifecycle:
    def test_full_four_phase_lifecycle(self, engine):
        """Complete lifecycle: identify → estimate → evaluate → mitigate."""
        entry = engine.identify_risk(
            description="AI system produces biased outcomes in hiring",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Engineering owns bias remediation as implementation owner",
        )

        # Phase 2: Estimate
        estimated = engine.estimate_risk(entry.risk_id, likelihood=0.75, severity=0.8)

        # Phase 3: Evaluate
        evaluated = engine.evaluate_risk(entry.risk_id, likelihood=0.75, severity=0.8)

        # Phase 4: Mitigate
        mitigated = engine.mitigate_risk(
            risk_id=entry.risk_id,
            mitigation_description="Introduced bias detection audit layer",
        )

        # Active entry is the mitigated one
        active = engine._find_active_entry(entry.risk_id)
        assert active.risk_id == mitigated.risk_id
        assert active.phase == RiskManagementPhase.MITIGATION
        assert "[MITIGATION: Introduced bias detection audit layer]" in active.description

        # Supersession chain is correct — look up each entry in the register
        register_by_phase = {}
        for e in engine._risk_register:
            if e.risk_id == entry.risk_id:
                register_by_phase[e.phase] = e

        assert register_by_phase[RiskManagementPhase.IDENTIFICATION].superseded_by == estimated.risk_id
        assert register_by_phase[RiskManagementPhase.ESTIMATION].superseded_by == evaluated.risk_id
        assert register_by_phase[RiskManagementPhase.EVALUATION].superseded_by == mitigated.risk_id
        assert mitigated.superseded_by is None

    def test_multiple_risks_same_category(self, engine):
        """Multiple risks can be registered for the same Annex III category."""
        entry_a = engine.identify_risk(
            description="Bias in hiring recommendations",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="Engineering",
            ownership_basis="Engineering owns bias remediation",
        )
        entry_b = engine.identify_risk(
            description="Lack of transparency in ranking algorithm",
            annex_category=AnnexIIICategory.EMPLOYMENT.value,
            consequence_owner="QA-Tester",
            ownership_basis="QA-Tester owns transparency verification",
        )

        package = engine.generate_package()
        employment_assessment = next(
            a for a in package.risk_assessments
            if a.annex_classification == AnnexIIICategory.EMPLOYMENT.value
        )
        risk_ids = {e.risk_id for e in employment_assessment.identified_risks}
        assert entry_a.risk_id in risk_ids
        assert entry_b.risk_id in risk_ids


# ---------------------------------------------------------------------------
# Tests: Thread safety
# ---------------------------------------------------------------------------

class TestThreadSafety:
    def test_concurrent_identify_from_multiple_threads(self, engine):
        """identify_risk() is safe to call from multiple threads concurrently."""
        errors: list[Exception] = []
        results: list[RiskEntry] = []
        lock = threading.Lock()

        def worker(i: int):
            try:
                entry = engine.identify_risk(
                    description=f"Risk {i}",
                    annex_category=AnnexIIICategory.EMPLOYMENT.value,
                    consequence_owner="Engineering",
                    ownership_basis="Test basis",
                )
                with lock:
                    results.append(entry)
            except Exception as exc:
                with lock:
                    errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors
        assert len(results) == 10
