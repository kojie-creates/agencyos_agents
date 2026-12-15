"""Tests for UCL-037 and UCL-038 registry entries — WQ-UNI-NEW-A."""

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    get_tier, CriticalityTier, is_exception_eligible, validate_control_id,
    UCL_CRITICALITY_REGISTRY, BypassQuestion,
)


def test_ucl037_tier_is_t2():
    # Superseded by WQ-UNI-1000: eIDAS Qualified Signature Validity (T1) → Training Data Governance (T2)
    assert get_tier("UCL-037") == CriticalityTier.T2


def test_ucl037_is_exception_eligible():
    assert is_exception_eligible("UCL-037") is True


def test_ucl037_id_format_valid():
    assert validate_control_id("UCL-037") is True


def test_ucl038_tier_is_t2():
    assert get_tier("UCL-038") == CriticalityTier.T2


def test_ucl038_is_exception_eligible():
    assert is_exception_eligible("UCL-038") is True


def test_ucl038_id_format_valid():
    assert validate_control_id("UCL-038") is True


def test_ucl037_immediate_risk_is_false():
    # Verify UCL-037 does not trigger immediate risk escalation
    entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-037")
    assert entry.immediate_risk is False


def test_ucl037_determining_questions_empty():
    # UCL-037 re-assigned to Training Data Governance (T2) per WQ-UNI-1000.
    # T2 controls have no bypass questions triggered.
    entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-037")
    assert entry.determining_questions == ()


def test_ucl038_no_determining_questions():
    entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-038")
    assert entry.determining_questions == ()
