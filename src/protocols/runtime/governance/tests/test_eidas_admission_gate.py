"""
Tests for EidasAdmissionGate — WQ-UNI-NEW-A.
All dependencies are replaced with fakes/mocks.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementState,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.governance.signature_validation_service import QualifiedValidationReport


def _make_report(
    valid: bool,
    certificate_status: str = "valid",
    failure_reasons: list | None = None,
) -> QualifiedValidationReport:
    return QualifiedValidationReport(
        report_id=f"qvr_{uuid.uuid4().hex[:16]}",
        signature_id="sig_test_001",
        qualified_signature_valid=valid,
        certificate_status=certificate_status,
        signer_identity="test_signer",
        timestamp_verified=valid,
        non_repudiation_binding=valid,
        validation_state="valid" if valid else "invalid",
        failure_reasons=failure_reasons if failure_reasons is not None else ([] if valid else ["test failure"]),
        report_signed_at=datetime.now(timezone.utc).isoformat(),
        report_digest="deadbeef",
    )


def _make_gate(service_report: QualifiedValidationReport, bridge_return=None):
    """Build a gate with all dependencies mocked."""
    from src.protocols.runtime.governance.eidas_admission_gate import EidasAdmissionGate

    mock_service = MagicMock()
    mock_service.validate_qualified_signature.return_value = service_report

    mock_writer = MagicMock()

    mock_bridge = MagicMock()
    if bridge_return is not None:
        mock_bridge.evaluate_for_framework.return_value = bridge_return

    gate = EidasAdmissionGate(
        validation_service=mock_service,
        violation_writer=mock_writer,
        dispatch_bridge=mock_bridge,
    )
    return gate, mock_service, mock_writer, mock_bridge


def test_valid_signature_returns_allowed():
    """A valid signature returns ALLOWED without emitting a violation or calling the bridge."""
    report = _make_report(valid=True)
    gate, mock_service, mock_writer, mock_bridge = _make_gate(report)

    decision = gate.check(signature_id="sig_test_001", verified_by="test_verifier")

    assert decision.enforcement_state == EnforcementState.ALLOWED
    assert decision.control_id == "UCL-037"
    mock_writer.write.assert_not_called()
    mock_bridge.evaluate_for_framework.assert_not_called()
    assert decision.decision_id  # non-empty per-call uuid
    assert decision.violation_id.startswith("eidas_allowed_")  # unique per call


# ---------------------------------------------------------------------------
# Tests 2–5: T1 failures — UCL-037, BLOCKED_HARD
# ---------------------------------------------------------------------------

def _make_blocked_hard() -> EnforcementDecision:
    return EnforcementDecision(
        decision_id=str(uuid.uuid4()),
        enforcement_state=EnforcementState.BLOCKED_HARD,
        violation_id="test_violation",
        control_id="UCL-037",
        tier=ViolationTier.T1,
        resolution_type=ResolutionType.STRUCTURAL,
        unblocking_conditions=(),
        exception_eligible=False,
        authority_required=None,
        temporal_context=datetime.now(timezone.utc).isoformat(),
    )


def test_crypto_failure_routes_ucl037_t1():
    """Crypto verification failure → UCL-037, violation emitted, bridge called."""
    report = _make_report(
        valid=False,
        certificate_status="valid",
        failure_reasons=["verify_signature status=invalid"],
    )
    bridge_decision = _make_blocked_hard()
    gate, _, mock_writer, mock_bridge = _make_gate(report, bridge_decision)

    decision = gate.check(signature_id="sig_test_001", verified_by="test_verifier")

    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    mock_writer.write.assert_called_once()
    written_record = mock_writer.write.call_args.kwargs["violation"]
    assert written_record.control_id == "UCL-037"
    assert written_record.violation_type == "eidas_qualified_signature_invalid"
    assert written_record.blocked is True
    mock_bridge.evaluate_for_framework.assert_called_once()
    call_kwargs = mock_bridge.evaluate_for_framework.call_args.kwargs
    assert call_kwargs["framework_id"] == "EIDAS"
    assert call_kwargs["control_id"] == "UCL-037"
    assert call_kwargs["resolution_type"] == ResolutionType.STRUCTURAL
    assert call_kwargs["unblocking_conditions"] == ()


def test_nonrepudiation_failure_routes_ucl037_t1():
    """Non-repudiation not binding → UCL-037, violation emitted."""
    report = _make_report(
        valid=False,
        certificate_status="valid",
        failure_reasons=["Art 33: non-repudiation proof not legally_binding"],
    )
    bridge_decision = _make_blocked_hard()
    gate, _, mock_writer, mock_bridge = _make_gate(report, bridge_decision)

    decision = gate.check(signature_id="sig_test_001", verified_by="test_verifier")

    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    written_record = mock_writer.write.call_args.kwargs["violation"]
    assert written_record.control_id == "UCL-037"


def test_missing_timestamp_routes_ucl037_t1():
    """Missing Art 42 timestamp → UCL-037, violation emitted."""
    report = _make_report(
        valid=False,
        certificate_status="valid",
        failure_reasons=["Art 42: signature record carries no qualified timestamp token"],
    )
    bridge_decision = _make_blocked_hard()
    gate, _, mock_writer, mock_bridge = _make_gate(report, bridge_decision)

    decision = gate.check(signature_id="sig_test_001", verified_by="test_verifier")

    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    written_record = mock_writer.write.call_args.kwargs["violation"]
    assert written_record.control_id == "UCL-037"


def test_chain_revoked_routes_ucl037_t1():
    """Chain validation revoked (not unavailable) → UCL-037, not UCL-038."""
    report = _make_report(
        valid=False,
        certificate_status="revoked",
        failure_reasons=["Art 32: chain status=revoked"],
    )
    bridge_decision = _make_blocked_hard()
    gate, _, mock_writer, mock_bridge = _make_gate(report, bridge_decision)

    decision = gate.check(signature_id="sig_test_001", verified_by="test_verifier")

    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    written_record = mock_writer.write.call_args.kwargs["violation"]
    assert written_record.control_id == "UCL-037"
    assert written_record.violation_type == "eidas_qualified_signature_invalid"


# ---------------------------------------------------------------------------
# Test 6: T2 failure — UCL-038, BLOCKED_WITH_PATH
# ---------------------------------------------------------------------------

def _make_blocked_with_path() -> EnforcementDecision:
    return EnforcementDecision(
        decision_id=str(uuid.uuid4()),
        enforcement_state=EnforcementState.BLOCKED_WITH_PATH,
        violation_id="test_violation",
        control_id="UCL-038",
        tier=ViolationTier.T2,
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=(),
        exception_eligible=True,
        authority_required="governance-authority",
        temporal_context=datetime.now(timezone.utc).isoformat(),
    )


def test_ocsp_unavailable_routes_ucl038_t2():
    """OCSP validator unavailable → UCL-038, BLOCKED_WITH_PATH, unblocking condition supplied."""
    report = _make_report(
        valid=False,
        certificate_status="unavailable",
        failure_reasons=["Art 32: chain validator unavailable: service down"],
    )
    bridge_decision = _make_blocked_with_path()
    gate, _, mock_writer, mock_bridge = _make_gate(report, bridge_decision)

    decision = gate.check(signature_id="sig_test_001", verified_by="test_verifier")

    assert decision.enforcement_state == EnforcementState.BLOCKED_WITH_PATH
    mock_writer.write.assert_called_once()
    written_record = mock_writer.write.call_args.kwargs["violation"]
    assert written_record.control_id == "UCL-038"
    assert written_record.violation_type == "eidas_validator_unavailable"
    assert written_record.blocked is True

    call_kwargs = mock_bridge.evaluate_for_framework.call_args.kwargs
    assert call_kwargs["framework_id"] == "EIDAS"
    assert call_kwargs["control_id"] == "UCL-038"
    assert call_kwargs["resolution_type"] == ResolutionType.EXISTENCE
    assert len(call_kwargs["unblocking_conditions"]) == 1
    cond = call_kwargs["unblocking_conditions"][0]
    assert cond.condition_id == "eidas_ocsp_service_restore"


# ---------------------------------------------------------------------------
# Tests 7–8: Error propagation — fail-closed
# ---------------------------------------------------------------------------

def test_unknown_signature_id_propagates():
    """ValueError from QualifiedValidationService propagates — no emission, no gate call."""
    from src.protocols.runtime.governance.eidas_admission_gate import EidasAdmissionGate

    mock_service = MagicMock()
    mock_service.validate_qualified_signature.side_effect = ValueError(
        "signature_id 'unknown_sig' not found in store"
    )
    mock_writer = MagicMock()
    mock_bridge = MagicMock()

    gate = EidasAdmissionGate(
        validation_service=mock_service,
        violation_writer=mock_writer,
        dispatch_bridge=mock_bridge,
    )

    with pytest.raises(ValueError, match="not found in store"):
        gate.check(signature_id="unknown_sig", verified_by="test_verifier")

    mock_writer.write.assert_not_called()
    mock_bridge.evaluate_for_framework.assert_not_called()


def test_violation_writer_failure_propagates():
    """If ControlViolationWriter.write() raises, the exception propagates (not swallowed)."""
    from src.protocols.runtime.governance.eidas_admission_gate import EidasAdmissionGate

    report = _make_report(valid=False, certificate_status="valid")

    mock_service = MagicMock()
    mock_service.validate_qualified_signature.return_value = report

    mock_writer = MagicMock()
    mock_writer.write.side_effect = RuntimeError("ImmutableLog write failed")

    mock_bridge = MagicMock()

    gate = EidasAdmissionGate(
        validation_service=mock_service,
        violation_writer=mock_writer,
        dispatch_bridge=mock_bridge,
    )

    with pytest.raises(RuntimeError, match="ImmutableLog write failed"):
        gate.check(signature_id="sig_test_001", verified_by="test_verifier")

    mock_bridge.evaluate_for_framework.assert_not_called()
