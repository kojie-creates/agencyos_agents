# WQ-UNI-173
"""
WQ-UNI-173 — ControlViolationWriter integration tests for PrivacyGovernanceEngine.

Covers:
  - Violation path: generate_assessment() with non-compliant posture emits
    ControlViolationRecord(violation_type="privacy_governance_violation").
  - Non-violation path: compliant posture does NOT emit a record.
  - No control_writer: non-compliant posture does not raise (writer is optional).
  - ControlViolationRecord fields: control_id, rule_id, actor_id,
    violation_type, blocked=False.
"""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock
import pytest

from src.protocols.runtime.compliance.privacy_governance.schema import (
    ControlStatus,
    PrivacyCriterionId,
    PrivacyControlMapping,
    PrivacyScope,
)
import runtime.compliance.privacy_governance.engine as _engine_module
from src.protocols.runtime.compliance.privacy_governance.engine import PrivacyGovernanceEngine
from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
)

# Sentinel non-compliant mapping injected for tests
_NON_COMPLIANT_MAPPING = PrivacyControlMapping(
    control_id="test_ctrl_non_compliant",
    criterion=PrivacyCriterionId.P1_2,
    scope=PrivacyScope.in_scope,
    status=ControlStatus.non_compliant,
    rationale="Injected non-compliant mapping for WQ-UNI-173 test.",
    hipaa_alignment=None,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_mock_writer() -> MagicMock:
    """Return a mock ControlViolationWriter that records .write() calls."""
    writer = MagicMock(spec=ControlViolationWriter)
    writer.write.return_value = "event-id-test"
    return writer


@pytest.fixture
def non_compliant_engine(monkeypatch):
    """
    PrivacyGovernanceEngine configured to produce a non_compliant posture.

    Patches the module-level _BY_CRITERION cache to include a non-compliant
    mapping for P1.2, then restores after the test.
    """
    # Patch _BY_CRITERION to include the non-compliant entry for P1.2
    original = dict(_engine_module._BY_CRITERION)
    patched = dict(original)
    patched.setdefault(PrivacyCriterionId.P1_2, [])
    patched[PrivacyCriterionId.P1_2] = [_NON_COMPLIANT_MAPPING]
    monkeypatch.setattr(_engine_module, "_BY_CRITERION", patched)

    writer = _make_mock_writer()
    engine = PrivacyGovernanceEngine(control_writer=writer)
    # Mark P1.2 in scope so the non-compliant status is counted
    engine.assess_scope(
        criterion_id=PrivacyCriterionId.P1_2,
        scope=PrivacyScope.in_scope,
        rationale="Test: force non-compliant posture.",
        assessor_id="test-assessor-173",
    )
    return engine, writer


@pytest.fixture
def non_compliant_engine_no_writer(monkeypatch):
    """Same non-compliant setup but no control_writer."""
    original = dict(_engine_module._BY_CRITERION)
    patched = dict(original)
    patched[PrivacyCriterionId.P1_2] = [_NON_COMPLIANT_MAPPING]
    monkeypatch.setattr(_engine_module, "_BY_CRITERION", patched)

    engine = PrivacyGovernanceEngine(control_writer=None)
    engine.assess_scope(
        criterion_id=PrivacyCriterionId.P1_2,
        scope=PrivacyScope.in_scope,
        rationale="Test: force non-compliant posture (no writer).",
        assessor_id="test-assessor-no-writer",
    )
    return engine


# ---------------------------------------------------------------------------
# Tests: violation path
# ---------------------------------------------------------------------------

class TestPrivacyGovernanceViolationPath:
    def test_non_compliant_posture_writes_violation_record(self, non_compliant_engine):
        """generate_assessment() with non-compliant posture emits one violation record."""
        engine, writer = non_compliant_engine
        assessment = engine.generate_assessment()

        assert assessment.overall_privacy_posture == "non_compliant"
        writer.write.assert_called_once()

    def test_violation_record_fields(self, non_compliant_engine):
        """ControlViolationRecord has correct control_id, rule_id, violation_type, blocked."""
        engine, writer = non_compliant_engine
        engine.generate_assessment()

        kwargs = writer.write.call_args.kwargs
        violation: ControlViolationRecord = kwargs["violation"]

        assert violation.control_id == "UCL-014"
        assert violation.rule_id == "privacy-governance-non-compliant"
        assert violation.violation_type == "privacy_governance_violation"
        assert violation.blocked is False

    def test_violation_record_actor_id_from_assessor(self, non_compliant_engine):
        """actor_id is taken from the most recent scope assessor_id."""
        engine, writer = non_compliant_engine
        engine.generate_assessment()

        kwargs = writer.write.call_args.kwargs
        violation: ControlViolationRecord = kwargs["violation"]

        assert violation.actor_id == "test-assessor-173"

    def test_violation_record_detected_at_is_iso8601(self, non_compliant_engine):
        """detected_at is an ISO8601 UTC string."""
        engine, writer = non_compliant_engine
        engine.generate_assessment()

        kwargs = writer.write.call_args.kwargs
        violation: ControlViolationRecord = kwargs["violation"]

        dt = datetime.fromisoformat(violation.detected_at)
        assert dt is not None

    def test_write_called_with_trace_id_and_turn_number(self, non_compliant_engine):
        """write() is called with trace_id, turn_number=1, sequence=1."""
        engine, writer = non_compliant_engine
        engine.generate_assessment()

        kwargs = writer.write.call_args.kwargs
        assert "trace_id" in kwargs
        assert kwargs["trace_id"].startswith("privacy-governance-")
        assert kwargs["turn_number"] == 1
        assert kwargs["sequence"] == 1


# ---------------------------------------------------------------------------
# Tests: non-violation path
# ---------------------------------------------------------------------------

class TestPrivacyGovernanceNonViolationPath:
    def test_compliant_posture_does_not_write_record(self):
        """generate_assessment() with compliant posture does NOT emit a violation record."""
        writer = _make_mock_writer()
        engine = PrivacyGovernanceEngine(control_writer=writer)

        # Default catalogue only has compliant entries; posture will not be non_compliant
        assessment = engine.generate_assessment()

        assert assessment.overall_privacy_posture != "non_compliant"
        writer.write.assert_not_called()

    def test_no_writer_non_compliant_does_not_raise(self, non_compliant_engine_no_writer):
        """Non-compliant posture with no writer set does not raise an exception."""
        engine = non_compliant_engine_no_writer
        assessment = engine.generate_assessment()
        assert assessment.overall_privacy_posture == "non_compliant"

    def test_engine_still_accepts_no_writer(self):
        """PrivacyGovernanceEngine can be constructed without control_writer."""
        engine = PrivacyGovernanceEngine()
        assert engine._control_writer is None
