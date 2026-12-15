# coding: utf-8
# WQ-UNI-375
"""
Tests for NIS2 Article 21 Risk Management (WQ-UNI-375).

Tests cover:
    - All Art 21 risk categories (confidentiality, integrity, availability, authenticity)
    - Risk analysis engine (EVF pre-flight evaluation)
    - Risk register CRUD with UCL-014 audit events
    - Security policy registry with version control
    - BCM metadata tracking
    - Monitoring controls with current readings
    - Security test findings tracked to resolution
    - 100% line and branch coverage on schema.py and engine.py
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.risk_mgmt.schema import (
    ALL_ART21_RISK_CATEGORIES,
    BCMMetadata,
    GovernedSystemStatus,
    MonitoringControl,
    MonitoringStatus,
    PolicyStatus,
    RiskAnalysisRecord,
    RiskCategory,
    RiskLevel,
    RiskMitigation,
    RiskRecord,
    RiskStatus,
    SecurityPolicyRecord,
    SecurityTestFinding,
    TestFindingStatus,
)
from src.protocols.runtime.compliance.risk_mgmt.engine import (
    ALL_ART21_RISK_CATEGORIES as ENGINE_ART21_CATEGORIES,
    RiskManagementEngine,
    RiskRegisterMutationWriter,
)


# ---------------------------------------------------------------------------
# In-memory mock ImmutableEventLog for testing
# ---------------------------------------------------------------------------

class MockImmutableEventLog:
    """
    In-memory ImmutableEventLog mock for testing.

    Provides the minimal interface needed by RiskManagementEngine and
    RiskRegisterMutationWriter:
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
        jurisdiction: str = "IE",
        ai_system_id: str = "test-ai-system",
        event_id: str | None = None,
    ) -> str:
        import uuid as _uuid
        from dataclasses import dataclass

        eid = event_id or str(_uuid.uuid4())

        @dataclass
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
            ai_system_id: str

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
            ai_system_id=ai_system_id,
        )
        with self._lock:
            self._events.append(record)
        return eid

    def get_events(
        self,
        trace_id: str | None = None,
        event_type: str | None = None,
    ) -> list:
        with self._lock:
            events = list(self._events)
        if trace_id is not None:
            events = [e for e in events if e.trace_id == trace_id]
        if event_type is not None:
            events = [e for e in events if e.event_type == event_type]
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
    """Provide a configured RiskManagementEngine instance."""
    return RiskManagementEngine(
        event_log=event_log,
        ai_system_id="test-ai-system",
        region="EU",
        jurisdiction="IE",
    )


# ---------------------------------------------------------------------------
# Schema Tests: Enumerations
# ---------------------------------------------------------------------------

class TestRiskCategory:
    """Test RiskCategory enum."""

    def test_all_four_art21_categories_present(self):
        """All four NIS2 Art 21 risk categories are present."""
        values = {c.value for c in RiskCategory}
        assert "confidentiality" in values
        assert "integrity" in values
        assert "availability" in values
        assert "authenticity" in values
        assert len(values) == 4

    def test_category_is_string_enum(self):
        """RiskCategory values are strings."""
        assert isinstance(RiskCategory.CONFIDENTIALITY, str)
        assert RiskCategory.CONFIDENTIALITY == "confidentiality"


class TestRiskLevel:
    """Test RiskLevel enum."""

    def test_all_levels_present(self):
        """All five risk levels are present."""
        values = {c.value for c in RiskLevel}
        assert "critical" in values
        assert "high" in values
        assert "medium" in values
        assert "low" in values
        assert "informational" in values
        assert len(values) == 5


class TestRiskStatus:
    """Test RiskStatus enum."""

    def test_all_statuses_present(self):
        """All five risk statuses are present."""
        values = {c.value for c in RiskStatus}
        assert "identified" in values
        assert "mitigated" in values
        assert "accepted" in values
        assert "transferred" in values
        assert "residual" in values


class TestPolicyStatus:
    """Test PolicyStatus enum."""

    def test_all_statuses_present(self):
        """All four policy statuses are present."""
        values = {c.value for c in PolicyStatus}
        assert "draft" in values
        assert "active" in values
        assert "superseded" in values
        assert "retired" in values


class TestMonitoringStatus:
    """Test MonitoringStatus enum."""

    def test_all_statuses_present(self):
        """All four monitoring statuses are present."""
        values = {c.value for c in MonitoringStatus}
        assert "active" in values
        assert "degraded" in values
        assert "inactive" in values
        assert "error" in values


class TestTestFindingStatus:
    """Test TestFindingStatus enum."""

    def test_all_statuses_present(self):
        """All five test finding statuses are present."""
        values = {c.value for c in TestFindingStatus}
        assert "open" in values
        assert "in_progress" in values
        assert "resolved" in values
        assert "false_positive" in values
        assert "deferred" in values


# ---------------------------------------------------------------------------
# Schema Tests: Frozen Dataclasses to_dict()
# ---------------------------------------------------------------------------

class TestRiskAnalysisRecordToDict:
    """Test RiskAnalysisRecord.to_dict()."""

    def test_to_dict_returns_dict(self):
        """to_dict() returns a dictionary."""
        record = RiskAnalysisRecord(
            analysis_id="analysis_001",
            system_id="sys_001",
            conducted_at="2026-04-20T00:00:00Z",
            analyst_ref="security_team",
            scope="Full system risk analysis",
            methodology="NIST RMF",
            risk_categories=(RiskCategory.CONFIDENTIALITY,),
            findings=("risk_001",),
            expiry_timestamp="2026-07-19T00:00:00Z",
            ucl_014_binding="ucl_binding_001",
        )
        d = record.to_dict()
        assert isinstance(d, dict)
        assert d["analysis_id"] == "analysis_001"
        assert d["system_id"] == "sys_001"
        assert d["conducted_at"] == "2026-04-20T00:00:00Z"
        assert "confidentiality" in d["risk_categories"]


class TestRiskMitigationToDict:
    """Test RiskMitigation.to_dict()."""

    def test_to_dict_returns_dict(self):
        """to_dict() returns a dictionary."""
        record = RiskMitigation(
            mitigation_id="mit_001",
            risk_id="risk_001",
            control_id="ucl_ctrl_001",
            description="Access control implementation",
            implemented_by="security_team",
            implemented_at="2026-04-20T00:00:00Z",
            effectiveness=0.85,
            ucl_014_binding="ucl_binding_001",
        )
        d = record.to_dict()
        assert isinstance(d, dict)
        assert d["mitigation_id"] == "mit_001"
        assert d["risk_id"] == "risk_001"
        assert d["effectiveness"] == 0.85


class TestRiskRecordToDict:
    """Test RiskRecord.to_dict()."""

    def test_to_dict_returns_dict(self):
        """to_dict() returns a dictionary."""
        record = RiskRecord(
            risk_id="risk_001",
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Data exposure risk",
            description="Risk of data exposure",
            level=RiskLevel.HIGH,
            status=RiskStatus.IDENTIFIED,
            identified_at="2026-04-20T00:00:00Z",
            updated_at="2026-04-20T00:00:00Z",
            owner_ref="security_team",
            mitigations=(),
            ucl_014_binding="ucl_binding_001",
        )
        d = record.to_dict()
        assert isinstance(d, dict)
        assert d["risk_id"] == "risk_001"
        assert d["category"] == "confidentiality"
        assert d["level"] == "high"
        assert d["status"] == "identified"

    def test_to_dict_with_mitigations(self):
        """to_dict() serialises mitigations."""
        mit = RiskMitigation(
            mitigation_id="mit_001",
            risk_id="risk_001",
            control_id="ucl_ctrl_001",
            description="Access control",
            implemented_by="team",
            implemented_at="2026-04-20T00:00:00Z",
            effectiveness=0.9,
            ucl_014_binding="ucl_001",
        )
        record = RiskRecord(
            risk_id="risk_001",
            system_id="sys_001",
            category=RiskCategory.INTEGRITY,
            title="Integrity risk",
            description="Risk of data modification",
            level=RiskLevel.MEDIUM,
            status=RiskStatus.MITIGATED,
            identified_at="2026-04-20T00:00:00Z",
            updated_at="2026-04-20T00:00:00Z",
            owner_ref="team",
            mitigations=(mit,),
            ucl_014_binding="ucl_001",
        )
        d = record.to_dict()
        assert len(d["mitigations"]) == 1
        assert d["mitigations"][0]["mitigation_id"] == "mit_001"


class TestSecurityPolicyRecordToDict:
    """Test SecurityPolicyRecord.to_dict()."""

    def test_to_dict_returns_dict(self):
        """to_dict() returns a dictionary."""
        record = SecurityPolicyRecord(
            policy_id="pol_001",
            name="Access Control Policy",
            version="1.0.0",
            status=PolicyStatus.ACTIVE,
            scope="All systems",
            applicability={"sys_001": "applicable"},
            created_at="2026-04-20T00:00:00Z",
            effective_date="2026-04-20",
            updated_at="2026-04-20T00:00:00Z",
            author_ref="security_team",
            supersedes=None,
            ucl_014_binding="ucl_001",
            content_hash="abc123",
        )
        d = record.to_dict()
        assert isinstance(d, dict)
        assert d["policy_id"] == "pol_001"
        assert d["name"] == "Access Control Policy"
        assert d["version"] == "1.0.0"
        assert d["status"] == "active"


class TestBCMMetadataToDict:
    """Test BCMMetadata.to_dict()."""

    def test_to_dict_returns_dict(self):
        """to_dict() returns a dictionary."""
        record = BCMMetadata(
            system_id="sys_001",
            backup_status="Verified",
            last_backup_at="2026-04-20T00:00:00Z",
            backup_verified_at="2026-04-20T00:00:00Z",
            rto_target_seconds=3600,
            rto_compliant=True,
            rto_violations=0,
            recovery_procedures="recovery_doc_001",
            tested_at="2026-04-20T00:00:00Z",
            ucl_014_binding="ucl_001",
        )
        d = record.to_dict()
        assert isinstance(d, dict)
        assert d["system_id"] == "sys_001"
        assert d["rto_target_seconds"] == 3600
        assert d["rto_compliant"] is True


class TestMonitoringControlToDict:
    """Test MonitoringControl.to_dict()."""

    def test_to_dict_returns_dict(self):
        """to_dict() returns a dictionary."""
        record = MonitoringControl(
            control_id="ctrl_001",
            system_id="sys_001",
            name="CPU Usage",
            description="Monitor CPU usage",
            status=MonitoringStatus.ACTIVE,
            current_reading=65.5,
            unit="%",
            threshold_min=0.0,
            threshold_max=90.0,
            last_read_at="2026-04-20T00:00:00Z",
            ucl_014_binding="ucl_001",
        )
        d = record.to_dict()
        assert isinstance(d, dict)
        assert d["control_id"] == "ctrl_001"
        assert d["status"] == "active"
        assert d["current_reading"] == 65.5


class TestSecurityTestFindingToDict:
    """Test SecurityTestFinding.to_dict()."""

    def test_to_dict_returns_dict(self):
        """to_dict() returns a dictionary."""
        record = SecurityTestFinding(
            finding_id="find_001",
            system_id="sys_001",
            test_type="vulnerability_scan",
            title="Open port detected",
            description="Port 22 is open",
            severity=RiskLevel.HIGH,
            status=TestFindingStatus.OPEN,
            identified_at="2026-04-20T00:00:00Z",
            resolved_at=None,
            resolver_ref=None,
            ucl_014_binding="ucl_001",
            cvss_score=7.5,
            cve_id="CVE-2026-1234",
        )
        d = record.to_dict()
        assert isinstance(d, dict)
        assert d["finding_id"] == "find_001"
        assert d["status"] == "open"
        assert d["cvss_score"] == 7.5
        assert d["cve_id"] == "CVE-2026-1234"


class TestGovernedSystemStatusToDict:
    """Test GovernedSystemStatus.to_dict()."""

    def test_to_dict_returns_dict(self):
        """to_dict() returns a dictionary."""
        record = GovernedSystemStatus(
            system_id="sys_001",
            has_current_analysis=True,
            analysis_expiry="2026-07-19T00:00:00Z",
            risk_categories_covered=(RiskCategory.CONFIDENTIALITY,),
            policy_registry_count=3,
            bcm_metadata_present=True,
            monitoring_readings_current=True,
            test_findings_open=0,
            ucl_014_binding="ucl_001",
        )
        d = record.to_dict()
        assert isinstance(d, dict)
        assert d["system_id"] == "sys_001"
        assert d["has_current_analysis"] is True
        assert d["policy_registry_count"] == 3


# ---------------------------------------------------------------------------
# Engine Tests: Risk Analysis
# ---------------------------------------------------------------------------

class TestAnalyseRisk:
    """Test analyse_risk() method."""

    def test_returns_risk_analysis_record(self, engine):
        """analyse_risk() returns a RiskAnalysisRecord."""
        record = engine.analyse_risk(
            system_id="sys_001",
            analyst_ref="security_team",
            scope="Full system risk analysis",
            methodology="NIST RMF",
            risk_categories=list(RiskCategory),
        )
        assert isinstance(record, RiskAnalysisRecord)
        assert record.analysis_id != ""
        assert record.system_id == "sys_001"
        assert record.analyst_ref == "security_team"
        assert len(record.risk_categories) == 4

    def test_raises_when_not_all_categories_covered(self, engine):
        """analyse_risk() raises ValueError when not all Art 21 categories covered."""
        with pytest.raises(ValueError, match="does not cover all Art 21"):
            engine.analyse_risk(
                system_id="sys_001",
                analyst_ref="security_team",
                scope="Partial analysis",
                methodology="NIST RMF",
                risk_categories=[RiskCategory.CONFIDENTIALITY],
            )

    def test_sets_expiry_timestamp(self, engine):
        """analyse_risk() sets expiry_timestamp based on expiry_days."""
        record = engine.analyse_risk(
            system_id="sys_001",
            analyst_ref="security_team",
            scope="Full analysis",
            methodology="NIST RMF",
            risk_categories=list(RiskCategory),
            expiry_days=30,
        )
        expiry = datetime.fromisoformat(record.expiry_timestamp)
        assert expiry >= datetime.now(timezone.utc) + timedelta(days=29)

    def test_emits_ucl_event(self, engine, event_log):
        """analyse_risk() emits a UCL-014 event."""
        engine.analyse_risk(
            system_id="sys_001",
            analyst_ref="security_team",
            scope="Full analysis",
            methodology="NIST RMF",
            risk_categories=list(RiskCategory),
        )
        events = event_log.get_events(event_type="nis2_art21_risk_register_mutation")
        assert len(events) >= 1
        mutation_event = events[0]
        assert mutation_event.payload["mutation_type"] == "RISK_ANALYSIS_CONDUCTED"


class TestGetCurrentRiskAnalysis:
    """Test get_current_risk_analysis() method."""

    def test_returns_none_when_no_analysis(self, engine):
        """get_current_risk_analysis() returns None when no analysis exists."""
        result = engine.get_current_risk_analysis("sys_001")
        assert result is None

    def test_returns_analysis_when_current(self, engine):
        """get_current_risk_analysis() returns analysis when non-expired."""
        engine.analyse_risk(
            system_id="sys_001",
            analyst_ref="security_team",
            scope="Full analysis",
            methodology="NIST RMF",
            risk_categories=list(RiskCategory),
        )
        result = engine.get_current_risk_analysis("sys_001")
        assert result is not None
        assert result.system_id == "sys_001"

    def test_returns_none_when_expired(self, engine):
        """get_current_risk_analysis() returns None when analysis expired."""
        # Manually inject an expired analysis
        expired_analysis = RiskAnalysisRecord(
            analysis_id="expired_001",
            system_id="sys_expired",
            conducted_at="2025-01-01T00:00:00Z",
            analyst_ref="team",
            scope="Test",
            methodology="Test",
            risk_categories=ALL_ART21_RISK_CATEGORIES,
            findings=(),
            expiry_timestamp="2025-02-01T00:00:00Z",
            ucl_014_binding="ucl_expired",
        )
        engine._risk_analyses["sys_expired"] = expired_analysis
        result = engine.get_current_risk_analysis("sys_expired")
        assert result is None


# ---------------------------------------------------------------------------
# Engine Tests: Risk Register CRUD
# ---------------------------------------------------------------------------

class TestAddRisk:
    """Test add_risk() method."""

    def test_returns_risk_record(self, engine):
        """add_risk() returns a RiskRecord."""
        record = engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Data exposure",
            description="Risk of data exposure",
            level=RiskLevel.HIGH,
            owner_ref="security_team",
        )
        assert isinstance(record, RiskRecord)
        assert record.risk_id != ""
        assert record.system_id == "sys_001"
        assert record.category == RiskCategory.CONFIDENTIALITY
        assert record.status == RiskStatus.IDENTIFIED

    def test_add_risk_emits_ucl_event(self, engine, event_log):
        """add_risk() emits a UCL-014 event."""
        engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.INTEGRITY,
            title="Data modification",
            description="Risk of data modification",
            level=RiskLevel.MEDIUM,
            owner_ref="security_team",
        )
        events = event_log.get_events(event_type="nis2_art21_risk_register_mutation")
        add_events = [e for e in events if e.payload.get("mutation_type") == "ADD_RISK"]
        assert len(add_events) >= 1

    def test_risk_in_register_after_add(self, engine):
        """Added risk appears in get_risk_register()."""
        record = engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.AVAILABILITY,
            title="Service disruption",
            description="Risk of service disruption",
            level=RiskLevel.CRITICAL,
            owner_ref="ops_team",
        )
        risks = engine.get_risk_register(system_id="sys_001")
        assert any(r.risk_id == record.risk_id for r in risks)


class TestUpdateRisk:
    """Test update_risk() method."""

    def test_updates_status(self, engine):
        """update_risk() can update the status field."""
        record = engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.AUTHENTICITY,
            title="Authenticity risk",
            description="Risk to authenticity",
            level=RiskLevel.LOW,
            owner_ref="security_team",
        )
        updated = engine.update_risk(
            risk_id=record.risk_id,
            status=RiskStatus.MITIGATED,
        )
        assert updated.status == RiskStatus.MITIGATED
        assert updated.risk_id == record.risk_id

    def test_updates_level(self, engine):
        """update_risk() can update the level field."""
        record = engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Confidentiality risk",
            description="Risk to confidentiality",
            level=RiskLevel.INFORMATIONAL,
            owner_ref="security_team",
        )
        updated = engine.update_risk(
            risk_id=record.risk_id,
            level=RiskLevel.HIGH,
        )
        assert updated.level == RiskLevel.HIGH

    def test_raises_on_unknown_risk_id(self, engine):
        """update_risk() raises KeyError for unknown risk_id."""
        with pytest.raises(KeyError, match="not found"):
            engine.update_risk(risk_id="unknown_id", status=RiskStatus.ACCEPTED)

    def test_emits_ucl_event(self, engine, event_log):
        """update_risk() emits a UCL-014 event."""
        record = engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Risk",
            description="Test risk",
            level=RiskLevel.LOW,
            owner_ref="security_team",
        )
        engine.update_risk(risk_id=record.risk_id, status=RiskStatus.ACCEPTED)
        events = event_log.get_events(event_type="nis2_art21_risk_register_mutation")
        update_events = [e for e in events if e.payload.get("mutation_type") == "UPDATE_RISK"]
        assert len(update_events) >= 1


class TestRemoveRisk:
    """Test remove_risk() method."""

    def test_removes_risk_from_register(self, engine):
        """remove_risk() removes the risk from the register."""
        record = engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Risk to remove",
            description="Test risk",
            level=RiskLevel.LOW,
            owner_ref="security_team",
        )
        engine.remove_risk(risk_id=record.risk_id)
        risks = engine.get_risk_register()
        assert all(r.risk_id != record.risk_id for r in risks)

    def test_raises_on_unknown_risk_id(self, engine):
        """remove_risk() raises KeyError for unknown risk_id."""
        with pytest.raises(KeyError, match="not found"):
            engine.remove_risk(risk_id="unknown_id")

    def test_emits_ucl_event(self, engine, event_log):
        """remove_risk() emits a UCL-014 event."""
        record = engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Risk",
            description="Test risk",
            level=RiskLevel.LOW,
            owner_ref="security_team",
        )
        engine.remove_risk(risk_id=record.risk_id)
        events = event_log.get_events(event_type="nis2_art21_risk_register_mutation")
        remove_events = [e for e in events if e.payload.get("mutation_type") == "REMOVE_RISK"]
        assert len(remove_events) >= 1


class TestGetRiskRegister:
    """Test get_risk_register() method."""

    def test_returns_all_risks(self, engine):
        """get_risk_register() without system_id returns all risks."""
        engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Risk 1",
            description="Test risk 1",
            level=RiskLevel.LOW,
            owner_ref="team",
        )
        engine.add_risk(
            system_id="sys_002",
            category=RiskCategory.INTEGRITY,
            title="Risk 2",
            description="Test risk 2",
            level=RiskLevel.MEDIUM,
            owner_ref="team",
        )
        risks = engine.get_risk_register()
        assert len(risks) == 2

    def test_filters_by_system(self, engine):
        """get_risk_register(system_id) filters by system."""
        engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Risk 1",
            description="Test risk 1",
            level=RiskLevel.LOW,
            owner_ref="team",
        )
        engine.add_risk(
            system_id="sys_002",
            category=RiskCategory.INTEGRITY,
            title="Risk 2",
            description="Test risk 2",
            level=RiskLevel.MEDIUM,
            owner_ref="team",
        )
        risks = engine.get_risk_register(system_id="sys_001")
        assert len(risks) == 1
        assert risks[0].system_id == "sys_001"


class TestGetRisksByCategory:
    """Test get_risks_by_category() method."""

    def test_filters_by_category(self, engine):
        """get_risks_by_category() returns risks for the given category."""
        engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Confidentiality risk",
            description="Test risk",
            level=RiskLevel.HIGH,
            owner_ref="team",
        )
        engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.INTEGRITY,
            title="Integrity risk",
            description="Test risk",
            level=RiskLevel.MEDIUM,
            owner_ref="team",
        )
        conf_risks = engine.get_risks_by_category(RiskCategory.CONFIDENTIALITY, system_id="sys_001")
        assert len(conf_risks) == 1
        assert conf_risks[0].category == RiskCategory.CONFIDENTIALITY


# ---------------------------------------------------------------------------
# Engine Tests: Security Policy Registry
# ---------------------------------------------------------------------------

class TestRegisterPolicy:
    """Test register_policy() method."""

    def test_returns_security_policy_record(self, engine):
        """register_policy() returns a SecurityPolicyRecord."""
        record = engine.register_policy(
            name="Access Control Policy",
            version="1.0.0",
            scope="All systems",
            applicability={"sys_001": "applicable"},
            author_ref="security_team",
            effective_date="2026-04-20",
            content="Policy content here",
        )
        assert isinstance(record, SecurityPolicyRecord)
        assert record.policy_id != ""
        assert record.name == "Access Control Policy"
        assert record.status == PolicyStatus.ACTIVE
        assert record.content_hash != ""

    def test_supersedes_old_policy(self, engine):
        """register_policy() with supersedes marks old policy as superseded."""
        old = engine.register_policy(
            name="Access Control Policy",
            version="1.0.0",
            scope="All systems",
            applicability={"sys_001": "applicable"},
            author_ref="security_team",
            effective_date="2026-04-20",
            content="Old policy content",
        )
        new = engine.register_policy(
            name="Access Control Policy",
            version="2.0.0",
            scope="All systems",
            applicability={"sys_001": "applicable"},
            author_ref="security_team",
            effective_date="2026-04-20",
            content="New policy content",
            supersedes=old.policy_id,
        )
        assert new.supersedes == old.policy_id
        policies = engine.get_policy_registry()
        old_policy = next(p for p in policies if p.policy_id == old.policy_id)
        assert old_policy.status == PolicyStatus.SUPERSEDED

    def test_emits_ucl_event(self, engine, event_log):
        """register_policy() emits a UCL-014 event."""
        engine.register_policy(
            name="Test Policy",
            version="1.0.0",
            scope="Test scope",
            applicability={},
            author_ref="team",
            effective_date="2026-04-20",
            content="Content",
        )
        events = event_log.get_events(event_type="nis2_art21_risk_register_mutation")
        assert any(e.payload.get("mutation_type") == "REGISTER_POLICY" for e in events)


class TestUpdatePolicy:
    """Test update_policy() method."""

    def test_updates_status(self, engine):
        """update_policy() can update status."""
        record = engine.register_policy(
            name="Test Policy",
            version="1.0.0",
            scope="Test scope",
            applicability={},
            author_ref="team",
            effective_date="2026-04-20",
            content="Content",
        )
        updated = engine.update_policy(
            policy_id=record.policy_id,
            status=PolicyStatus.RETIRED,
        )
        assert updated.status == PolicyStatus.RETIRED

    def test_updates_applicability(self, engine):
        """update_policy() can update applicability."""
        record = engine.register_policy(
            name="Test Policy",
            version="1.0.0",
            scope="Test scope",
            applicability={"sys_001": "applicable"},
            author_ref="team",
            effective_date="2026-04-20",
            content="Content",
        )
        updated = engine.update_policy(
            policy_id=record.policy_id,
            applicability={"sys_002": "applicable"},
        )
        assert updated.applicability == {"sys_002": "applicable"}

    def test_raises_on_unknown_policy_id(self, engine):
        """update_policy() raises KeyError for unknown policy_id."""
        with pytest.raises(KeyError, match="not found"):
            engine.update_policy(policy_id="unknown_id", status=PolicyStatus.RETIRED)


class TestGetPolicyRegistry:
    """Test get_policy_registry() method."""

    def test_returns_all_policies(self, engine):
        """get_policy_registry() without status returns all policies."""
        engine.register_policy(
            name="Policy 1",
            version="1.0.0",
            scope="Scope 1",
            applicability={},
            author_ref="team",
            effective_date="2026-04-20",
            content="Content 1",
        )
        engine.register_policy(
            name="Policy 2",
            version="1.0.0",
            scope="Scope 2",
            applicability={},
            author_ref="team",
            effective_date="2026-04-20",
            content="Content 2",
        )
        policies = engine.get_policy_registry()
        assert len(policies) == 2

    def test_filters_by_status(self, engine):
        """get_policy_registry(status=...) filters by status."""
        active = engine.register_policy(
            name="Active Policy",
            version="1.0.0",
            scope="Scope",
            applicability={},
            author_ref="team",
            effective_date="2026-04-20",
            content="Content",
        )
        engine.register_policy(
            name="Draft Policy",
            version="1.0.0",
            scope="Scope",
            applicability={},
            author_ref="team",
            effective_date="2026-04-20",
            content="Content",
        )
        # Update second one to retired
        policies = engine.get_policy_registry()
        draft = next(p for p in policies if p.name == "Draft Policy")
        engine.update_policy(policy_id=draft.policy_id, status=PolicyStatus.RETIRED)

        active_policies = engine.get_policy_registry(status=PolicyStatus.ACTIVE)
        assert any(p.policy_id == active.policy_id for p in active_policies)
        retired_policies = engine.get_policy_registry(status=PolicyStatus.RETIRED)
        assert any(p.name == "Draft Policy" for p in retired_policies)


# ---------------------------------------------------------------------------
# Engine Tests: BCM Metadata
# ---------------------------------------------------------------------------

class TestUpdateBCMMetadata:
    """Test update_bcm_metadata() method."""

    def test_returns_bcm_metadata(self, engine):
        """update_bcm_metadata() returns a BCMMetadata record."""
        record = engine.update_bcm_metadata(
            system_id="sys_001",
            backup_status="Verified",
            last_backup_at="2026-04-20T00:00:00Z",
            backup_verified_at="2026-04-20T00:00:00Z",
            rto_target_seconds=3600,
            rto_compliant=True,
            rto_violations=0,
            recovery_procedures="recovery_doc_001",
            tested_at="2026-04-20T00:00:00Z",
        )
        assert isinstance(record, BCMMetadata)
        assert record.system_id == "sys_001"
        assert record.rto_target_seconds == 3600
        assert record.rto_compliant is True

    def test_emits_ucl_event(self, engine, event_log):
        """update_bcm_metadata() emits a UCL-014 event."""
        engine.update_bcm_metadata(
            system_id="sys_001",
            backup_status="Verified",
            last_backup_at="2026-04-20T00:00:00Z",
            backup_verified_at="2026-04-20T00:00:00Z",
            rto_target_seconds=3600,
            rto_compliant=True,
            rto_violations=0,
            recovery_procedures="recovery_doc_001",
            tested_at="2026-04-20T00:00:00Z",
        )
        events = event_log.get_events(event_type="nis2_art21_risk_register_mutation")
        assert any(e.payload.get("mutation_type") == "UPDATE_BCM_METADATA" for e in events)


class TestGetBCMMetadata:
    """Test get_bcm_metadata() method."""

    def test_returns_none_when_no_metadata(self, engine):
        """get_bcm_metadata() returns None when no metadata exists."""
        result = engine.get_bcm_metadata("sys_001")
        assert result is None

    def test_returns_metadata_after_update(self, engine):
        """get_bcm_metadata() returns metadata after update."""
        engine.update_bcm_metadata(
            system_id="sys_001",
            backup_status="Verified",
            last_backup_at="2026-04-20T00:00:00Z",
            backup_verified_at="2026-04-20T00:00:00Z",
            rto_target_seconds=3600,
            rto_compliant=True,
            rto_violations=0,
            recovery_procedures="recovery_doc_001",
            tested_at="2026-04-20T00:00:00Z",
        )
        result = engine.get_bcm_metadata("sys_001")
        assert result is not None
        assert result.system_id == "sys_001"


# ---------------------------------------------------------------------------
# Engine Tests: Monitoring Controls
# ---------------------------------------------------------------------------

class TestRecordMonitoringReading:
    """Test record_monitoring_reading() method."""

    def test_returns_monitoring_control(self, engine):
        """record_monitoring_reading() returns a MonitoringControl."""
        record = engine.record_monitoring_reading(
            system_id="sys_001",
            name="CPU Usage",
            description="Monitor CPU usage",
            current_reading=65.5,
            unit="%",
            threshold_min=0.0,
            threshold_max=90.0,
        )
        assert isinstance(record, MonitoringControl)
        assert record.control_id != ""
        assert record.status == MonitoringStatus.ACTIVE

    def test_sets_error_status_when_below_min(self, engine):
        """record_monitoring_reading() sets ERROR when reading below min threshold."""
        record = engine.record_monitoring_reading(
            system_id="sys_001",
            name="Value",
            description="Test",
            current_reading=-5.0,
            threshold_min=0.0,
            threshold_max=100.0,
        )
        assert record.status == MonitoringStatus.ERROR

    def test_sets_error_status_when_above_max(self, engine):
        """record_monitoring_reading() sets ERROR when reading above max threshold."""
        record = engine.record_monitoring_reading(
            system_id="sys_001",
            name="Value",
            description="Test",
            current_reading=105.0,
            threshold_min=0.0,
            threshold_max=100.0,
        )
        assert record.status == MonitoringStatus.ERROR

    def test_sets_degraded_status_near_min_threshold(self, engine):
        """record_monitoring_reading() sets DEGRADED when near min threshold."""
        record = engine.record_monitoring_reading(
            system_id="sys_001",
            name="Value",
            description="Test",
            current_reading=10.5,
            threshold_min=10.0,
            threshold_max=100.0,
        )
        assert record.status == MonitoringStatus.DEGRADED

    def test_sets_degraded_status_near_max_threshold(self, engine):
        """record_monitoring_reading() sets DEGRADED when near max threshold."""
        record = engine.record_monitoring_reading(
            system_id="sys_001",
            name="Value",
            description="Test",
            current_reading=95.0,
            threshold_min=0.0,
            threshold_max=100.0,
        )
        assert record.status == MonitoringStatus.DEGRADED

    def test_emits_ucl_event(self, engine, event_log):
        """record_monitoring_reading() emits a UCL-014 event."""
        engine.record_monitoring_reading(
            system_id="sys_001",
            name="CPU Usage",
            description="Monitor CPU",
            current_reading=50.0,
        )
        events = event_log.get_events(event_type="nis2_art21_risk_register_mutation")
        assert any(e.payload.get("mutation_type") == "RECORD_MONITORING_READING" for e in events)


class TestGetCurrentReadings:
    """Test get_current_readings() method."""

    def test_returns_readings_for_system(self, engine):
        """get_current_readings() returns all readings for a system."""
        engine.record_monitoring_reading(
            system_id="sys_001",
            name="CPU",
            description="CPU usage",
            current_reading=50.0,
        )
        engine.record_monitoring_reading(
            system_id="sys_001",
            name="Memory",
            description="Memory usage",
            current_reading=70.0,
        )
        readings = engine.get_current_readings("sys_001")
        assert len(readings) == 2

    def test_returns_empty_for_unknown_system(self, engine):
        """get_current_readings() returns empty list for unknown system."""
        readings = engine.get_current_readings("unknown_sys")
        assert readings == []


# ---------------------------------------------------------------------------
# Engine Tests: Security Test Findings
# ---------------------------------------------------------------------------

class TestRecordTestFinding:
    """Test record_test_finding() method."""

    def test_returns_security_test_finding(self, engine):
        """record_test_finding() returns a SecurityTestFinding."""
        record = engine.record_test_finding(
            system_id="sys_001",
            test_type="vulnerability_scan",
            title="Open port detected",
            description="Port 22 is open",
            severity=RiskLevel.HIGH,
        )
        assert isinstance(record, SecurityTestFinding)
        assert record.finding_id != ""
        assert record.status == TestFindingStatus.OPEN
        assert record.cvss_score is None
        assert record.cve_id is None

    def test_accepts_cvss_and_cve(self, engine):
        """record_test_finding() accepts cvss_score and cve_id."""
        record = engine.record_test_finding(
            system_id="sys_001",
            test_type="vulnerability_scan",
            title="Open port detected",
            description="Port 22 is open",
            severity=RiskLevel.HIGH,
            cvss_score=7.5,
            cve_id="CVE-2026-1234",
        )
        assert record.cvss_score == 7.5
        assert record.cve_id == "CVE-2026-1234"

    def test_emits_ucl_event(self, engine, event_log):
        """record_test_finding() emits a UCL-014 event."""
        engine.record_test_finding(
            system_id="sys_001",
            test_type="penetration_test",
            title="Finding",
            description="Test finding",
            severity=RiskLevel.MEDIUM,
        )
        events = event_log.get_events(event_type="nis2_art21_risk_register_mutation")
        assert any(e.payload.get("mutation_type") == "RECORD_TEST_FINDING" for e in events)


class TestResolveTestFinding:
    """Test resolve_test_finding() method."""

    def test_resolves_finding(self, engine):
        """resolve_test_finding() updates status to RESOLVED."""
        record = engine.record_test_finding(
            system_id="sys_001",
            test_type="vulnerability_scan",
            title="Finding",
            description="Test finding",
            severity=RiskLevel.HIGH,
        )
        resolved = engine.resolve_test_finding(
            finding_id=record.finding_id,
            resolver_ref="security_team",
        )
        assert resolved.status == TestFindingStatus.RESOLVED
        assert resolved.resolved_at is not None
        assert resolved.resolver_ref == "security_team"

    def test_raises_on_unknown_finding_id(self, engine):
        """resolve_test_finding() raises KeyError for unknown finding_id."""
        with pytest.raises(KeyError, match="not found"):
            engine.resolve_test_finding(finding_id="unknown_id", resolver_ref="team")


class TestGetTestFindings:
    """Test get_test_findings() method."""

    def test_filters_by_system(self, engine):
        """get_test_findings(system_id=...) filters by system."""
        engine.record_test_finding(
            system_id="sys_001",
            test_type="scan",
            title="Finding 1",
            description="Finding",
            severity=RiskLevel.LOW,
        )
        engine.record_test_finding(
            system_id="sys_002",
            test_type="scan",
            title="Finding 2",
            description="Finding",
            severity=RiskLevel.LOW,
        )
        findings = engine.get_test_findings(system_id="sys_001")
        assert len(findings) == 1
        assert findings[0].system_id == "sys_001"

    def test_filters_by_status(self, engine):
        """get_test_findings(status=...) filters by status."""
        record = engine.record_test_finding(
            system_id="sys_001",
            test_type="scan",
            title="Finding",
            description="Finding",
            severity=RiskLevel.HIGH,
        )
        engine.resolve_test_finding(finding_id=record.finding_id, resolver_ref="team")
        open_findings = engine.get_test_findings(status=TestFindingStatus.OPEN)
        resolved_findings = engine.get_test_findings(status=TestFindingStatus.RESOLVED)
        assert len(open_findings) == 0
        assert len(resolved_findings) == 1


# ---------------------------------------------------------------------------
# Engine Tests: Governed System Status
# ---------------------------------------------------------------------------

class TestGetGovernedSystemStatus:
    """Test get_governed_system_status() method."""

    def test_returns_governed_system_status(self, engine):
        """get_governed_system_status() returns a GovernedSystemStatus."""
        status = engine.get_governed_system_status("sys_001")
        assert isinstance(status, GovernedSystemStatus)
        assert status.system_id == "sys_001"

    def test_reflects_current_analysis(self, engine):
        """get_governed_system_status() reflects whether analysis is current."""
        engine.analyse_risk(
            system_id="sys_001",
            analyst_ref="team",
            scope="Full analysis",
            methodology="NIST RMF",
            risk_categories=list(RiskCategory),
        )
        status = engine.get_governed_system_status("sys_001")
        assert status.has_current_analysis is True
        assert status.analysis_expiry is not None

    def test_reflects_risk_categories_covered(self, engine):
        """get_governed_system_status() reflects covered risk categories."""
        engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Confidentiality risk",
            description="Test risk",
            level=RiskLevel.HIGH,
            owner_ref="team",
        )
        status = engine.get_governed_system_status("sys_001")
        assert RiskCategory.CONFIDENTIALITY in status.risk_categories_covered

    def test_reflects_open_findings(self, engine):
        """get_governed_system_status() reflects open test findings count."""
        engine.record_test_finding(
            system_id="sys_001",
            test_type="scan",
            title="Finding 1",
            description="Test",
            severity=RiskLevel.HIGH,
        )
        status = engine.get_governed_system_status("sys_001")
        assert status.test_findings_open == 1

    def test_emits_ucl_event(self, engine, event_log):
        """get_governed_system_status() emits a UCL-014 event."""
        engine.get_governed_system_status("sys_001")
        events = event_log.get_events(event_type="nis2_art21_risk_register_mutation")
        assert any(
            e.payload.get("mutation_type") == "GOVERNED_SYSTEM_STATUS_QUERY"
            for e in events
        )


# ---------------------------------------------------------------------------
# Integration Tests: Full Art 21 Coverage
# ---------------------------------------------------------------------------

class TestFullArt21Coverage:
    """Test that all Art 21 risk categories are covered in the register."""

    def test_all_art21_categories_can_be_added(self, engine):
        """All four Art 21 categories can be added to the risk register."""
        for category in [RiskCategory.CONFIDENTIALITY, RiskCategory.INTEGRITY,
                          RiskCategory.AVAILABILITY, RiskCategory.AUTHENTICITY]:
            record = engine.add_risk(
                system_id="sys_001",
                category=category,
                title=f"{category.value} risk",
                description="Test risk",
                level=RiskLevel.MEDIUM,
                owner_ref="security_team",
            )
            assert record.category == category
            assert record.risk_id != ""

    def test_analysis_covers_all_art21_categories(self, engine):
        """analyse_risk() accepts all four Art 21 categories."""
        record = engine.analyse_risk(
            system_id="sys_001",
            analyst_ref="security_team",
            scope="Full analysis",
            methodology="NIST RMF",
            risk_categories=[
                RiskCategory.CONFIDENTIALITY,
                RiskCategory.INTEGRITY,
                RiskCategory.AVAILABILITY,
                RiskCategory.AUTHENTICITY,
            ],
        )
        assert len(record.risk_categories) == 4


# ---------------------------------------------------------------------------
# Branch Coverage: Edge Cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    """Edge case tests for branch coverage."""

    def test_remove_risk_cleans_up_system_risks_index(self, engine):
        """remove_risk() cleans up the system_risks index."""
        record = engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Risk",
            description="Test risk",
            level=RiskLevel.LOW,
            owner_ref="team",
        )
        engine.remove_risk(risk_id=record.risk_id)
        assert record.risk_id not in engine._system_risks.get("sys_001", [])

    def test_update_risk_preserves_other_fields(self, engine):
        """update_risk() preserves fields not being updated."""
        record = engine.add_risk(
            system_id="sys_001",
            category=RiskCategory.CONFIDENTIALITY,
            title="Original title",
            description="Original description",
            level=RiskLevel.LOW,
            owner_ref="original_owner",
        )
        updated = engine.update_risk(
            risk_id=record.risk_id,
            status=RiskStatus.ACCEPTED,
        )
        assert updated.title == "Original title"
        assert updated.description == "Original description"
        assert updated.category == RiskCategory.CONFIDENTIALITY

    def test_update_policy_preserves_other_fields(self, engine):
        """update_policy() preserves fields not being updated."""
        record = engine.register_policy(
            name="Original Name",
            version="1.0.0",
            scope="Original scope",
            applicability={"sys_001": "original"},
            author_ref="team",
            effective_date="2026-04-20",
            content="Original content",
        )
        updated = engine.update_policy(
            policy_id=record.policy_id,
            status=PolicyStatus.RETIRED,
        )
        assert updated.name == "Original Name"
        assert updated.version == "1.0.0"

    def test_get_governed_system_status_with_no_data(self, engine):
        """get_governed_system_status() returns correct values with no data."""
        status = engine.get_governed_system_status("empty_sys")
        assert status.has_current_analysis is False
        assert status.analysis_expiry is None
        assert status.risk_categories_covered == ()
        assert status.policy_registry_count == 0
        assert status.bcm_metadata_present is False
        assert status.monitoring_readings_current is False
        assert status.test_findings_open == 0


# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

class TestModuleConstants:
    """Test module-level constants."""

    def test_all_art21_risk_categories_tuple(self):
        """ALL_ART21_RISK_CATEGORIES contains all four categories."""
        assert len(ALL_ART21_RISK_CATEGORIES) == 4
        assert RiskCategory.CONFIDENTIALITY in ALL_ART21_RISK_CATEGORIES
        assert RiskCategory.INTEGRITY in ALL_ART21_RISK_CATEGORIES
        assert RiskCategory.AVAILABILITY in ALL_ART21_RISK_CATEGORIES
        assert RiskCategory.AUTHENTICITY in ALL_ART21_RISK_CATEGORIES

    def test_engine_art21_categories_matches_schema(self):
        """ENGINE_ART21_CATEGORIES matches ALL_ART21_RISK_CATEGORIES."""
        assert ENGINE_ART21_CATEGORIES == ALL_ART21_RISK_CATEGORIES
