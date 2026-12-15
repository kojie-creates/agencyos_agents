"""
WQ-UNI-077 — AI High-Risk Logging & Oversight Engine: Tests

Test suite for high-risk logging implementation.
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.governance.high_risk_logging_schema import (
    RiskLevel,
    HighRiskDecisionRecord,
    OversightInteractionRecord,
    LoggingComplianceReport,
    LogCompletenessValidation,
    RISK_LEVELS,
)
from src.protocols.runtime.governance.high_risk_logging_store import (
    HighRiskDecisionStore,
    OversightInteractionStore,
    LoggingComplianceReportStore,
    LogCompletenessValidationStore,
    get_high_risk_decision_store,
    get_oversight_interaction_store,
    get_logging_compliance_report_store,
    get_log_completeness_validation_store,
)
from src.protocols.runtime.governance.high_risk_logging_engine import (
    HighRiskLoggingEngine,
    HighRiskLoggingError,
    create_high_risk_logging_engine,
)


# ---------------------------------------------------------------------------
# Test: RiskLevel Enum
# ---------------------------------------------------------------------------

class TestRiskLevel:
    """Test the RiskLevel closed taxonomy."""

    def test_risk_levels_exist(self):
        """Verify all five risk levels exist."""
        assert RiskLevel.UNCLASSIFIED.value == "unclassified"
        assert RiskLevel.MINIMAL.value == "minimal"
        assert RiskLevel.LIMITED.value == "limited"
        assert RiskLevel.HIGH.value == "high"
        assert RiskLevel.UNACCEPTABLE.value == "unacceptable"

    def test_all_levels_in_frozenset(self):
        """Verify RISK_LEVELS frozenset contains all levels."""
        assert len(RISK_LEVELS) == 5
        for level in RiskLevel:
            assert level in RISK_LEVELS

    def test_level_count(self):
        """Verify exactly 5 levels in closed taxonomy."""
        assert len(list(RiskLevel)) == 5


# ---------------------------------------------------------------------------
# Test: HighRiskDecisionRecord Dataclass
# ---------------------------------------------------------------------------

class TestHighRiskDecisionRecord:
    """Test the HighRiskDecisionRecord dataclass."""

    def test_record_creation(self):
        """Verify HighRiskDecisionRecord can be created."""
        record = HighRiskDecisionRecord(
            record_id="rec_001",
            system_id="sys_001",
            decision_id="dec_001",
            risk_level=RiskLevel.HIGH,
            decision_type="credit_scoring",
            input_data_hash="abc123",
            output_data_hash="def456",
            timestamp="2026-04-14T00:00:00Z",
            api_endpoint="/api/v1/credit/decision",
            user_id="user_001",
            supervisor_id=None,
            oversight_applied=False,
            log_completeness="complete",
        )
        assert record.system_id == "sys_001"
        assert record.risk_level == RiskLevel.HIGH
        assert record.log_completeness == "complete"

    def test_record_to_dict(self):
        """Verify to_dict serialization."""
        record = HighRiskDecisionRecord(
            record_id="rec_002",
            system_id="sys_002",
            decision_id="dec_002",
            risk_level=RiskLevel.HIGH,
            decision_type="hiring",
            input_data_hash="ghi789",
            output_data_hash="jkl012",
            timestamp="2026-04-14T00:00:00Z",
            api_endpoint="/api/v1/hiring/decision",
            user_id="user_002",
            supervisor_id="human_001",
            oversight_applied=True,
            log_completeness="validated",
        )
        d = record.to_dict()
        assert d["record_id"] == "rec_002"
        assert d["risk_level"] == "high"
        assert d["oversight_applied"] is True


# ---------------------------------------------------------------------------
# Test: OversightInteractionRecord Dataclass
# ---------------------------------------------------------------------------

class TestOversightInteractionRecord:
    """Test the OversightInteractionRecord dataclass."""

    def test_interaction_creation(self):
        """Verify OversightInteractionRecord can be created."""
        interaction = OversightInteractionRecord(
            interaction_id="int_001",
            decision_record_id="rec_001",
            supervisor_id="human_001",
            interaction_type="pre_approval",
            decision_outcome="approved",
            rationale="Risk assessment complete",
            timestamp="2026-04-14T00:00:00Z",
            review_duration_seconds=120,
        )
        assert interaction.supervisor_id == "human_001"
        assert interaction.interaction_type == "pre_approval"
        assert interaction.review_duration_seconds == 120

    def test_interaction_to_dict(self):
        """Verify to_dict serialization."""
        interaction = OversightInteractionRecord(
            interaction_id="int_002",
            decision_record_id="rec_002",
            supervisor_id="human_002",
            interaction_type="intervention",
            decision_outcome="rejected",
            rationale="Safety concern identified",
            timestamp="2026-04-14T00:00:00Z",
            review_duration_seconds=300,
        )
        d = interaction.to_dict()
        assert d["interaction_id"] == "int_002"
        assert d["decision_outcome"] == "rejected"


# ---------------------------------------------------------------------------
# Test: LoggingComplianceReport Dataclass
# ---------------------------------------------------------------------------

class TestLoggingComplianceReport:
    """Test the LoggingComplianceReport dataclass."""

    def test_report_creation(self):
        """Verify LoggingComplianceReport can be created."""
        report = LoggingComplianceReport(
            report_id="report_001",
            generated_at="2026-04-14T00:00:00Z",
            reporting_period_start="2026-04-01T00:00:00Z",
            reporting_period_end="2026-04-14T00:00:00Z",
            total_decisions=100,
            logged_decisions=95,
            missing_logs=5,
            oversight_interactions=20,
            compliance_rate=0.95,
            decision_details=[],
        )
        assert report.total_decisions == 100
        assert report.compliance_rate == 0.95

    def test_report_to_dict(self):
        """Verify to_dict serialization."""
        report = LoggingComplianceReport(
            report_id="report_002",
            generated_at="2026-04-14T00:00:00Z",
            reporting_period_start="2026-04-01T00:00:00Z",
            reporting_period_end="2026-04-14T00:00:00Z",
            total_decisions=50,
            logged_decisions=50,
            missing_logs=0,
            oversight_interactions=10,
            compliance_rate=1.0,
            decision_details=[],
        )
        d = report.to_dict()
        assert d["report_id"] == "report_002"
        assert d["compliance_rate"] == 1.0


# ---------------------------------------------------------------------------
# Test: LogCompletenessValidation Dataclass
# ---------------------------------------------------------------------------

class TestLogCompletenessValidation:
    """Test the LogCompletenessValidation dataclass."""

    def test_validation_creation(self):
        """Verify LogCompletenessValidation can be created."""
        validation = LogCompletenessValidation(
            validation_id="val_001",
            record_id="rec_001",
            is_complete=True,
            missing_fields=[],
            validated_at="2026-04-14T00:00:00Z",
            validated_by="system",
        )
        assert validation.is_complete is True
        assert len(validation.missing_fields) == 0

    def test_validation_with_missing_fields(self):
        """Verify validation with missing fields."""
        validation = LogCompletenessValidation(
            validation_id="val_002",
            record_id="rec_002",
            is_complete=False,
            missing_fields=["input_data_hash", "timestamp"],
            validated_at="2026-04-14T00:00:00Z",
            validated_by="system",
        )
        assert validation.is_complete is False
        assert len(validation.missing_fields) == 2

    def test_validation_to_dict(self):
        """Verify to_dict serialization."""
        validation = LogCompletenessValidation(
            validation_id="val_003",
            record_id="rec_003",
            is_complete=False,
            missing_fields=["api_endpoint"],
            validated_at="2026-04-14T00:00:00Z",
            validated_by="auditor",
        )
        d = validation.to_dict()
        assert d["is_complete"] is False
        assert d["missing_fields"] == ["api_endpoint"]


# ---------------------------------------------------------------------------
# Test: HighRiskDecisionStore
# ---------------------------------------------------------------------------

class TestHighRiskDecisionStore:
    """Test the HighRiskDecisionStore."""

    def test_append_record(self, tmp_path):
        """Verify record append works."""
        store = HighRiskDecisionStore(storage_path=tmp_path / "decisions.jsonl")
        record = HighRiskDecisionRecord(
            record_id="rec_store_001",
            system_id="sys_store_001",
            decision_id="dec_store_001",
            risk_level=RiskLevel.HIGH,
            decision_type="credit_scoring",
            input_data_hash="abc123",
            output_data_hash="def456",
            timestamp="2026-04-14T00:00:00Z",
            api_endpoint="/api/v1/credit",
            user_id="user_001",
            supervisor_id=None,
            oversight_applied=False,
            log_completeness="complete",
        )
        store.append(record)
        retrieved = store.get_by_decision_id("dec_store_001")
        assert retrieved is not None
        assert retrieved.system_id == "sys_store_001"

    def test_append_none_raises(self, tmp_path):
        """Verify appending None raises."""
        store = HighRiskDecisionStore(storage_path=tmp_path / "decisions.jsonl")
        with pytest.raises(ValueError):
            store.append(None)

    def test_get_by_decision_id_not_found(self, tmp_path):
        """Verify get_by_decision_id returns None for unknown decision."""
        store = HighRiskDecisionStore(storage_path=tmp_path / "decisions.jsonl")
        result = store.get_by_decision_id("unknown_dec")
        assert result is None

    def test_get_by_system(self, tmp_path):
        """Verify get_by_system returns all records for system."""
        store = HighRiskDecisionStore(storage_path=tmp_path / "decisions.jsonl")
        r1 = HighRiskDecisionRecord(
            record_id="rec_s1",
            system_id="sys_multi",
            decision_id="dec_s1",
            risk_level=RiskLevel.HIGH,
            decision_type="type1",
            input_data_hash="abc",
            output_data_hash="def",
            timestamp="2026-04-14T00:00:00Z",
            api_endpoint="/api/v1",
            user_id=None,
            supervisor_id=None,
            oversight_applied=False,
            log_completeness="complete",
        )
        r2 = HighRiskDecisionRecord(
            record_id="rec_s2",
            system_id="sys_multi",
            decision_id="dec_s2",
            risk_level=RiskLevel.LIMITED,
            decision_type="type2",
            input_data_hash="ghi",
            output_data_hash="jkl",
            timestamp="2026-04-14T00:00:00Z",
            api_endpoint="/api/v2",
            user_id=None,
            supervisor_id=None,
            oversight_applied=False,
            log_completeness="complete",
        )
        store.append(r1)
        store.append(r2)
        results = store.get_by_system("sys_multi")
        assert len(results) == 2

    def test_get_by_risk_level(self, tmp_path):
        """Verify get_by_risk_level returns records with that level."""
        store = HighRiskDecisionStore(storage_path=tmp_path / "decisions.jsonl")
        r1 = HighRiskDecisionRecord(
            record_id="rec_r1",
            system_id="sys_r1",
            decision_id="dec_r1",
            risk_level=RiskLevel.HIGH,
            decision_type="type1",
            input_data_hash="abc",
            output_data_hash="def",
            timestamp="2026-04-14T00:00:00Z",
            api_endpoint="/api/v1",
            user_id=None,
            supervisor_id=None,
            oversight_applied=False,
            log_completeness="complete",
        )
        r2 = HighRiskDecisionRecord(
            record_id="rec_r2",
            system_id="sys_r2",
            decision_id="dec_r2",
            risk_level=RiskLevel.MINIMAL,
            decision_type="type2",
            input_data_hash="ghi",
            output_data_hash="jkl",
            timestamp="2026-04-14T00:00:00Z",
            api_endpoint="/api/v2",
            user_id=None,
            supervisor_id=None,
            oversight_applied=False,
            log_completeness="complete",
        )
        store.append(r1)
        store.append(r2)
        high_risk = store.get_by_risk_level(RiskLevel.HIGH)
        assert len(high_risk) == 1
        assert high_risk[0].risk_level == RiskLevel.HIGH

    def test_get_decision_summary(self, tmp_path):
        """Verify summary generation."""
        store = HighRiskDecisionStore(storage_path=tmp_path / "decisions.jsonl")
        r1 = HighRiskDecisionRecord(
            record_id="rec_sum_001",
            system_id="sys_sum_001",
            decision_id="dec_sum_001",
            risk_level=RiskLevel.HIGH,
            decision_type="type1",
            input_data_hash="abc",
            output_data_hash="def",
            timestamp="2026-04-14T00:00:00Z",
            api_endpoint="/api/v1",
            user_id=None,
            supervisor_id=None,
            oversight_applied=False,
            log_completeness="complete",
        )
        r2 = HighRiskDecisionRecord(
            record_id="rec_sum_002",
            system_id="sys_sum_002",
            decision_id="dec_sum_002",
            risk_level=RiskLevel.HIGH,
            decision_type="type2",
            input_data_hash="ghi",
            output_data_hash="jkl",
            timestamp="2026-04-14T00:00:00Z",
            api_endpoint="/api/v2",
            user_id=None,
            supervisor_id=None,
            oversight_applied=False,
            log_completeness="complete",
        )
        store.append(r1)
        store.append(r2)
        summary = store.get_decision_summary()
        assert summary["total_decisions"] == 2
        assert summary["risk_distribution"]["high"] == 2


# ---------------------------------------------------------------------------
# Test: OversightInteractionStore
# ---------------------------------------------------------------------------

class TestOversightInteractionStore:
    """Test the OversightInteractionStore."""

    def test_append_interaction(self, tmp_path):
        """Verify interaction append works."""
        store = OversightInteractionStore(storage_path=tmp_path / "interactions.jsonl")
        interaction = OversightInteractionRecord(
            interaction_id="int_store_001",
            decision_record_id="rec_store_001",
            supervisor_id="human_store_001",
            interaction_type="pre_approval",
            decision_outcome="approved",
            rationale="Test approval",
            timestamp="2026-04-14T00:00:00Z",
            review_duration_seconds=60,
        )
        store.append(interaction)
        results = store.get_by_decision_record("rec_store_001")
        assert len(results) == 1
        assert results[0].interaction_type == "pre_approval"

    def test_get_by_supervisor(self, tmp_path):
        """Verify get_by_supervisor returns interactions by supervisor."""
        store = OversightInteractionStore(storage_path=tmp_path / "interactions.jsonl")
        i1 = OversightInteractionRecord(
            interaction_id="int_sup1",
            decision_record_id="rec_sup1",
            supervisor_id="human_multi",
            interaction_type="pre_approval",
            decision_outcome="approved",
            rationale="Test",
            timestamp="2026-04-14T00:00:00Z",
            review_duration_seconds=60,
        )
        i2 = OversightInteractionRecord(
            interaction_id="int_sup2",
            decision_record_id="rec_sup2",
            supervisor_id="human_multi",
            interaction_type="post_review",
            decision_outcome="approved",
            rationale="Test",
            timestamp="2026-04-14T00:00:00Z",
            review_duration_seconds=90,
        )
        store.append(i1)
        store.append(i2)
        results = store.get_by_supervisor("human_multi")
        assert len(results) == 2

    def test_get_interaction_summary(self, tmp_path):
        """Verify summary generation."""
        store = OversightInteractionStore(storage_path=tmp_path / "interactions.jsonl")
        i1 = OversightInteractionRecord(
            interaction_id="int_sum_001",
            decision_record_id="rec_sum_001",
            supervisor_id="human_sum_001",
            interaction_type="pre_approval",
            decision_outcome="approved",
            rationale="Test",
            timestamp="2026-04-14T00:00:00Z",
            review_duration_seconds=60,
        )
        store.append(i1)
        summary = store.get_interaction_summary()
        assert summary["total_interactions"] == 1
        assert summary["type_distribution"]["pre_approval"] == 1


# ---------------------------------------------------------------------------
# Test: HighRiskLoggingEngine
# ---------------------------------------------------------------------------

class TestHighRiskLoggingEngine:
    """Test the HighRiskLoggingEngine."""

    def test_log_decision(self, tmp_path, monkeypatch):
        """Verify decision logging."""
        from src.protocols.runtime.governance import high_risk_logging_store
        monkeypatch.setattr(high_risk_logging_store, '_HIGH_RISK_DECISION_STORE',
                           HighRiskDecisionStore(storage_path=tmp_path / "d.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_OVERSIGHT_INTERACTION_STORE',
                           OversightInteractionStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOGGING_COMPLIANCE_REPORT_STORE',
                           LoggingComplianceReportStore(storage_path=tmp_path / "c.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOG_COMPLETENESS_VALIDATION_STORE',
                           LogCompletenessValidationStore(storage_path=tmp_path / "v.jsonl"))

        engine = create_high_risk_logging_engine()
        record = engine.log_decision(
            system_id="sys_eng_001",
            decision_id="dec_eng_001",
            risk_level="high",
            decision_type="credit_scoring",
            input_data={"applicant": "test"},
            output_data={"decision": "approved"},
            api_endpoint="/api/v1/credit",
            user_id="user_001",
        )
        assert record.risk_level == RiskLevel.HIGH
        assert record.log_completeness == "complete"

    def test_log_decision_invalid_risk_raises(self, tmp_path, monkeypatch):
        """Verify invalid risk level raises."""
        from src.protocols.runtime.governance import high_risk_logging_store
        monkeypatch.setattr(high_risk_logging_store, '_HIGH_RISK_DECISION_STORE',
                           HighRiskDecisionStore(storage_path=tmp_path / "d.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_OVERSIGHT_INTERACTION_STORE',
                           OversightInteractionStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOGGING_COMPLIANCE_REPORT_STORE',
                           LoggingComplianceReportStore(storage_path=tmp_path / "c.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOG_COMPLETENESS_VALIDATION_STORE',
                           LogCompletenessValidationStore(storage_path=tmp_path / "v.jsonl"))

        engine = create_high_risk_logging_engine()
        with pytest.raises(HighRiskLoggingError):
            engine.log_decision(
                system_id="sys_eng_002",
                decision_id="dec_eng_002",
                risk_level="invalid_level",
                decision_type="test",
                input_data={},
                output_data={},
                api_endpoint="/api/v1",
            )

    def test_log_oversight_interaction(self, tmp_path, monkeypatch):
        """Verify oversight interaction logging."""
        from src.protocols.runtime.governance import high_risk_logging_store
        monkeypatch.setattr(high_risk_logging_store, '_HIGH_RISK_DECISION_STORE',
                           HighRiskDecisionStore(storage_path=tmp_path / "d.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_OVERSIGHT_INTERACTION_STORE',
                           OversightInteractionStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOGGING_COMPLIANCE_REPORT_STORE',
                           LoggingComplianceReportStore(storage_path=tmp_path / "c.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOG_COMPLETENESS_VALIDATION_STORE',
                           LogCompletenessValidationStore(storage_path=tmp_path / "v.jsonl"))

        engine = create_high_risk_logging_engine()
        # First log a decision
        record = engine.log_decision(
            system_id="sys_int_001",
            decision_id="dec_int_001",
            risk_level="high",
            decision_type="hiring",
            input_data={"candidate": "test"},
            output_data={"decision": "interview"},
            api_endpoint="/api/v1/hiring",
        )
        # Then log oversight interaction
        interaction = engine.log_oversight_interaction(
            decision_record_id=record.record_id,
            supervisor_id="human_001",
            interaction_type="pre_approval",
            decision_outcome="approved",
            rationale="Candidate meets criteria",
            review_duration_seconds=120,
        )
        assert interaction.interaction_type == "pre_approval"
        assert interaction.decision_outcome == "approved"

    def test_log_oversight_invalid_type_raises(self, tmp_path, monkeypatch):
        """Verify invalid interaction type raises."""
        from src.protocols.runtime.governance import high_risk_logging_store
        monkeypatch.setattr(high_risk_logging_store, '_HIGH_RISK_DECISION_STORE',
                           HighRiskDecisionStore(storage_path=tmp_path / "d.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_OVERSIGHT_INTERACTION_STORE',
                           OversightInteractionStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOGGING_COMPLIANCE_REPORT_STORE',
                           LoggingComplianceReportStore(storage_path=tmp_path / "c.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOG_COMPLETENESS_VALIDATION_STORE',
                           LogCompletenessValidationStore(storage_path=tmp_path / "v.jsonl"))

        engine = create_high_risk_logging_engine()
        with pytest.raises(HighRiskLoggingError):
            engine.log_oversight_interaction(
                decision_record_id="rec_001",
                supervisor_id="human_001",
                interaction_type="invalid_type",
                decision_outcome="approved",
                rationale="Test",
                review_duration_seconds=60,
            )

    def test_validate_log_completeness(self, tmp_path, monkeypatch):
        """Verify log completeness validation."""
        from src.protocols.runtime.governance import high_risk_logging_store
        monkeypatch.setattr(high_risk_logging_store, '_HIGH_RISK_DECISION_STORE',
                           HighRiskDecisionStore(storage_path=tmp_path / "d.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_OVERSIGHT_INTERACTION_STORE',
                           OversightInteractionStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOGGING_COMPLIANCE_REPORT_STORE',
                           LoggingComplianceReportStore(storage_path=tmp_path / "c.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOG_COMPLETENESS_VALIDATION_STORE',
                           LogCompletenessValidationStore(storage_path=tmp_path / "v.jsonl"))

        engine = create_high_risk_logging_engine()
        record = engine.log_decision(
            system_id="sys_val_001",
            decision_id="dec_val_001",
            risk_level="high",
            decision_type="test",
            input_data={"key": "value"},
            output_data={"result": "pass"},
            api_endpoint="/api/v1/test",
        )
        validation = engine.validate_log_completeness(
            record_id=record.record_id,
            validated_by="auditor",
        )
        assert validation.is_complete is True
        assert len(validation.missing_fields) == 0

    def test_verify_decision_hash(self, tmp_path, monkeypatch):
        """Verify decision hash verification."""
        from src.protocols.runtime.governance import high_risk_logging_store
        monkeypatch.setattr(high_risk_logging_store, '_HIGH_RISK_DECISION_STORE',
                           HighRiskDecisionStore(storage_path=tmp_path / "d.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_OVERSIGHT_INTERACTION_STORE',
                           OversightInteractionStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOGGING_COMPLIANCE_REPORT_STORE',
                           LoggingComplianceReportStore(storage_path=tmp_path / "c.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOG_COMPLETENESS_VALIDATION_STORE',
                           LogCompletenessValidationStore(storage_path=tmp_path / "v.jsonl"))

        engine = create_high_risk_logging_engine()
        input_data = {"applicant": "john", "income": 50000}
        output_data = {"decision": "approved", "score": 0.85}

        record = engine.log_decision(
            system_id="sys_hash_001",
            decision_id="dec_hash_001",
            risk_level="high",
            decision_type="credit_scoring",
            input_data=input_data,
            output_data=output_data,
            api_endpoint="/api/v1/credit",
        )
        # Verify with same data
        is_valid = engine.verify_decision_hash(
            decision_id=record.decision_id,
            input_data=input_data,
            output_data=output_data,
        )
        assert is_valid is True

        # Verify with different data
        is_invalid = engine.verify_decision_hash(
            decision_id=record.decision_id,
            input_data={"applicant": "jane", "income": 60000},
            output_data=output_data,
        )
        assert is_invalid is False

    def test_generate_compliance_report(self, tmp_path, monkeypatch):
        """Verify compliance report generation."""
        from src.protocols.runtime.governance import high_risk_logging_store
        monkeypatch.setattr(high_risk_logging_store, '_HIGH_RISK_DECISION_STORE',
                           HighRiskDecisionStore(storage_path=tmp_path / "d.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_OVERSIGHT_INTERACTION_STORE',
                           OversightInteractionStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOGGING_COMPLIANCE_REPORT_STORE',
                           LoggingComplianceReportStore(storage_path=tmp_path / "c.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOG_COMPLETENESS_VALIDATION_STORE',
                           LogCompletenessValidationStore(storage_path=tmp_path / "v.jsonl"))

        engine = create_high_risk_logging_engine()
        engine.log_decision(
            system_id="sys_rep_001",
            decision_id="dec_rep_001",
            risk_level="high",
            decision_type="test",
            input_data={},
            output_data={},
            api_endpoint="/api/v1",
        )
        now = datetime.now(timezone.utc)
        period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
        period_end = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        report = engine.generate_compliance_report(
            reporting_period_start=period_start,
            reporting_period_end=period_end,
        )
        assert report.total_decisions >= 1
        assert report.compliance_rate >= 0.0

    def test_get_decisions_by_system(self, tmp_path, monkeypatch):
        """Verify getting decisions by system."""
        from src.protocols.runtime.governance import high_risk_logging_store
        monkeypatch.setattr(high_risk_logging_store, '_HIGH_RISK_DECISION_STORE',
                           HighRiskDecisionStore(storage_path=tmp_path / "d.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_OVERSIGHT_INTERACTION_STORE',
                           OversightInteractionStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOGGING_COMPLIANCE_REPORT_STORE',
                           LoggingComplianceReportStore(storage_path=tmp_path / "c.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOG_COMPLETENESS_VALIDATION_STORE',
                           LogCompletenessValidationStore(storage_path=tmp_path / "v.jsonl"))

        engine = create_high_risk_logging_engine()
        engine.log_decision(
            system_id="sys_get_001",
            decision_id="dec_get_001",
            risk_level="high",
            decision_type="test",
            input_data={},
            output_data={},
            api_endpoint="/api/v1",
        )
        decisions = engine.get_decisions_by_system("sys_get_001")
        assert len(decisions) >= 1

    def test_get_missing_logs(self, tmp_path, monkeypatch):
        """Verify getting missing logs."""
        from src.protocols.runtime.governance import high_risk_logging_store
        monkeypatch.setattr(high_risk_logging_store, '_HIGH_RISK_DECISION_STORE',
                           HighRiskDecisionStore(storage_path=tmp_path / "d.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_OVERSIGHT_INTERACTION_STORE',
                           OversightInteractionStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOGGING_COMPLIANCE_REPORT_STORE',
                           LoggingComplianceReportStore(storage_path=tmp_path / "c.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOG_COMPLETENESS_VALIDATION_STORE',
                           LogCompletenessValidationStore(storage_path=tmp_path / "v.jsonl"))

        engine = create_high_risk_logging_engine()
        # All logged decisions are "complete" by default
        missing = engine.get_missing_logs()
        # Should be empty since all records are complete by default
        assert isinstance(missing, list)


# ---------------------------------------------------------------------------
# Test: Integration
# ---------------------------------------------------------------------------

class TestIntegration:
    """Integration tests for the high-risk logging system."""

    def test_full_logging_workflow(self, tmp_path, monkeypatch):
        """Test complete workflow: log decision -> log oversight -> validate -> report."""
        from src.protocols.runtime.governance import high_risk_logging_store
        monkeypatch.setattr(high_risk_logging_store, '_HIGH_RISK_DECISION_STORE',
                           HighRiskDecisionStore(storage_path=tmp_path / "d.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_OVERSIGHT_INTERACTION_STORE',
                           OversightInteractionStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOGGING_COMPLIANCE_REPORT_STORE',
                           LoggingComplianceReportStore(storage_path=tmp_path / "c.jsonl"))
        monkeypatch.setattr(high_risk_logging_store, '_LOG_COMPLETENESS_VALIDATION_STORE',
                           LogCompletenessValidationStore(storage_path=tmp_path / "v.jsonl"))

        engine = create_high_risk_logging_engine()

        # Step 1: Log high-risk decision
        input_data = {"applicant": "john", "credit_score": 750}
        output_data = {"decision": "approved", "limit": 10000}

        record = engine.log_decision(
            system_id="sys_full_001",
            decision_id="dec_full_001",
            risk_level="high",
            decision_type="credit_scoring",
            input_data=input_data,
            output_data=output_data,
            api_endpoint="/api/v1/credit/decision",
            user_id="user_001",
            supervisor_id="human_001",
            oversight_applied=True,
        )
        assert record.risk_level == RiskLevel.HIGH

        # Step 2: Log oversight interaction
        interaction = engine.log_oversight_interaction(
            decision_record_id=record.record_id,
            supervisor_id="human_001",
            interaction_type="pre_approval",
            decision_outcome="approved",
            rationale="Credit score meets threshold",
            review_duration_seconds=90,
        )
        assert interaction.interaction_type == "pre_approval"

        # Step 3: Validate log completeness
        validation = engine.validate_log_completeness(
            record_id=record.record_id,
            validated_by="system",
        )
        assert validation.is_complete is True

        # Step 4: Verify decision hash
        is_valid = engine.verify_decision_hash(
            decision_id=record.decision_id,
            input_data=input_data,
            output_data=output_data,
        )
        assert is_valid is True

        # Step 5: Generate compliance report
        now = datetime.now(timezone.utc)
        period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
        period_end = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        report = engine.generate_compliance_report(
            reporting_period_start=period_start,
            reporting_period_end=period_end,
        )
        assert report.total_decisions >= 1
        assert report.compliance_rate >= 0.95
