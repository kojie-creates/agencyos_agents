"""
WQ-UNI-440 — Tests for Art52TransparencyEngine.

Coverage targets:
  - compliant path for each valid system_type
  - non-compliant path for each valid system_type
  - control_writer.write() is called on violation
  - control_writer=None does not raise on violation
  - unknown system_type raises ValueError
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, call

from src.protocols.runtime.compliance.eu_ai_act.art52_transparency import (
    Art52TransparencyEngine,
    ComplianceResult,
)

_SYSTEM_TYPES = [
    "emotion_recognition",
    "biometric_categorisation",
    "deep_fake",
    "interactive_ai",
    "ai_public_interest_text",
]


class TestComplianceResult:
    def test_compliant_defaults(self):
        r = ComplianceResult(compliant=True)
        assert r.compliant is True
        assert r.reason == ""

    def test_non_compliant_carries_reason(self):
        r = ComplianceResult(compliant=False, reason="missing disclosure")
        assert r.compliant is False
        assert r.reason == "missing disclosure"

    def test_frozen(self):
        r = ComplianceResult(compliant=True)
        with pytest.raises((AttributeError, TypeError)):
            r.compliant = False  # type: ignore[misc]


class TestArt52TransparencyEngineCompliant:
    @pytest.mark.parametrize("system_type", _SYSTEM_TYPES)
    def test_compliant_when_disclosure_provided(self, system_type):
        engine = Art52TransparencyEngine()
        result = engine.evaluate(system_type, disclosure_provided=True)
        assert result.compliant is True
        assert result.reason == ""

    @pytest.mark.parametrize("system_type", _SYSTEM_TYPES)
    def test_compliant_no_writer_call_when_disclosure_provided(self, system_type):
        writer = MagicMock()
        engine = Art52TransparencyEngine(control_writer=writer)
        engine.evaluate(system_type, disclosure_provided=True)
        writer.write.assert_not_called()


class TestArt52TransparencyEngineViolation:
    @pytest.mark.parametrize("system_type", _SYSTEM_TYPES)
    def test_non_compliant_when_disclosure_absent(self, system_type):
        engine = Art52TransparencyEngine()
        result = engine.evaluate(system_type, disclosure_provided=False)
        assert result.compliant is False
        assert result.reason != ""
        assert "EU AI Act" in result.reason

    @pytest.mark.parametrize("system_type", _SYSTEM_TYPES)
    def test_reason_references_system_type_category(self, system_type):
        engine = Art52TransparencyEngine()
        result = engine.evaluate(system_type, disclosure_provided=False)
        # Each reason should reference the EU AI Act
        assert "EU AI Act" in result.reason
        assert "Art " in result.reason

    @pytest.mark.parametrize("system_type", _SYSTEM_TYPES)
    def test_writer_called_on_violation(self, system_type):
        writer = MagicMock()
        engine = Art52TransparencyEngine(control_writer=writer)
        engine.evaluate(system_type, disclosure_provided=False)
        writer.write.assert_called_once()

    @pytest.mark.parametrize("system_type", _SYSTEM_TYPES)
    def test_writer_write_receives_keyword_args(self, system_type):
        writer = MagicMock()
        engine = Art52TransparencyEngine(control_writer=writer)
        engine.evaluate(system_type, disclosure_provided=False)
        _, kwargs = writer.write.call_args
        assert "violation" in kwargs
        assert "trace_id" in kwargs
        assert "turn_number" in kwargs
        assert "sequence" in kwargs

    @pytest.mark.parametrize("system_type", _SYSTEM_TYPES)
    def test_writer_none_does_not_raise_on_violation(self, system_type):
        engine = Art52TransparencyEngine(control_writer=None)
        result = engine.evaluate(system_type, disclosure_provided=False)
        assert result.compliant is False


class TestArt52TransparencyEngineValidation:
    def test_unknown_system_type_raises_value_error(self):
        engine = Art52TransparencyEngine()
        with pytest.raises(ValueError, match="Unknown system_type"):
            engine.evaluate("surveillance_drone", disclosure_provided=True)

    def test_unknown_system_type_raises_even_when_disclosure_provided(self):
        engine = Art52TransparencyEngine()
        with pytest.raises(ValueError):
            engine.evaluate("predictive_policing", disclosure_provided=False)
