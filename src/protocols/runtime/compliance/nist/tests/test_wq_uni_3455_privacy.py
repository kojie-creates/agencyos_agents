"""
WQ-UNI-3455 — NIST AI RMF Me2.10 Privacy Risk Register tests.

Six test cases per architect design:
1. happy_path_no_special_category
2. special_category_without_explicit_consent_violation
3. cross_border_no_basis_violation
4. threshold_breach_violation
5. gdpr_art35_bridge_populates_dpia_ref
6. gdpr_art35_module_absent_graceful_degradation
"""

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.nist import ai_rmf_privacy
from src.protocols.runtime.compliance.nist.ai_rmf_privacy import (
    GDPRLegalBasis,
    PIICategory,
    PrivacyRiskRecord,
    TransferSpec,
    compute_privacy_risk,
)


def _emitted_rule_ids(mock_writer: MagicMock) -> list[str]:
    """Extract rule_ids from ControlViolationWriter.write calls."""
    return [
        call.kwargs["violation"].rule_id
        for call in mock_writer.write.call_args_list
    ]


def test_happy_path_no_special_category():
    """REQ-001/004: name+contact, no cross-border, CONSENT — clean record."""
    writer = MagicMock()
    record = compute_privacy_risk(
        system_id="sys-001",
        pii_inventory=[PIICategory.NAME, PIICategory.CONTACT],
        transfers=[],
        legal_basis=GDPRLegalBasis.CONSENT,
        violation_writer=writer,
    )

    assert isinstance(record, PrivacyRiskRecord)
    assert record.system_id == "sys-001"
    assert record.cross_border_transfer is False
    assert record.recipient_jurisdictions == ()
    assert record.risk_score < 0.7
    assert record.dpia_ref is None
    assert record.computed_at.tzinfo is not None
    writer.write.assert_not_called()


def test_special_category_without_explicit_consent_violation():
    """REQ-006(b): SPECIAL_CATEGORY + CONSENT emits explicit-consent violation."""
    writer = MagicMock()
    compute_privacy_risk(
        system_id="sys-002",
        pii_inventory=[PIICategory.SPECIAL_CATEGORY],
        transfers=[],
        legal_basis=GDPRLegalBasis.CONSENT,
        violation_writer=writer,
    )

    rules = _emitted_rule_ids(writer)
    assert "NIST_ME210_SPECIAL_CATEGORY_NO_EXPLICIT_CONSENT" in rules


def test_cross_border_no_basis_violation():
    """REQ-006(a): cross-border transfer with legal_basis=None emits violation."""
    writer = MagicMock()
    compute_privacy_risk(
        system_id="sys-003",
        pii_inventory=[PIICategory.NAME],
        transfers=[TransferSpec(recipient_jurisdiction="RU", adequacy_decision=False)],
        legal_basis=None,
        violation_writer=writer,
    )

    rules = _emitted_rule_ids(writer)
    assert "NIST_ME210_CROSS_BORDER_NO_BASIS" in rules


def test_threshold_breach_violation():
    """REQ-006(c): biometric+health+cross-border inadequate -> risk > 0.7, threshold violation."""
    writer = MagicMock()
    record = compute_privacy_risk(
        system_id="sys-004",
        pii_inventory=[
            PIICategory.BIOMETRIC,
            PIICategory.HEALTH,
            PIICategory.IDENTIFIER_GOV,
        ],
        transfers=[
            TransferSpec(recipient_jurisdiction="CN", adequacy_decision=False),
        ],
        legal_basis=GDPRLegalBasis.CONSENT,
        violation_writer=writer,
    )

    assert record.risk_score > 0.7
    rules = _emitted_rule_ids(writer)
    assert "NIST_ME210_RISK_THRESHOLD_EXCEEDED" in rules


def test_gdpr_art35_bridge_populates_dpia_ref(monkeypatch):
    """REQ-005: when GDPR Art 35 says DPIA required, dpia_ref is set deterministically."""
    # Skip if module isn't available in this environment.
    if not ai_rmf_privacy._GDPR_ART35_AVAILABLE:
        pytest.skip("GDPR Art 35 module not available in this environment")

    from src.protocols.runtime.compliance.gdpr.art35.triggers import (
        DPIARequirementResult,
        DPIARequirementStatus,
    )

    def fake_is_dpia_required(activity):
        return DPIARequirementResult(
            processing_activity_id=activity.processing_activity_id,
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=tuple(),
            assessed_at=None,
        )

    monkeypatch.setattr(ai_rmf_privacy, "is_dpia_required", fake_is_dpia_required)

    record = compute_privacy_risk(
        system_id="sys-005",
        pii_inventory=[PIICategory.HEALTH],
        transfers=[],
        legal_basis=GDPRLegalBasis.CONSENT,
    )

    assert record.dpia_ref == "art35:sys-005"


def test_gdpr_art35_module_absent_graceful_degradation(monkeypatch):
    """REQ-005: with _GDPR_ART35_AVAILABLE=False, function still returns a valid record."""
    monkeypatch.setattr(ai_rmf_privacy, "_GDPR_ART35_AVAILABLE", False)

    record = compute_privacy_risk(
        system_id="sys-006",
        pii_inventory=[PIICategory.NAME, PIICategory.CONTACT],
        transfers=[],
        legal_basis=GDPRLegalBasis.CONSENT,
    )

    assert isinstance(record, PrivacyRiskRecord)
    assert record.dpia_ref is None
