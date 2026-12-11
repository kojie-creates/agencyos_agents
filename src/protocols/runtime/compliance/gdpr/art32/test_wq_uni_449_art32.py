"""
WQ-UNI-449 — Tests for GDPR Art 32 Security of Processing engines.

Coverage target: 100% for all five modules:
  - confidentiality_integrity_engine.py
  - data_encryption_engine.py
  - security_testing_engine.py
  - processor_assessment_engine.py
  - engine.py (Art32SecurityOfProcessingEngine)
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.gdpr.art32.confidentiality_integrity_engine import (
    ConfidentialityIntegrityEngine,
    ComplianceResult as CIResult,
)
from src.protocols.runtime.compliance.gdpr.art32.data_encryption_engine import (
    DataEncryptionEngine,
    ComplianceResult as EncResult,
)
from src.protocols.runtime.compliance.gdpr.art32.security_testing_engine import (
    SecurityTestingEngine,
    ComplianceResult as STResult,
)
from src.protocols.runtime.compliance.gdpr.art32.processor_assessment_engine import (
    ProcessorAssessmentEngine,
    ComplianceResult as ProcResult,
)
from src.protocols.runtime.compliance.gdpr.art32.engine import (
    Art32SecurityOfProcessingEngine,
    Art32AssessmentInput,
    ComplianceResult as OrcResult,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_full_input(**overrides) -> Art32AssessmentInput:
    """Return a fully compliant Art32AssessmentInput, with optional overrides."""
    defaults = dict(
        system_id="sys-001",
        processor_id="proc-001",
        confidentiality_controls_documented=True,
        integrity_controls_documented=True,
        encryption_at_rest=True,
        encryption_in_transit=True,
        testing_cadence_documented=True,
        days_since_last_test=30,
        security_guarantees_documented=True,
        instruction_bound_access=True,
        partial_module_results=None,
    )
    defaults.update(overrides)
    return Art32AssessmentInput(**defaults)


# ---------------------------------------------------------------------------
# ConfidentialityIntegrityEngine
# ---------------------------------------------------------------------------

class TestConfidentialityIntegrityEngine:
    def test_compliant(self):
        engine = ConfidentialityIntegrityEngine()
        result = engine.evaluate("sys-001", True, True)
        assert result.compliant is True
        assert result.reason == ""

    def test_empty_system_id(self):
        engine = ConfidentialityIntegrityEngine()
        result = engine.evaluate("", True, True)
        assert result.compliant is False
        assert "system_id" in result.reason

    def test_blank_system_id(self):
        engine = ConfidentialityIntegrityEngine()
        result = engine.evaluate("   ", True, True)
        assert result.compliant is False
        assert "system_id" in result.reason

    def test_no_confidentiality_controls(self):
        engine = ConfidentialityIntegrityEngine()
        result = engine.evaluate("sys-001", False, True)
        assert result.compliant is False
        assert "confidentiality" in result.reason

    def test_no_integrity_controls(self):
        engine = ConfidentialityIntegrityEngine()
        result = engine.evaluate("sys-001", True, False)
        assert result.compliant is False
        assert "integrity" in result.reason

    def test_neither_control(self):
        engine = ConfidentialityIntegrityEngine()
        # Short-circuit: confidentiality checked first
        result = engine.evaluate("sys-001", False, False)
        assert result.compliant is False
        assert "confidentiality" in result.reason

    def test_emit_violation_no_writer(self):
        """_emit_violation with no writer is a no-op."""
        engine = ConfidentialityIntegrityEngine(control_writer=None)
        # Should not raise
        engine._emit_violation("sys-001", "some reason")

    def test_emit_violation_writer_not_available(self):
        """_emit_violation with writer but module unavailable is a no-op."""
        writer = MagicMock()
        engine = ConfidentialityIntegrityEngine(control_writer=writer)
        with patch(
            "runtime.compliance.gdpr.art32.confidentiality_integrity_engine._WRITER_AVAILABLE",
            False,
        ):
            engine._emit_violation("sys-001", "some reason")
        writer.write.assert_not_called()

    def test_emit_violation_with_writer(self):
        writer = MagicMock()
        engine = ConfidentialityIntegrityEngine(control_writer=writer)
        result = engine.evaluate("sys-001", False, True)
        assert result.compliant is False
        writer.write.assert_called_once()

    def test_emit_violation_empty_id_uses_unknown(self):
        writer = MagicMock()
        engine = ConfidentialityIntegrityEngine(control_writer=writer)
        engine.evaluate("", True, True)
        writer.write.assert_called_once()
        call_kwargs = writer.write.call_args
        record = call_kwargs[1]["violation"] if call_kwargs[1] else call_kwargs[0][0]
        assert record.actor_id == "unknown"


# ---------------------------------------------------------------------------
# DataEncryptionEngine
# ---------------------------------------------------------------------------

class TestDataEncryptionEngine:
    def test_compliant(self):
        engine = DataEncryptionEngine()
        result = engine.evaluate("sys-001", True, True)
        assert result.compliant is True
        assert result.reason == ""

    def test_empty_system_id(self):
        engine = DataEncryptionEngine()
        result = engine.evaluate("", True, True)
        assert result.compliant is False
        assert "system_id" in result.reason

    def test_blank_system_id(self):
        engine = DataEncryptionEngine()
        result = engine.evaluate("  ", True, True)
        assert result.compliant is False

    def test_no_encryption_at_rest(self):
        engine = DataEncryptionEngine()
        result = engine.evaluate("sys-001", False, True)
        assert result.compliant is False
        assert "at rest" in result.reason

    def test_no_encryption_in_transit(self):
        engine = DataEncryptionEngine()
        result = engine.evaluate("sys-001", True, False)
        assert result.compliant is False
        assert "in transit" in result.reason

    def test_neither_encryption(self):
        engine = DataEncryptionEngine()
        # Short-circuit: at rest checked first
        result = engine.evaluate("sys-001", False, False)
        assert result.compliant is False
        assert "at rest" in result.reason

    def test_emit_violation_no_writer(self):
        engine = DataEncryptionEngine(control_writer=None)
        engine._emit_violation("sys-001", "reason")

    def test_emit_violation_writer_unavailable(self):
        writer = MagicMock()
        engine = DataEncryptionEngine(control_writer=writer)
        with patch(
            "runtime.compliance.gdpr.art32.data_encryption_engine._WRITER_AVAILABLE",
            False,
        ):
            engine._emit_violation("sys-001", "reason")
        writer.write.assert_not_called()

    def test_emit_violation_with_writer(self):
        writer = MagicMock()
        engine = DataEncryptionEngine(control_writer=writer)
        engine.evaluate("sys-001", False, True)
        writer.write.assert_called_once()

    def test_emit_violation_empty_id_unknown(self):
        writer = MagicMock()
        engine = DataEncryptionEngine(control_writer=writer)
        engine.evaluate("", True, True)
        record = writer.write.call_args[1]["violation"]
        assert record.actor_id == "unknown"


# ---------------------------------------------------------------------------
# SecurityTestingEngine
# ---------------------------------------------------------------------------

class TestSecurityTestingEngine:
    def test_compliant(self):
        engine = SecurityTestingEngine()
        result = engine.evaluate("sys-001", True, 30)
        assert result.compliant is True
        assert result.reason == ""

    def test_compliant_at_boundary(self):
        engine = SecurityTestingEngine(max_interval_days=365)
        result = engine.evaluate("sys-001", True, 365)
        assert result.compliant is True

    def test_empty_system_id(self):
        engine = SecurityTestingEngine()
        result = engine.evaluate("", True, 30)
        assert result.compliant is False
        assert "system_id" in result.reason

    def test_blank_system_id(self):
        engine = SecurityTestingEngine()
        result = engine.evaluate("  ", True, 30)
        assert result.compliant is False

    def test_cadence_not_documented(self):
        engine = SecurityTestingEngine()
        result = engine.evaluate("sys-001", False, 30)
        assert result.compliant is False
        assert "cadence" in result.reason

    def test_no_test_ever(self):
        engine = SecurityTestingEngine()
        result = engine.evaluate("sys-001", True, None)
        assert result.compliant is False
        assert "ever" in result.reason

    def test_overdue(self):
        engine = SecurityTestingEngine(max_interval_days=90)
        result = engine.evaluate("sys-001", True, 91)
        assert result.compliant is False
        assert "91" in result.reason
        assert "90" in result.reason

    def test_custom_interval(self):
        engine = SecurityTestingEngine(max_interval_days=30)
        result = engine.evaluate("sys-001", True, 31)
        assert result.compliant is False

    def test_emit_violation_no_writer(self):
        engine = SecurityTestingEngine(control_writer=None)
        engine._emit_violation("sys-001", "reason")

    def test_emit_violation_writer_unavailable(self):
        writer = MagicMock()
        engine = SecurityTestingEngine(control_writer=writer)
        with patch(
            "runtime.compliance.gdpr.art32.security_testing_engine._WRITER_AVAILABLE",
            False,
        ):
            engine._emit_violation("sys-001", "reason")
        writer.write.assert_not_called()

    def test_emit_violation_with_writer(self):
        writer = MagicMock()
        engine = SecurityTestingEngine(control_writer=writer)
        engine.evaluate("sys-001", False, 30)
        writer.write.assert_called_once()

    def test_emit_violation_empty_id_unknown(self):
        writer = MagicMock()
        engine = SecurityTestingEngine(control_writer=writer)
        engine.evaluate("", True, 30)
        record = writer.write.call_args[1]["violation"]
        assert record.actor_id == "unknown"


# ---------------------------------------------------------------------------
# ProcessorAssessmentEngine
# ---------------------------------------------------------------------------

class TestProcessorAssessmentEngine:
    def test_compliant(self):
        engine = ProcessorAssessmentEngine()
        result = engine.evaluate("proc-001", True, True)
        assert result.compliant is True
        assert result.reason == ""

    def test_empty_processor_id(self):
        engine = ProcessorAssessmentEngine()
        result = engine.evaluate("", True, True)
        assert result.compliant is False
        assert "processor_id" in result.reason

    def test_blank_processor_id(self):
        engine = ProcessorAssessmentEngine()
        result = engine.evaluate("  ", True, True)
        assert result.compliant is False

    def test_no_security_guarantees(self):
        engine = ProcessorAssessmentEngine()
        result = engine.evaluate("proc-001", False, True)
        assert result.compliant is False
        assert "guarantees" in result.reason

    def test_no_instruction_bound(self):
        engine = ProcessorAssessmentEngine()
        result = engine.evaluate("proc-001", True, False)
        assert result.compliant is False
        assert "instruction-bound" in result.reason

    def test_neither(self):
        engine = ProcessorAssessmentEngine()
        result = engine.evaluate("proc-001", False, False)
        assert result.compliant is False
        assert "guarantees" in result.reason

    def test_emit_violation_no_writer(self):
        engine = ProcessorAssessmentEngine(control_writer=None)
        engine._emit_violation("proc-001", "reason")

    def test_emit_violation_writer_unavailable(self):
        writer = MagicMock()
        engine = ProcessorAssessmentEngine(control_writer=writer)
        with patch(
            "runtime.compliance.gdpr.art32.processor_assessment_engine._WRITER_AVAILABLE",
            False,
        ):
            engine._emit_violation("proc-001", "reason")
        writer.write.assert_not_called()

    def test_emit_violation_with_writer(self):
        writer = MagicMock()
        engine = ProcessorAssessmentEngine(control_writer=writer)
        engine.evaluate("proc-001", False, True)
        writer.write.assert_called_once()

    def test_emit_violation_empty_id_unknown(self):
        writer = MagicMock()
        engine = ProcessorAssessmentEngine(control_writer=writer)
        engine.evaluate("", True, True)
        record = writer.write.call_args[1]["violation"]
        assert record.actor_id == "unknown"


# ---------------------------------------------------------------------------
# Art32SecurityOfProcessingEngine (orchestrator)
# ---------------------------------------------------------------------------

class TestArt32SecurityOfProcessingEngine:
    def test_fully_compliant(self):
        engine = Art32SecurityOfProcessingEngine()
        result = engine.evaluate(_make_full_input())
        assert result.compliant is True
        assert result.reason == ""

    def test_partial_module_crypto_fail(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(
            partial_module_results={"crypto": (False, "PQC not enabled")}
        )
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "crypto" in result.reason
        assert "PQC not enabled" in result.reason

    def test_partial_module_availability_fail(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(
            partial_module_results={"availability": (False, "SLA breach")}
        )
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "availability" in result.reason

    def test_partial_module_incident_response_fail(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(
            partial_module_results={"incident_response": (False, "no IR plan")}
        )
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "incident_response" in result.reason

    def test_partial_module_security_training_fail(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(
            partial_module_results={"security_training": (False, "untrained staff")}
        )
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "security_training" in result.reason

    def test_partial_module_log_retention_fail(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(
            partial_module_results={"log_retention": (False, "logs not retained")}
        )
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "log_retention" in result.reason

    def test_partial_module_secure_disposal_fail(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(
            partial_module_results={"secure_disposal": (False, "keys not destroyed")}
        )
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "secure_disposal" in result.reason

    def test_partial_module_compliant_continues(self):
        """Compliant partial module result should not short-circuit."""
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(
            partial_module_results={"crypto": (True, "")}
        )
        result = engine.evaluate(inp)
        assert result.compliant is True

    def test_partial_module_unknown_key_ignored(self):
        """Unknown module keys in partial_module_results are silently skipped."""
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(
            partial_module_results={"unknown_module": (False, "error")}
        )
        result = engine.evaluate(inp)
        assert result.compliant is True

    def test_no_confidentiality_controls(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(confidentiality_controls_documented=False)
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "confidentiality_integrity" in result.reason

    def test_no_integrity_controls(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(integrity_controls_documented=False)
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "confidentiality_integrity" in result.reason

    def test_no_encryption_at_rest(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(encryption_at_rest=False)
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "data_encryption" in result.reason

    def test_no_encryption_in_transit(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(encryption_in_transit=False)
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "data_encryption" in result.reason

    def test_testing_cadence_not_documented(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(testing_cadence_documented=False)
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "security_testing" in result.reason

    def test_no_security_test_ever(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(days_since_last_test=None)
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "security_testing" in result.reason

    def test_security_test_overdue(self):
        engine = Art32SecurityOfProcessingEngine(max_interval_days=90)
        inp = _make_full_input(days_since_last_test=100)
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "security_testing" in result.reason

    def test_no_processor_security_guarantees(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(security_guarantees_documented=False)
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "processor_assessment" in result.reason

    def test_no_instruction_bound_access(self):
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(instruction_bound_access=False)
        result = engine.evaluate(inp)
        assert result.compliant is False
        assert "processor_assessment" in result.reason

    def test_with_control_writer_compliant(self):
        writer = MagicMock()
        engine = Art32SecurityOfProcessingEngine(control_writer=writer)
        result = engine.evaluate(_make_full_input())
        assert result.compliant is True
        writer.write.assert_not_called()

    def test_with_control_writer_violation_emitted(self):
        writer = MagicMock()
        engine = Art32SecurityOfProcessingEngine(control_writer=writer)
        inp = _make_full_input(
            partial_module_results={"crypto": (False, "PQC absent")}
        )
        result = engine.evaluate(inp)
        assert result.compliant is False
        # Orchestrator emits via _emit_violation; sub-engines emit via their own writers
        writer.write.assert_called()

    def test_emit_violation_no_writer(self):
        engine = Art32SecurityOfProcessingEngine(control_writer=None)
        engine._emit_violation("sys-001", "rule-id", "reason")

    def test_emit_violation_writer_unavailable(self):
        writer = MagicMock()
        engine = Art32SecurityOfProcessingEngine(control_writer=writer)
        with patch(
            "runtime.compliance.gdpr.art32.engine._WRITER_AVAILABLE",
            False,
        ):
            engine._emit_violation("sys-001", "rule-id", "reason")
        writer.write.assert_not_called()

    def test_null_partial_module_results(self):
        """None partial_module_results is handled without error."""
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(partial_module_results=None)
        result = engine.evaluate(inp)
        assert result.compliant is True

    def test_empty_partial_module_results(self):
        """Empty dict partial_module_results passes through."""
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(partial_module_results={})
        result = engine.evaluate(inp)
        assert result.compliant is True

    def test_short_circuit_partial_before_subengine(self):
        """Partial module failure short-circuits before sub-engine evaluation."""
        engine = Art32SecurityOfProcessingEngine()
        inp = _make_full_input(
            confidentiality_controls_documented=False,
            partial_module_results={"crypto": (False, "fail")},
        )
        result = engine.evaluate(inp)
        assert "crypto" in result.reason
