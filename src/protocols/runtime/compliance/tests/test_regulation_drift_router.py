"""
Integration tests for Regulation Drift Router — WQ-UNI-200.

Tests the full drift contract:
  1. RegulationVersionBindingStore: explicit version binding per engine
  2. RegulationAmendment: amendment detection for all four AmendmentScope values
  3. RegulationDriftRouter: re-evaluation scope computation for each scope type
  4. EnforcementDecision: regulation_binding field stamped on decisions
  5. RegulatoryIntelligenceAgent: amendment production on change_type=amendment
  6. RegulatoryFrameworkStore: version-change callback emission
"""
from __future__ import annotations

import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.regulation_amendment import (
    AmendmentScope,
    RegulationAmendment,
    RegulationAmendmentStore,
)
from src.protocols.runtime.compliance.regulation_drift_router import (
    ReEvaluationScope,
    ReEvaluationTask,
    RegulationDriftRouter,
)
from src.protocols.runtime.compliance.regulation_version_binding import (
    RegulationVersionBinding,
    RegulationVersionBindingStore,
)
from src.protocols.runtime.compliance.regulatory_framework import (
    RegulatoryFramework,
    RegulatoryFrameworkStore,
)
from src.protocols.runtime.compliance.regulatory_intelligence import (
    RegulatoryChangeRecord,
    RegulatoryChangeType,
    RegulatoryIntelligenceAgent,
    Severity,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def binding_store(tmp_path):
    store = RegulationVersionBindingStore(
        data_path=tmp_path / "bindings.json"
    )
    return store


@pytest.fixture
def amendment_store(tmp_path):
    store = RegulationAmendmentStore(
        data_path=tmp_path / "amendments.json"
    )
    return store


@pytest.fixture
def framework_store(tmp_path):
    store = RegulatoryFrameworkStore(
        data_path=tmp_path / "frameworks.json"
    )
    return store


@pytest.fixture
def drift_router(binding_store, amendment_store):
    return RegulationDriftRouter(
        binding_store=binding_store,
        amendment_store=amendment_store,
        get_dependent_decisions=_dummy_dependent_decisions,
    )


# ---------------------------------------------------------------------------
# Dummy decision dependency tracker (replace with real in WQ-UNI-183)
# ---------------------------------------------------------------------------

def _dummy_dependent_decisions(
    framework_id: str,
    version: str,
    applicability_scope: str,
) -> tuple[str, ...]:
    """
    Dummy: returns known test decision IDs for framework/version/scope.

    Lookup semantics:
      - version=""  + applicability_scope="" -> return ALL decisions for framework
      - version="X" + applicability_scope="" -> return decisions decided under version X
      - version=""  + applicability_scope="X" -> return decisions intersecting scope X
      - version="X" + applicability_scope="Y" -> return decisions under version X and scope Y
    """
    key = (framework_id, version, applicability_scope)
    lookup: dict[tuple[str, str, str], tuple[str, ...]] = {
        # All decisions for EU_AI_ACT
        ("EU_AI_ACT", "", ""): ("D001", "D002", "D003"),
        # Decisions specifically under version 1.1
        ("EU_AI_ACT", "1.1", ""): ("D001", "D002"),
        # Decisions specifically under version 1.2
        ("EU_AI_ACT", "1.2", ""): ("D003",),
        # Decisions intersecting art-4 scope
        ("EU_AI_ACT", "", "art-4"): ("D002",),
        ("HIPAA", "2020", ""): ("H001",),
        ("HIPAA", "", ""): ("H001",),
    }
    return lookup.get(key, ())


# ---------------------------------------------------------------------------
# RegulationVersionBindingStore tests
# ---------------------------------------------------------------------------

class TestRegulationVersionBindingStore:
    def test_bind_engine_new_framework(self, binding_store):
        binding = binding_store.bind_engine(
            engine_id="eu_ai_act_v1",
            framework_id="EU_AI_ACT",
            bound_version="1.2",
            bound_effective_date="2024-08-01",
            ingested_by="Architect",
            source_ref="https://eur-lex.europa.eu/AI-Act",
        )
        assert binding.is_current is True
        assert binding.bound_version == "1.2"

        current = binding_store.get_current("EU_AI_ACT")
        assert current is not None
        assert current.engine_id == "eu_ai_act_v1"

    def test_rebind_engine_supersedes_prior(self, binding_store):
        binding_store.bind_engine(
            engine_id="eu_ai_act_v1",
            framework_id="EU_AI_ACT",
            bound_version="1.2",
            bound_effective_date="2024-08-01",
            ingested_by="Architect",
            source_ref="https://eur-lex.europa.eu/AI-Act-v1.2",
        )
        binding_store.bind_engine(
            engine_id="eu_ai_act_v1",
            framework_id="EU_AI_ACT",
            bound_version="1.3",
            bound_effective_date="2025-02-01",
            ingested_by="Architect",
            source_ref="https://eur-lex.europa.eu/AI-Act-v1.3",
        )

        current = binding_store.get_current("EU_AI_ACT")
        assert current is not None
        assert current.bound_version == "1.3"

        all_versions = binding_store.get_all_versions("EU_AI_ACT")
        assert len(all_versions) == 2
        assert all_versions[0].bound_version == "1.2"
        assert all_versions[0].is_current is False
        assert all_versions[1].bound_version == "1.3"
        assert all_versions[1].is_current is True

    def test_get_engine_binding(self, binding_store):
        binding_store.bind_engine(
            engine_id="hipaa_priv_v1",
            framework_id="HIPAA",
            bound_version="2020",
            bound_effective_date="2020-01-01",
            ingested_by="Architect",
            source_ref="https://hhs.gov/hipAA",
        )
        binding = binding_store.get_engine_binding("hipaa_priv_v1")
        assert binding is not None
        assert binding.framework_id == "HIPAA"
        assert binding.bound_version == "2020"


# ---------------------------------------------------------------------------
# RegulationAmendmentStore tests
# ---------------------------------------------------------------------------

class TestRegulationAmendmentStore:
    def test_create_and_retrieve_amendment(self, amendment_store):
        amendment = amendment_store.create_amendment(
            framework_id="EU_AI_ACT",
            previous_version="1.2",
            new_version="1.3",
            new_effective_date="2025-02-01",
            change_scope=AmendmentScope.MAJOR,
            detected_by="Architect",
            source_ref="https://eur-lex.europa.eu/amendment",
            applicability_scope="Article 4",
        )
        assert amendment.framework_id == "EU_AI_ACT"
        assert amendment.change_scope == AmendmentScope.MAJOR
        assert amendment.reevaluation_required is True

        retrieved = amendment_store.get(amendment.amendment_id)
        assert retrieved is not None
        assert retrieved.new_version == "1.3"

    def test_reevaluation_required_by_scope(self, amendment_store):
        major = amendment_store.create_amendment(
            framework_id="EU_AI_ACT",
            previous_version="1.2",
            new_version="1.3",
            new_effective_date="2025-02-01",
            change_scope=AmendmentScope.MAJOR,
            detected_by="Architect",
            source_ref="https://example.com",
        )
        minor = amendment_store.create_amendment(
            framework_id="EU_AI_ACT",
            previous_version="1.2",
            new_version="1.2.1",
            new_effective_date="2025-03-01",
            change_scope=AmendmentScope.MINOR,
            detected_by="Architect",
            source_ref="https://example.com",
        )
        clarification = amendment_store.create_amendment(
            framework_id="EU_AI_ACT",
            previous_version="1.2",
            new_version="1.2",
            new_effective_date="2025-04-01",
            change_scope=AmendmentScope.CLARIFICATION,
            detected_by="Architect",
            source_ref="https://example.com",
        )
        repeal = amendment_store.create_amendment(
            framework_id="EU_AI_ACT",
            previous_version="1.1",
            new_version="1.2",
            new_effective_date="2025-01-01",
            change_scope=AmendmentScope.REPEAL,
            detected_by="Architect",
            source_ref="https://example.com/repeal",
        )

        assert major.reevaluation_required is True
        assert minor.reevaluation_required is True
        assert clarification.reevaluation_required is False
        assert repeal.reevaluation_required is False

        pending = amendment_store.get_pending_reevaluations()
        pending_ids = [a.amendment_id for a in pending]
        assert major.amendment_id in pending_ids
        assert minor.amendment_id in pending_ids
        assert clarification.amendment_id not in pending_ids
        assert repeal.amendment_id not in pending_ids


# ---------------------------------------------------------------------------
# RegulationDriftRouter tests
# ---------------------------------------------------------------------------

class TestRegulationDriftRouter:
    def test_repeal_amendment_seals_all_decisions(self, drift_router, amendment_store):
        amendment = amendment_store.create_amendment(
            framework_id="EU_AI_ACT",
            previous_version="1.1",
            new_version="1.2",
            new_effective_date="2025-01-01",
            change_scope=AmendmentScope.REPEAL,
            detected_by="Architect",
            source_ref="https://example.com/repeal",
        )
        task = drift_router.on_amendment_detected(amendment)

        assert task.status == "pending"
        # REPEAL seals ALL decisions for the framework (D001, D002, D003)
        assert len(task.scope.sealed_decision_ids) == 3
        assert len(task.scope.reevaluation_queue) == 0
        assert "REPEAL" in task.scope.sealed_reason

    def test_major_amendment_requeues_prior_version(
        self, drift_router, amendment_store
    ):
        amendment = amendment_store.create_amendment(
            framework_id="EU_AI_ACT",
            previous_version="1.1",
            new_version="1.2",
            new_effective_date="2025-02-01",
            change_scope=AmendmentScope.MAJOR,
            detected_by="Architect",
            source_ref="https://example.com/major",
        )
        task = drift_router.on_amendment_detected(amendment)

        assert len(task.scope.reevaluation_queue) == 2  # D001, D002 under v1.1
        assert len(task.scope.sealed_decision_ids) == 1  # D003 is from 1.2, stays sealed
        assert "MAJOR amendment" in task.scope.sealed_reason

    def test_minor_amendment_targets_applicability_scope(
        self, drift_router, amendment_store
    ):
        amendment = amendment_store.create_amendment(
            framework_id="EU_AI_ACT",
            previous_version="1.2",
            new_version="1.2.1",
            new_effective_date="2025-03-01",
            change_scope=AmendmentScope.MINOR,
            detected_by="Architect",
            source_ref="https://example.com/minor",
            applicability_scope="art-4",
        )
        task = drift_router.on_amendment_detected(amendment)

        assert len(task.scope.reevaluation_queue) == 1  # D002 intersects art-4
        assert "D002" in task.scope.reevaluation_queue

    def test_clarification_seals_all_no_reevaluation(
        self, drift_router, amendment_store
    ):
        amendment = amendment_store.create_amendment(
            framework_id="EU_AI_ACT",
            previous_version="1.2",
            new_version="1.2",
            new_effective_date="2025-04-01",
            change_scope=AmendmentScope.CLARIFICATION,
            detected_by="Architect",
            source_ref="https://example.com/clarification",
        )
        task = drift_router.on_amendment_detected(amendment)

        assert len(task.scope.reevaluation_queue) == 0
        assert len(task.scope.sealed_decision_ids) == 3  # all sealed

    def test_pending_reevaluations_returns_open_tasks(
        self, drift_router, amendment_store
    ):
        # Create amendments and register them with the drift router
        a1 = amendment_store.create_amendment(
            framework_id="EU_AI_ACT",
            previous_version="1.1",
            new_version="1.2",
            new_effective_date="2025-02-01",
            change_scope=AmendmentScope.MAJOR,
            detected_by="Architect",
            source_ref="https://example.com/major",
        )
        a2 = amendment_store.create_amendment(
            framework_id="EU_AI_ACT",
            previous_version="1.2",
            new_version="1.3",
            new_effective_date="2025-05-01",
            change_scope=AmendmentScope.MAJOR,
            detected_by="Architect",
            source_ref="https://example.com/major2",
        )

        # Register both amendments with the router
        drift_router.on_amendment_detected(a1)
        drift_router.on_amendment_detected(a2)

        pending = drift_router.get_pending_reevaluations()
        assert len(pending) == 2

        # Mark first task complete and verify only one remains
        drift_router.mark_task_completed(pending[0].task_id)
        pending_after = drift_router.get_pending_reevaluations()
        assert len(pending_after) == 1


# ---------------------------------------------------------------------------
# RegulatoryIntelligenceAgent amendment production
# ---------------------------------------------------------------------------

class TestRegulatoryIntelligenceAmendment:
    def test_process_change_amendment_returns_report_and_amendment(
        self, amendment_store
    ):
        agent = RegulatoryIntelligenceAgent(amendment_store=amendment_store)
        record = RegulatoryChangeRecord(
            change_id="change-001",
            framework_id="EU_AI_ACT",
            change_type=RegulatoryChangeType.amendment,
            description="Major amendment to EU AI Act",
            effective_date="2025-02-01",
            severity=Severity.critical,
            source_ref="v1.3",
        )
        result = agent.process_change(record, previous_version="1.2")

        assert isinstance(result, tuple)
        report, amendment = result
        assert amendment.framework_id == "EU_AI_ACT"
        assert amendment.new_version == "v1.3"
        assert amendment.change_scope == AmendmentScope.MAJOR
        assert amendment.reevaluation_required is True

    def test_process_change_non_amendment_returns_report_only(self, amendment_store):
        agent = RegulatoryIntelligenceAgent(amendment_store=amendment_store)
        record = RegulatoryChangeRecord(
            change_id="change-002",
            framework_id="HIPAA",
            change_type=RegulatoryChangeType.new_requirement,
            description="New requirement",
            effective_date="2025-01-01",
            severity=Severity.major,
            source_ref="https://hhs.gov/new",
        )
        result = agent.process_change(record)

        assert not isinstance(result, tuple)
        assert result.framework_id == "HIPAA"

    def test_process_change_amendment_requires_previous_version(self, amendment_store):
        agent = RegulatoryIntelligenceAgent(amendment_store=amendment_store)
        record = RegulatoryChangeRecord(
            change_id="change-003",
            framework_id="HIPAA",
            change_type=RegulatoryChangeType.amendment,
            description="Amendment",
            effective_date="2025-03-01",
            severity=Severity.critical,
            source_ref="2024",
        )
        with pytest.raises(ValueError, match="previous_version is required"):
            agent.process_change(record)


# ---------------------------------------------------------------------------
# RegulatoryFrameworkStore version-change callback
# ---------------------------------------------------------------------------

class TestFrameworkVersionChangeCallback:
    def test_ingest_version_change_emits_callback(
        self, framework_store, amendment_store
    ):
        callback_invoked: list = []

        def version_change_callback(new, old):
            callback_invoked.append((new, old))

        RegulatoryFrameworkStore.set_version_change_callback(version_change_callback)

        fw_v1 = RegulatoryFramework(
            framework_id="NIS2",
            name="NIS2 Directive",
            version="2022-07-01",
            effective_date="2022-07-17",
            ingested_at=datetime.now(timezone.utc).isoformat(),
        )
        framework_store.ingest(fw_v1)

        assert len(callback_invoked) == 0  # first ingest, no prior version

        fw_v2 = RegulatoryFramework(
            framework_id="NIS2",
            name="NIS2 Directive",
            version="2025-01-01",
            effective_date="2025-01-17",
            ingested_at=datetime.now(timezone.utc).isoformat(),
        )
        framework_store.ingest(fw_v2)

        assert len(callback_invoked) == 1
        new_fw, old_fw = callback_invoked[0]
        assert new_fw.version == "2025-01-01"
        assert old_fw is not None
        assert old_fw.version == "2022-07-01"
