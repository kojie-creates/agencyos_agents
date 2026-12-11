"""
WQ-UNI-175 — SoDEnforcer ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits BOTH SoDViolationRecord and ControlViolationRecord (dual-record)
2. Clean path does NOT emit ControlViolationRecord
3. Missing control_writer (None) does not crash (still raises SoDViolationError)
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.sod.enforcer import SoDEnforcer, SoDViolationError
from src.protocols.runtime.sod.schema import SoDConstraint, SoDRole


class TestSoDEnforcerControlViolationIntegration:
    """Test ControlViolationWriter integration in SoDEnforcer."""

    def test_violation_path_emits_dual_records(self):
        """SoD violation emits ControlViolationRecord alongside SoDViolationRecord."""
        # Arrange: Create enforcer with mock control_writer
        mock_writer = MagicMock()
        constraints = [
            SoDConstraint("approve_rule", SoDRole.RULE_AUTHOR),
        ]
        enforcer = SoDEnforcer(constraints=constraints, control_writer=mock_writer)

        # Act + Assert: Should raise SoDViolationError
        with pytest.raises(SoDViolationError) as exc_info:
            enforcer.check(
                actor_id="user-001",
                action="approve_rule",
                actor_roles={SoDRole.RULE_AUTHOR},
            )

        # Verify SoD violation record
        sod_violation = exc_info.value.violation
        assert sod_violation.actor_id == "user-001"
        assert sod_violation.action == "approve_rule"
        assert sod_violation.conflicting_role == SoDRole.RULE_AUTHOR
        assert sod_violation.blocked is True

        # Verify ControlViolationRecord was also emitted
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-016"
        assert record.violation_type == "sod_conflict_violation"
        assert record.blocked is True  # Mirrors SoD blocked flag

    def test_clean_path_no_emit(self):
        """No SoD conflict does NOT emit ControlViolationRecord."""
        # Arrange
        mock_writer = MagicMock()
        constraints = [
            SoDConstraint("approve_rule", SoDRole.RULE_AUTHOR),
        ]
        enforcer = SoDEnforcer(constraints=constraints, control_writer=mock_writer)

        # Act: Actor has different role (no conflict)
        result = enforcer.check(
            actor_id="user-001",
            action="approve_rule",
            actor_roles={SoDRole.RULE_APPROVER},  # Not RULE_AUTHOR
        )

        # Assert
        assert result is None  # No violation
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_still_raises(self):
        """control_writer=None still raises SoDViolationError (no crash)."""
        # Arrange: Enforcer with no control_writer
        constraints = [
            SoDConstraint("approve_rule", SoDRole.RULE_AUTHOR),
        ]
        enforcer = SoDEnforcer(constraints=constraints, control_writer=None)

        # Act + Assert: Should still raise SoDViolationError
        with pytest.raises(SoDViolationError):
            enforcer.check(
                actor_id="user-001",
                action="approve_rule",
                actor_roles={SoDRole.RULE_AUTHOR},
            )
