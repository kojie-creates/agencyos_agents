"""
WQ-327 — Process Enforcement & Compliance Adherence Monitoring.

Tests for:
  - ProcedureRegistry: registration, step tracking, violation detection
  - ComplianceMonitor: reactive and batch compliance monitoring
  - ComplianceScore: scoring and level derivation
  - OutcomeStore: list_unprocessed / mark_processed
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.compliance_monitor import ComplianceMonitor
from src.protocols.runtime.compliance.compliance_schema import (
    ComplianceLevel,
    ComplianceProcedure,
    ComplianceScore,
    ComplianceStore,
    ComplianceViolationEvent,
    ProcedureStep,
    ViolationKind,
)
from src.protocols.runtime.compliance.procedure_registry import (
    DuplicateProcedureError,
    ProcedureNotFoundError,
    ProcedureRegistry,
)
from src.protocols.runtime.enforcement.outcome_store import OutcomeStore
from src.protocols.runtime.enforcement.verification_schema import (
    ExecutionOutcomeRecord,
    VerificationStatus,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_procedure(
    org_id: str = "org_1",
    procedure_id: str = "proc_onboarding",
    steps: list[ProcedureStep] | None = None,
    version: str = "2026-04-13-proc-v1",
) -> ComplianceProcedure:
    if steps is None:
        steps = [
            ProcedureStep(step_id="step_1", description="Identify actor", required_role="analyst", order=0),
            ProcedureStep(step_id="step_2", description="Review request", required_role="reviewer", order=1),
            ProcedureStep(step_id="step_3", description="Approve action", required_role="approver", order=2),
        ]
    return ComplianceProcedure(
        procedure_id=procedure_id,
        org_id=org_id,
        name="Onboarding Procedure",
        description="Standard onboarding governance procedure.",
        steps=steps,
        version=version,
        created_at=_utc_now(),
    )


# ---------------------------------------------------------------------------
# ProcedureRegistry tests
# ---------------------------------------------------------------------------

class TestProcedureRegistry:
    def test_register_and_get(self) -> None:
        registry = ProcedureRegistry()
        proc = make_procedure()
        registry.register(proc)
        retrieved = registry.get(proc.procedure_id)
        assert retrieved.procedure_id == proc.procedure_id
        assert len(retrieved.steps) == 3

    def test_register_idempotent_same_version(self) -> None:
        registry = ProcedureRegistry()
        proc = make_procedure()
        registry.register(proc)
        registry.register(proc)  # idempotent

    def test_register_duplicate_different_version_raises(self) -> None:
        registry = ProcedureRegistry()
        proc_v1 = make_procedure(version="v1")
        registry.register(proc_v1)
        proc_v2 = make_procedure(version="v2")
        with pytest.raises(DuplicateProcedureError):
            registry.register(proc_v2)

    def test_register_not_found_raises(self) -> None:
        registry = ProcedureRegistry()
        with pytest.raises(ProcedureNotFoundError):
            registry.get("nonexistent")

    def test_list_procedures(self) -> None:
        registry = ProcedureRegistry()
        registry.register(make_procedure(org_id="org_1", procedure_id="p1"))
        registry.register(make_procedure(org_id="org_1", procedure_id="p2"))
        registry.register(make_procedure(org_id="org_2", procedure_id="p3"))
        assert len(registry.list_procedures("org_1")) == 2
        assert len(registry.list_procedures("org_2")) == 1

    def test_record_step_execution(self) -> None:
        registry = ProcedureRegistry()
        registry.register(make_procedure())
        registry.record_step_execution("org_1", "proc_onboarding", "step_1", "actor_1")
        seq = registry.get_observed_sequence("org_1", "proc_onboarding")
        assert seq == ["step_1"]

    def test_detect_violations_no_violations(self) -> None:
        registry = ProcedureRegistry()
        registry.register(make_procedure())
        registry.record_step_execution("org_1", "proc_onboarding", "step_1", "actor_1")
        registry.record_step_execution("org_1", "proc_onboarding", "step_2", "actor_2")
        violations = registry.detect_violations("org_1", "proc_onboarding")
        assert violations == []

    def test_detect_violations_skipped_step(self) -> None:
        registry = ProcedureRegistry()
        registry.register(make_procedure())
        # Skip step_1 and go straight to step_2
        registry.record_step_execution("org_1", "proc_onboarding", "step_2", "actor_1")
        violations = registry.detect_violations("org_1", "proc_onboarding")
        assert "step_1" in violations

    def test_detect_violations_out_of_order(self) -> None:
        registry = ProcedureRegistry()
        registry.register(make_procedure())
        # Execute step_2 before step_1
        registry.record_step_execution("org_1", "proc_onboarding", "step_2", "actor_1")
        registry.record_step_execution("org_1", "proc_onboarding", "step_1", "actor_2")
        violations = registry.detect_violations("org_1", "proc_onboarding")
        # step_1 is flagged as out-of-order: it appeared after step_2,
        # which violates the prerequisite ordering.
        assert "step_1" in violations

    def test_detect_violations_never_initiated(self) -> None:
        registry = ProcedureRegistry()
        registry.register(make_procedure())
        violations = registry.detect_violations("org_1", "proc_onboarding")
        # All steps considered skipped
        assert set(violations) == {"step_1", "step_2", "step_3"}


# ---------------------------------------------------------------------------
# ComplianceScore tests
# ---------------------------------------------------------------------------

class TestComplianceScore:
    def test_full_compliance(self) -> None:
        score = ComplianceScore(org_id="org_1", procedure_id="proc_1", total_steps=3)
        score.completed_steps = 3
        score._recompute()
        assert score.level == ComplianceLevel.FULL
        assert score.score == pytest.approx(1.0)

    def test_partial_compliance(self) -> None:
        score = ComplianceScore(org_id="org_1", procedure_id="proc_1", total_steps=4)
        score.completed_steps = 2
        score._recompute()
        assert score.level == ComplianceLevel.PARTIAL
        assert 0.5 <= score.score < 1.0

    def test_non_compliant(self) -> None:
        score = ComplianceScore(org_id="org_1", procedure_id="proc_1", total_steps=4)
        score.completed_steps = 1
        score.violation_count = 3
        score._recompute()
        assert score.level == ComplianceLevel.NON_COMPLIANT
        assert score.score < 0.5

    def test_record_violation(self) -> None:
        score = ComplianceScore(org_id="org_1", procedure_id="proc_1", total_steps=5)
        assert score.violation_count == 0
        score.record_violation(ViolationKind.STEP_SKIPPED)
        assert score.violation_count == 1

    def test_record_completion(self) -> None:
        score = ComplianceScore(org_id="org_1", procedure_id="proc_1", total_steps=5)
        score.completed_steps = 0
        score.record_completion()
        assert score.completed_steps == 1

    def test_to_dict(self) -> None:
        score = ComplianceScore(org_id="org_1", procedure_id="proc_1", total_steps=3)
        d = score.to_dict()
        assert d["org_id"] == "org_1"
        assert d["procedure_id"] == "proc_1"
        assert "score" in d
        assert "level" in d


# ---------------------------------------------------------------------------
# ComplianceViolationEvent tests
# ---------------------------------------------------------------------------

class TestComplianceViolationEvent:
    def test_to_dict(self) -> None:
        event = ComplianceViolationEvent(
            violation_id="v123",
            org_id="org_1",
            procedure_id="proc_1",
            violation_kind=ViolationKind.STEP_SKIPPED,
            detected_step_id="step_2",
            expected_step_id="step_1",
            actor_id="actor_x",
            reason="step_1 was skipped",
            emitted_at=_utc_now(),
            procedure_version="v1",
        )
        d = event.to_dict()
        assert d["violation_id"] == "v123"
        assert d["violation_kind"] == "step_skipped"
        assert d["expected_step_id"] == "step_1"


# ---------------------------------------------------------------------------
# ComplianceStore tests
# ---------------------------------------------------------------------------

class TestComplianceStore:
    def test_put_and_list_all(self) -> None:
        store = ComplianceStore()
        event = ComplianceViolationEvent(
            violation_id="v1",
            org_id="org_1",
            procedure_id="proc_1",
            violation_kind=ViolationKind.STEP_SKIPPED,
            detected_step_id="step_1",
            expected_step_id=None,
            actor_id="actor_x",
            reason="skipped",
            emitted_at=_utc_now(),
            procedure_version="v1",
        )
        store.put(event)
        assert len(store.list_all()) == 1

    def test_get_by_org(self) -> None:
        store = ComplianceStore()
        for org_id in ["org_1", "org_2"]:
            event = ComplianceViolationEvent(
                violation_id=f"v_{org_id}",
                org_id=org_id,
                procedure_id="proc_1",
                violation_kind=ViolationKind.STEP_SKIPPED,
                detected_step_id="step_1",
                expected_step_id=None,
                actor_id="actor_x",
                reason="skipped",
                emitted_at=_utc_now(),
                procedure_version="v1",
            )
            store.put(event)
        assert len(store.get_by_org("org_1")) == 1
        assert len(store.get_by_org("org_2")) == 1

    def test_get_bypassed(self) -> None:
        store = ComplianceStore()
        bypassed_event = ComplianceViolationEvent(
            violation_id="v_bypass",
            org_id="org_1",
            procedure_id="proc_1",
            violation_kind=ViolationKind.PROCEDURE_BYPASSED,
            detected_step_id="none",
            expected_step_id=None,
            actor_id="unknown",
            reason="bypassed",
            emitted_at=_utc_now(),
            procedure_version="v1",
        )
        skipped_event = ComplianceViolationEvent(
            violation_id="v_skip",
            org_id="org_1",
            procedure_id="proc_1",
            violation_kind=ViolationKind.STEP_SKIPPED,
            detected_step_id="step_1",
            expected_step_id=None,
            actor_id="actor_x",
            reason="skipped",
            emitted_at=_utc_now(),
            procedure_version="v1",
        )
        store.put(bypassed_event)
        store.put(skipped_event)
        bypassed = store.get_bypassed()
        assert len(bypassed) == 1
        assert bypassed[0].violation_kind == ViolationKind.PROCEDURE_BYPASSED


# ---------------------------------------------------------------------------
# OutcomeStore list_unprocessed / mark_processed tests
# ---------------------------------------------------------------------------

class TestOutcomeStoreProcessingTracking:
    def test_list_unprocessed_empty(self) -> None:
        store = OutcomeStore()
        assert store.list_unprocessed() == []

    def test_list_unprocessed_excludes_marked(self) -> None:
        store = OutcomeStore()
        record = ExecutionOutcomeRecord(
            outcome_id="o1",
            decision_id="d1",
            expected_action="allow",
            actual_outcome="allowed",
            verification_status=VerificationStatus.confirmed,
            received_at=_utc_now(),
            source="test",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for execution outcome violations",
        )
        store.put(record)
        assert len(store.list_unprocessed()) == 1
        store.mark_processed("o1")
        assert len(store.list_unprocessed()) == 0

    def test_mark_processed_idempotent(self) -> None:
        store = OutcomeStore()
        store.put(ExecutionOutcomeRecord(
            outcome_id="o1", decision_id="d1",
            expected_action="allow", actual_outcome="allowed",
            verification_status=VerificationStatus.confirmed,
            received_at=_utc_now(), source="test",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for execution outcome violations",
        ))
        store.mark_processed("o1")
        store.mark_processed("o1")  # idempotent

    def test_list_unprocessed_multiple(self) -> None:
        store = OutcomeStore()
        for i in range(3):
            store.put(ExecutionOutcomeRecord(
                outcome_id=f"o{i}", decision_id=f"d{i}",
                expected_action="allow", actual_outcome="allowed",
                verification_status=VerificationStatus.confirmed,
                received_at=_utc_now(), source="test",
                consequence_owner="engineering",
                accountable_role="architect",
                ownership_basis="UCL control policy assigns engineering as consequence owner for execution outcome violations",
            ))
        assert len(store.list_unprocessed()) == 3
        store.mark_processed("o0")
        store.mark_processed("o2")
        remaining = store.list_unprocessed()
        assert len(remaining) == 1
        assert remaining[0].outcome_id == "o1"


# ---------------------------------------------------------------------------
# ComplianceMonitor tests
# ---------------------------------------------------------------------------

class TestComplianceMonitor:
    def test_register_procedure(self) -> None:
        registry = ProcedureRegistry()
        store = OutcomeStore()
        monitor = ComplianceMonitor(registry, store)
        proc = make_procedure()
        monitor.register_procedure(proc)
        assert registry.get("proc_onboarding").procedure_id == "proc_onboarding"

    def test_record_execution_updates_score(self) -> None:
        registry = ProcedureRegistry()
        store = OutcomeStore()
        monitor = ComplianceMonitor(registry, store)
        monitor.register_procedure(make_procedure())

        # Execute steps in order
        monitor.record_execution("org_1", "proc_onboarding", "step_1", "actor_1")
        monitor.record_execution("org_1", "proc_onboarding", "step_2", "actor_2")
        score = monitor.get_score("org_1", "proc_onboarding")
        assert score is not None
        assert score.violation_count == 0

    def test_record_execution_skipped_step(self) -> None:
        registry = ProcedureRegistry()
        store = OutcomeStore()
        monitor = ComplianceMonitor(registry, store)
        monitor.register_procedure(make_procedure())

        # Skip step_1, go straight to step_2
        monitor.record_execution("org_1", "proc_onboarding", "step_2", "actor_1")
        score = monitor.get_score("org_1", "proc_onboarding")
        assert score is not None
        assert score.violation_count >= 1

    def test_ingest_all_mismatch_emits_violation(self) -> None:
        registry = ProcedureRegistry()
        outcome_store = OutcomeStore()
        compliance_store = ComplianceStore()
        monitor = ComplianceMonitor(
            registry, outcome_store,
            compliance_store=compliance_store,
        )
        monitor.register_procedure(make_procedure())

        # Inject a mismatch outcome
        outcome_store.put(ExecutionOutcomeRecord(
            outcome_id="o_mismatch",
            decision_id="proc_onboarding",
            expected_action="allow",
            actual_outcome="denied",
            verification_status=VerificationStatus.mismatch,
            received_at=_utc_now(),
            source="test",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for execution outcome violations",
        ))

        emitted = monitor.ingest_all()
        assert len(emitted) >= 1
        # Verify it was marked as processed
        assert outcome_store.list_unprocessed() == []

    def test_get_bypassed_procedures(self) -> None:
        registry = ProcedureRegistry()
        outcome_store = OutcomeStore()
        compliance_store = ComplianceStore()
        monitor = ComplianceMonitor(
            registry, outcome_store,
            compliance_store=compliance_store,
        )

        # Inject a mismatch for an unknown procedure
        outcome_store.put(ExecutionOutcomeRecord(
            outcome_id="o_bypass",
            decision_id="unknown_proc",
            expected_action="allow",
            actual_outcome="bypassed",
            verification_status=VerificationStatus.mismatch,
            received_at=_utc_now(),
            source="test",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for execution outcome violations",
        ))

        monitor.ingest_all()
        bypassed = monitor.get_bypassed_procedures()
        assert any(
            e.violation_kind == ViolationKind.PROCEDURE_BYPASSED
            for e in bypassed
        )

    def test_notification_callback(self) -> None:
        registry = ProcedureRegistry()
        outcome_store = OutcomeStore()
        callback_events: list[ComplianceViolationEvent] = []

        def callback(event: ComplianceViolationEvent) -> None:
            callback_events.append(event)

        monitor = ComplianceMonitor(
            registry, outcome_store,
            notification_callback=callback,
        )
        monitor.register_procedure(make_procedure())

        outcome_store.put(ExecutionOutcomeRecord(
            outcome_id="o_cb",
            decision_id="proc_onboarding",
            expected_action="allow",
            actual_outcome="denied",
            verification_status=VerificationStatus.mismatch,
            received_at=_utc_now(),
            source="test",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for execution outcome violations",
        ))

        monitor.ingest_all()
        assert len(callback_events) >= 1
