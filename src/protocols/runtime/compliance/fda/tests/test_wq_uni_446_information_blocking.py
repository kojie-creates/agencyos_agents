"""
WQ-UNI-446 — Tests for FDA Information Blocking engine (21 CFR 171).

Coverage requirements:
  - Granted request → always compliant
  - Denied with each valid exception → compliant
  - Denied with no exception → violation
  - Denied with invalid exception → violation
  - ControlViolationWriter called on violation
  - writer=None does not raise
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.compliance.fda.information_blocking import (
    VALID_EXCEPTIONS,
    ComplianceResult,
    InformationBlockingEngine,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _engine(writer=None) -> InformationBlockingEngine:
    return InformationBlockingEngine(control_writer=writer)


# ---------------------------------------------------------------------------
# Granted → compliant
# ---------------------------------------------------------------------------

def test_granted_is_compliant() -> None:
    result = _engine().evaluate_access_request("req-001", granted=True)
    assert result.compliant is True


def test_granted_with_no_exception_is_compliant() -> None:
    result = _engine().evaluate_access_request("req-002", granted=True, exception_claimed=None)
    assert result.compliant is True


def test_granted_with_exception_still_compliant() -> None:
    # Exception field is irrelevant when access is granted
    result = _engine().evaluate_access_request("req-003", granted=True, exception_claimed="privacy")
    assert result.compliant is True


# ---------------------------------------------------------------------------
# Denied with valid exception → compliant
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("exception", sorted(VALID_EXCEPTIONS))
def test_denied_with_valid_exception_is_compliant(exception: str) -> None:
    result = _engine().evaluate_access_request("req-010", granted=False, exception_claimed=exception)
    assert result.compliant is True
    assert exception in result.reason


# ---------------------------------------------------------------------------
# Denied without exception → violation
# ---------------------------------------------------------------------------

def test_denied_no_exception_is_violation() -> None:
    result = _engine().evaluate_access_request("req-020", granted=False, exception_claimed=None)
    assert result.compliant is False
    assert result.reason != ""


def test_denied_none_exception_reason_mentions_blocking() -> None:
    result = _engine().evaluate_access_request("req-021", granted=False)
    assert "information blocking" in result.reason.lower()


# ---------------------------------------------------------------------------
# Denied with invalid exception → violation
# ---------------------------------------------------------------------------

def test_denied_invalid_exception_is_violation() -> None:
    result = _engine().evaluate_access_request("req-030", granted=False, exception_claimed="not_a_real_exception")
    assert result.compliant is False


def test_denied_invalid_exception_reason_mentions_unrecognised() -> None:
    result = _engine().evaluate_access_request("req-031", granted=False, exception_claimed="bogus")
    assert "unrecognised" in result.reason.lower() or "information blocking" in result.reason.lower()


# ---------------------------------------------------------------------------
# ControlViolationWriter integration
# ---------------------------------------------------------------------------

def test_violation_calls_writer() -> None:
    writer = MagicMock()
    engine = _engine(writer=writer)
    with patch(
        "runtime.compliance.fda.information_blocking._CONTROL_VIOLATION_AVAILABLE", True
    ):
        engine.evaluate_access_request("req-040", granted=False, exception_claimed=None)
    writer.write.assert_called_once()


def test_no_writer_call_on_compliant_granted() -> None:
    writer = MagicMock()
    engine = _engine(writer=writer)
    engine.evaluate_access_request("req-041", granted=True)
    writer.write.assert_not_called()


def test_no_writer_call_on_valid_exception() -> None:
    writer = MagicMock()
    engine = _engine(writer=writer)
    engine.evaluate_access_request("req-042", granted=False, exception_claimed="privacy")
    writer.write.assert_not_called()


def test_writer_none_does_not_raise_on_violation() -> None:
    engine = _engine(writer=None)
    result = engine.evaluate_access_request("req-050", granted=False)
    assert result.compliant is False


# ---------------------------------------------------------------------------
# ComplianceResult dataclass
# ---------------------------------------------------------------------------

def test_compliance_result_defaults() -> None:
    result = ComplianceResult(compliant=True)
    assert result.reason == ""


def test_compliance_result_frozen() -> None:
    result = ComplianceResult(compliant=False, reason="test")
    with pytest.raises((AttributeError, TypeError)):
        result.compliant = True  # type: ignore[misc]
