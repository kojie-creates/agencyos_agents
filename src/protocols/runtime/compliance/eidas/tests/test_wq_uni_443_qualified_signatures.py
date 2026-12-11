"""
WQ-UNI-443 — Tests for QualifiedSignatureEngine.

Coverage:
  - all valid fields -> valid result
  - expired certificate -> invalid
  - wrong signature_type -> invalid
  - missing signature_type -> invalid
  - missing certificate_valid_until -> invalid
  - missing signatory_id -> invalid
  - multiple failures collected in reasons list
  - reference_time injection works deterministically
  - control_writer called once per violation
  - control_writer=None does not raise
"""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.compliance.eidas.qualified_signatures import (
    QualifiedSignatureEngine,
    ValidationResult,
)

_FUTURE = (datetime.now(timezone.utc) + timedelta(days=365)).strftime("%Y-%m-%d")
_PAST = "2020-01-01"

_VALID = {
    "signature_type": "qualified",
    "certificate_valid_until": _FUTURE,
    "signatory_id": "sig-001",
}


def _engine(writer=None, reference_time=None) -> QualifiedSignatureEngine:
    return QualifiedSignatureEngine(
        control_writer=writer, reference_time=reference_time
    )


# ---------------------------------------------------------------------------
# Valid case
# ---------------------------------------------------------------------------

def test_all_valid_returns_valid():
    result = _engine().validate_signature(_VALID)
    assert result.valid is True
    assert result.reasons == []


# ---------------------------------------------------------------------------
# signature_type
# ---------------------------------------------------------------------------

def test_missing_signature_type():
    data = {k: v for k, v in _VALID.items() if k != "signature_type"}
    result = _engine().validate_signature(data)
    assert result.valid is False
    assert any("signature_type" in r for r in result.reasons)


def test_wrong_signature_type():
    data = {**_VALID, "signature_type": "advanced"}
    result = _engine().validate_signature(data)
    assert result.valid is False
    assert any("signature_type" in r for r in result.reasons)


# ---------------------------------------------------------------------------
# certificate_valid_until
# ---------------------------------------------------------------------------

def test_missing_certificate_valid_until():
    data = {k: v for k, v in _VALID.items() if k != "certificate_valid_until"}
    result = _engine().validate_signature(data)
    assert result.valid is False
    assert any("certificate_valid_until" in r for r in result.reasons)


def test_expired_certificate():
    data = {**_VALID, "certificate_valid_until": _PAST}
    result = _engine().validate_signature(data)
    assert result.valid is False
    assert any("expired" in r or "certificate" in r for r in result.reasons)


# ---------------------------------------------------------------------------
# signatory_id
# ---------------------------------------------------------------------------

def test_missing_signatory_id():
    data = {k: v for k, v in _VALID.items() if k != "signatory_id"}
    result = _engine().validate_signature(data)
    assert result.valid is False
    assert any("signatory_id" in r for r in result.reasons)


def test_empty_signatory_id():
    data = {**_VALID, "signatory_id": "   "}
    result = _engine().validate_signature(data)
    assert result.valid is False
    assert any("signatory_id" in r for r in result.reasons)


# ---------------------------------------------------------------------------
# Multiple failures collected
# ---------------------------------------------------------------------------

def test_multiple_failures_all_collected():
    data = {
        "signature_type": "advanced",
        "certificate_valid_until": _PAST,
        "signatory_id": "",
    }
    result = _engine().validate_signature(data)
    assert result.valid is False
    assert len(result.reasons) >= 3


# ---------------------------------------------------------------------------
# reference_time injection
# ---------------------------------------------------------------------------

def test_reference_time_future_makes_cert_valid():
    # cert expires 2025-06-01; reference_time is 2024-01-01 -> still valid
    ref = datetime(2024, 1, 1, tzinfo=timezone.utc)
    data = {**_VALID, "certificate_valid_until": "2025-06-01"}
    result = _engine(reference_time=ref).validate_signature(data)
    assert result.valid is True


def test_reference_time_past_makes_cert_expired():
    # cert expires 2025-06-01; reference_time is 2026-01-01 -> expired
    ref = datetime(2026, 1, 1, tzinfo=timezone.utc)
    data = {**_VALID, "certificate_valid_until": "2025-06-01"}
    result = _engine(reference_time=ref).validate_signature(data)
    assert result.valid is False
    assert any("expired" in r or "certificate" in r for r in result.reasons)


# ---------------------------------------------------------------------------
# writer integration
# ---------------------------------------------------------------------------

def test_writer_called_once_per_violation():
    writer = MagicMock()
    data = {
        "signature_type": "advanced",
        "certificate_valid_until": _PAST,
        "signatory_id": "s1",
    }
    _engine(writer=writer).validate_signature(data)
    # Two violations: wrong type + expired cert
    assert writer.write.call_count == 2


def test_writer_none_does_not_raise():
    data = {**_VALID, "signature_type": "none"}
    result = _engine(writer=None).validate_signature(data)
    assert result.valid is False


# ---------------------------------------------------------------------------
# ValidationResult dataclass
# ---------------------------------------------------------------------------

def test_validation_result_defaults():
    r = ValidationResult(valid=True)
    assert r.reasons == []


def test_validation_result_valid_false_when_reasons_present():
    r = ValidationResult(valid=False, reasons=["cert expired"])
    assert r.valid is False
    assert len(r.reasons) == 1


# ---------------------------------------------------------------------------
# WQ-ATTEST-24: qualified_signatures 89% -> >=90% — datetime cert format,
# invalid-date, naive reference_time branches.
# ---------------------------------------------------------------------------

def test_cert_valid_until_datetime_format_future():
    data = dict(_VALID)
    data["certificate_valid_until"] = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    result = _engine().validate_signature(data)
    assert result.valid is True

def test_cert_valid_until_invalid_date_string():
    data = dict(_VALID)
    data["certificate_valid_until"] = "not-a-real-date"
    result = _engine().validate_signature(data)
    assert result.valid is False
    assert any("not a valid ISO date" in r for r in result.reasons)

def test_cert_expired_with_naive_reference_time():
    # naive reference_time exercises the now.tzinfo is None branch
    naive_now = datetime(2030, 1, 1, 0, 0, 0)  # no tzinfo
    data = dict(_VALID)
    data["certificate_valid_until"] = "2025-01-01"  # before 2030
    result = _engine(reference_time=naive_now).validate_signature(data)
    assert result.valid is False
    assert any("expired" in r for r in result.reasons)
