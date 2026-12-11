"""
WQ-UNI-444 — Tests for FTCSection5Gate.

Coverage:
  - Low risk practice → compliant
  - Medium risk practice → compliant
  - High risk with no mitigation → violation
  - High risk with mitigation documented → compliant
  - Empty description → violation regardless of risk level
  - Writer called on violation
  - Writer=None works without error
"""

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.ftc.section5_gate import ComplianceResult, FTCSection5Gate


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _gate(writer=None) -> FTCSection5Gate:
    return FTCSection5Gate(control_writer=writer)


# ---------------------------------------------------------------------------
# Low / medium risk — compliant
# ---------------------------------------------------------------------------

def test_low_risk_is_compliant():
    result = _gate().evaluate_practice(
        practice_id="p-001",
        description="Display targeted ads based on browsing history.",
        consumer_harm_risk="low",
    )
    assert result.compliant is True
    assert result.reason == ""


def test_medium_risk_is_compliant():
    result = _gate().evaluate_practice(
        practice_id="p-002",
        description="Share anonymised usage data with analytics partners.",
        consumer_harm_risk="medium",
    )
    assert result.compliant is True
    assert result.reason == ""


# ---------------------------------------------------------------------------
# High risk
# ---------------------------------------------------------------------------

def test_high_risk_no_mitigation_is_violation():
    result = _gate().evaluate_practice(
        practice_id="p-003",
        description="Sell consumer financial data to third parties without consent.",
        consumer_harm_risk="high",
    )
    assert result.compliant is False
    assert "high consumer harm risk" in result.reason
    assert "mitigation_documented" in result.reason


def test_high_risk_with_mitigation_is_compliant():
    result = _gate().evaluate_practice(
        practice_id="p-004",
        description="Sell consumer financial data to third parties without consent.",
        consumer_harm_risk="high",
        mitigation_documented=True,
    )
    assert result.compliant is True
    assert result.reason == ""


# ---------------------------------------------------------------------------
# Empty description
# ---------------------------------------------------------------------------

def test_empty_description_is_violation_low_risk():
    result = _gate().evaluate_practice(
        practice_id="p-005",
        description="",
        consumer_harm_risk="low",
    )
    assert result.compliant is False
    assert "description" in result.reason


def test_whitespace_description_is_violation():
    result = _gate().evaluate_practice(
        practice_id="p-006",
        description="   ",
        consumer_harm_risk="medium",
    )
    assert result.compliant is False
    assert "description" in result.reason


def test_empty_description_is_violation_high_risk():
    result = _gate().evaluate_practice(
        practice_id="p-007",
        description="",
        consumer_harm_risk="high",
        mitigation_documented=True,
    )
    assert result.compliant is False
    assert "description" in result.reason


# ---------------------------------------------------------------------------
# Writer integration
# ---------------------------------------------------------------------------

def test_writer_called_on_violation():
    writer = MagicMock()
    _gate(writer=writer).evaluate_practice(
        practice_id="p-008",
        description="Deceptive subscription cancellation flow.",
        consumer_harm_risk="high",
        mitigation_documented=False,
    )
    writer.write.assert_called_once()


def test_writer_called_on_empty_description_violation():
    writer = MagicMock()
    _gate(writer=writer).evaluate_practice(
        practice_id="p-009",
        description="",
        consumer_harm_risk="low",
    )
    writer.write.assert_called_once()


def test_writer_not_called_on_compliant():
    writer = MagicMock()
    _gate(writer=writer).evaluate_practice(
        practice_id="p-010",
        description="Clearly disclosed data sharing policy.",
        consumer_harm_risk="low",
    )
    writer.write.assert_not_called()


def test_writer_none_does_not_raise():
    result = _gate(writer=None).evaluate_practice(
        practice_id="p-011",
        description="Unmitigated high-harm practice.",
        consumer_harm_risk="high",
    )
    assert result.compliant is False
