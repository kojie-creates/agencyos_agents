"""
WQ-UNI-442 — Tests for DigitalIdentityEngine.

Coverage:
  - all valid attributes -> compliant
  - missing identity_verified -> violation
  - identity_verified=False -> violation
  - missing trust_service_provider -> violation
  - empty trust_service_provider -> violation
  - missing assurance_level -> violation
  - invalid assurance_level -> violation
  - control_writer called on violation
  - control_writer=None does not raise
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.eidas.digital_identity import (
    ComplianceResult,
    DigitalIdentityEngine,
)

_VALID = {
    "identity_verified": True,
    "trust_service_provider": "TrustCorp EU",
    "assurance_level": "high",
}


def _engine(writer=None) -> DigitalIdentityEngine:
    return DigitalIdentityEngine(control_writer=writer)


# ---------------------------------------------------------------------------
# Valid case
# ---------------------------------------------------------------------------

def test_all_valid_returns_compliant():
    result = _engine().evaluate_wallet_compliance("wallet-1", _VALID)
    assert result.compliant is True
    assert result.reason == ""


# ---------------------------------------------------------------------------
# identity_verified
# ---------------------------------------------------------------------------

def test_missing_identity_verified():
    attrs = {k: v for k, v in _VALID.items() if k != "identity_verified"}
    result = _engine().evaluate_wallet_compliance("w1", attrs)
    assert result.compliant is False
    assert "identity_verified" in result.reason


def test_identity_verified_false():
    attrs = {**_VALID, "identity_verified": False}
    result = _engine().evaluate_wallet_compliance("w1", attrs)
    assert result.compliant is False
    assert "identity_verified" in result.reason


# ---------------------------------------------------------------------------
# trust_service_provider
# ---------------------------------------------------------------------------

def test_missing_trust_service_provider():
    attrs = {k: v for k, v in _VALID.items() if k != "trust_service_provider"}
    result = _engine().evaluate_wallet_compliance("w1", attrs)
    assert result.compliant is False
    assert "trust_service_provider" in result.reason


def test_empty_trust_service_provider():
    attrs = {**_VALID, "trust_service_provider": "   "}
    result = _engine().evaluate_wallet_compliance("w1", attrs)
    assert result.compliant is False
    assert "trust_service_provider" in result.reason


# ---------------------------------------------------------------------------
# assurance_level
# ---------------------------------------------------------------------------

def test_missing_assurance_level():
    attrs = {k: v for k, v in _VALID.items() if k != "assurance_level"}
    result = _engine().evaluate_wallet_compliance("w1", attrs)
    assert result.compliant is False
    assert "assurance_level" in result.reason


def test_invalid_assurance_level():
    attrs = {**_VALID, "assurance_level": "extreme"}
    result = _engine().evaluate_wallet_compliance("w1", attrs)
    assert result.compliant is False
    assert "assurance_level" in result.reason


@pytest.mark.parametrize("level", ["low", "substantial", "high"])
def test_valid_assurance_levels(level):
    attrs = {**_VALID, "assurance_level": level}
    result = _engine().evaluate_wallet_compliance("w-level", attrs)
    assert result.compliant is True


# ---------------------------------------------------------------------------
# writer integration
# ---------------------------------------------------------------------------

def test_writer_called_on_violation():
    writer = MagicMock()
    engine = _engine(writer=writer)
    attrs = {**_VALID, "identity_verified": False}
    engine.evaluate_wallet_compliance("w-write", attrs)
    writer.write.assert_called_once()


def test_writer_none_does_not_raise():
    engine = _engine(writer=None)
    attrs = {**_VALID, "assurance_level": "bad"}
    result = engine.evaluate_wallet_compliance("w-none", attrs)
    assert result.compliant is False


# ---------------------------------------------------------------------------
# ComplianceResult dataclass
# ---------------------------------------------------------------------------

def test_compliance_result_defaults():
    r = ComplianceResult(compliant=True)
    assert r.reason == ""
