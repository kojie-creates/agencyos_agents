"""
WQ-UNI-413 — Tests for PL2338EnforcementEngine.

Tests cover:
1. Violation emits for unregistered system (UCL-023)
2. Compliant path — no violation for registered system
3. None writer does not crash
4. is_registered false for unknown system
5. is_registered true after registration
"""

# WQ-UNI-413

import pytest
from unittest.mock import MagicMock, call

from src.protocols.runtime.compliance.brazil.pl_2338_2023 import PL2338EnforcementEngine
from src.protocols.runtime.compliance.brazil.schema import BrazilRiskLevel


class MockControlViolationWriter:
    """Captures records written via write()."""

    def __init__(self):
        self.records = []
        self.calls = []

    def write(self, violation, trace_id=None, turn_number=None, sequence=None):
        self.records.append(violation)
        self.calls.append({
            "violation": violation,
            "trace_id": trace_id,
            "turn_number": turn_number,
            "sequence": sequence,
        })


class TestPL2338EnforcementEngine:
    """Tests for PL2338EnforcementEngine interface."""

    def test_violation_emits_for_unregistered_system(self):
        """enforce_operation on unregistered system emits UCL-023."""
        writer = MockControlViolationWriter()
        engine = PL2338EnforcementEngine(control_writer=writer)

        result = engine.enforce_operation("system-abc")

        assert result is False
        assert len(writer.records) == 1
        record = writer.records[0]
        assert record.control_id == "UCL-023"
        assert record.violation_type == "brazil_pl2338_ai_violation"
        assert record.actor_id == "system-abc"

    def test_compliant_path_no_violation_for_registered_system(self):
        """register then enforce — no emit, returns True."""
        writer = MockControlViolationWriter()
        engine = PL2338EnforcementEngine(control_writer=writer)

        engine.register_classification(
            system_id="system-xyz",
            risk_level=BrazilRiskLevel.HIGH,
            classification_ref="cbom-ref-001",
        )

        result = engine.enforce_operation("system-xyz")

        assert result is True
        assert len(writer.records) == 0

    def test_none_writer_does_not_crash(self):
        """control_writer=None, enforce_operation on unregistered — no crash, returns False."""
        engine = PL2338EnforcementEngine(control_writer=None)

        # Must not raise
        result = engine.enforce_operation("system-unregistered")

        assert result is False

    def test_is_registered_false_for_unknown_system(self):
        """is_registered returns False initially."""
        engine = PL2338EnforcementEngine(control_writer=None)

        assert engine.is_registered("never-seen") is False

    def test_is_registered_true_after_registration(self):
        """after register_classification, is_registered returns True."""
        engine = PL2338EnforcementEngine(control_writer=None)

        engine.register_classification(
            system_id="newly-registered",
            risk_level=BrazilRiskLevel.STANDARD,
            classification_ref="cbom-ref-002",
        )

        assert engine.is_registered("newly-registered") is True


# ---------------------------------------------------------------------------
# WQ-ATTEST-16: PL2338EnforcementEngine 69% -> >=90% — real behavior.
# set_operating (registered/unregistered/cease), get_registry_entry.
# ---------------------------------------------------------------------------

class TestPL2338Attest:
    def _reg(self, engine, sid="sys-op"):
        engine.register_classification(
            system_id=sid, risk_level=BrazilRiskLevel.HIGH, classification_ref="cbom-ref",
        )

    def test_set_operating_registered_returns_true(self):
        engine = PL2338EnforcementEngine(control_writer=None)
        self._reg(engine, "sys-op")
        assert engine.set_operating("sys-op", operating=True) is True
        entry = engine.get_registry_entry("sys-op")
        assert entry is not None and entry.operating is True

    def test_set_operating_unregistered_emits_and_false(self):
        writer = MockControlViolationWriter()
        engine = PL2338EnforcementEngine(control_writer=writer)
        assert engine.set_operating("ghost", operating=True) is False
        assert len(writer.records) == 1

    def test_set_operating_cease_updates_flag(self):
        engine = PL2338EnforcementEngine(control_writer=None)
        self._reg(engine, "sys-cease")
        engine.set_operating("sys-cease", operating=True)
        assert engine.set_operating("sys-cease", operating=False) is True
        assert engine.get_registry_entry("sys-cease").operating is False

    def test_set_operating_cease_unknown_is_noop_true(self):
        engine = PL2338EnforcementEngine(control_writer=None)
        # ceasing an unregistered system returns True without registering it
        assert engine.set_operating("never", operating=False) is True
        assert engine.get_registry_entry("never") is None

    def test_get_registry_entry_unknown_returns_none(self):
        engine = PL2338EnforcementEngine(control_writer=None)
        assert engine.get_registry_entry("missing") is None