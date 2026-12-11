"""
WQ-ARCH-14-FOLLOWUP — the eIDAS gate routes failures through the framework-aware
bridge entrypoint (``evaluate_for_framework``), so a real eIDAS enforcement
decision carries a ``regulation_binding`` and PRISM emits a non-empty
``regulatory_basis`` when an "EIDAS" binding is current in the store.

These tests drive the REAL ``DispatchEnforcementBridge`` (not a mock) with an
isolated tmp binding store, so the framework-aware stamp path is exercised
end-to-end without writing the real
``runtime/data/regulation_version_bindings.json``.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.invariant.enforcement_gate import EnforcementState
from src.protocols.runtime.compliance.regulation_version_binding import (
    RegulationVersionBinding,
    RegulationVersionBindingStore,
)
from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge
from src.protocols.runtime.governance.eidas_admission_gate import (
    EidasAdmissionGate,
    _EIDAS_FRAMEWORK_ID,
)
from src.protocols.runtime.governance.signature_validation_service import (
    QualifiedValidationReport,
)
from src.protocols.runtime.prism.enforcement_explainer import _derive_regulatory_basis


def _invalid_report() -> QualifiedValidationReport:
    """A report that fails qualified-signature validation (T1, UCL-037)."""
    return QualifiedValidationReport(
        report_id=f"qvr_{uuid.uuid4().hex[:16]}",
        signature_id="sig_arch14_fu",
        qualified_signature_valid=False,
        certificate_status="valid",
        signer_identity="test_signer",
        timestamp_verified=False,
        non_repudiation_binding=False,
        validation_state="invalid",
        failure_reasons=["verify_signature status=invalid"],
        report_signed_at=datetime.now(timezone.utc).isoformat(),
        report_digest="deadbeef",
    )


def _valid_report() -> QualifiedValidationReport:
    """A report that passes — ALLOWED path."""
    return QualifiedValidationReport(
        report_id=f"qvr_{uuid.uuid4().hex[:16]}",
        signature_id="sig_arch14_fu_ok",
        qualified_signature_valid=True,
        certificate_status="valid",
        signer_identity="test_signer",
        timestamp_verified=True,
        non_repudiation_binding=True,
        validation_state="valid",
        failure_reasons=[],
        report_signed_at=datetime.now(timezone.utc).isoformat(),
        report_digest="deadbeef",
    )


def _gate_with_real_bridge(
    report: QualifiedValidationReport, store: RegulationVersionBindingStore
) -> EidasAdmissionGate:
    """Build a gate whose validation service is stubbed to return ``report`` but
    whose dispatch bridge is the REAL one over an isolated ``store``."""
    mock_service = MagicMock()
    mock_service.validate_qualified_signature.return_value = report

    bridge = DispatchEnforcementBridge(binding_store=store)

    return EidasAdmissionGate(
        validation_service=mock_service,
        violation_writer=MagicMock(),
        dispatch_bridge=bridge,
    )


def _eidas_binding() -> RegulationVersionBinding:
    return RegulationVersionBinding(
        engine_id="eidas_qualified_signature_v1",
        framework_id=_EIDAS_FRAMEWORK_ID,  # "EIDAS"
        bound_version="2.0",
        bound_effective_date="2024-05-20",
        ingested_at=datetime.now(timezone.utc).isoformat(),
        ingested_by="Architect",
        source_ref="https://eur-lex.europa.eu/eli/reg/2024/1183",
    )


def test_eidas_failure_with_binding_stamps_basis(tmp_path):
    """eIDAS qualified-signature FAILURE with an "EIDAS" binding ingested →
    decision carries regulation_binding (framework_id == "EIDAS") AND PRISM
    _derive_regulatory_basis is non-empty."""
    store = RegulationVersionBindingStore(
        data_path=tmp_path / "bindings.json"
    )
    store.ingest(_eidas_binding())

    gate = _gate_with_real_bridge(_invalid_report(), store)
    decision = gate.check(signature_id="sig_arch14_fu", verified_by="verifier")

    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.regulation_binding is not None
    assert decision.regulation_binding.framework_id == "EIDAS"

    basis = _derive_regulatory_basis(decision)
    assert basis  # non-empty
    assert basis == ["EIDAS (version 2.0)"]


def test_eidas_failure_without_binding_has_empty_basis(tmp_path):
    """eIDAS failure with NO "EIDAS" binding in the store → regulation_binding is
    None and basis is [] (no regression — honest empty)."""
    store = RegulationVersionBindingStore(
        data_path=tmp_path / "bindings.json"
    )
    # NO binding ingested.

    gate = _gate_with_real_bridge(_invalid_report(), store)
    decision = gate.check(signature_id="sig_arch14_fu", verified_by="verifier")

    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.regulation_binding is None
    assert _derive_regulatory_basis(decision) == []


def test_eidas_valid_allowed_path_has_no_binding(tmp_path):
    """eIDAS qualified-signature VALID (ALLOWED path) → decision carries no
    regulation_binding even when an "EIDAS" binding is current. _allowed_decision
    is untouched (it does not route through the bridge)."""
    store = RegulationVersionBindingStore(
        data_path=tmp_path / "bindings.json"
    )
    store.ingest(_eidas_binding())

    gate = _gate_with_real_bridge(_valid_report(), store)
    decision = gate.check(
        signature_id="sig_arch14_fu_ok", verified_by="verifier"
    )

    assert decision.enforcement_state == EnforcementState.ALLOWED
    assert decision.regulation_binding is None
    assert _derive_regulatory_basis(decision) == []
