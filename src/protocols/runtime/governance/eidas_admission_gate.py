"""
WQ-UNI-NEW-A — eIDAS 2.0 Admission Gate.

Wires QualifiedValidationService into OBEXGATE enforcement layer.
On failure: emits ControlViolationRecord + routes to EnforcementGate.
On success: returns synthetic ALLOWED EnforcementDecision.

Fail-closed: no fallback to ALLOWED on any unhandled error.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
    canonical_incident_emit,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionContext,
    ConditionType,
    UnblockingCondition,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementState,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge
from src.protocols.runtime.governance.signature_validation_service import (
    QualifiedValidationReport,
    QualifiedValidationService,
)
from src.protocols.runtime.governance.signature_validator import CertificateChainValidator
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


_UCL_SIGNATURE_VALIDITY = "UCL-037"
_UCL_VALIDATOR_UNAVAILABLE = "UCL-038"

# WQ-ARCH-14-FOLLOWUP — the gate's own regulation identity. Supplied to the
# framework-aware bridge entrypoint so a real eIDAS enforcement decision carries
# a regulation_binding when an "EIDAS" binding is current in the store. This is
# the gate's intrinsic regulation (it IS the eIDAS gate), NOT derived from
# control_id. No "EIDAS" binding is ingested by default → basis stays [] (no
# regression) until one is.
_EIDAS_FRAMEWORK_ID = "EIDAS"

_OCSP_RESTORE_CONDITION = UnblockingCondition(
    condition_id="eidas_ocsp_service_restore",
    condition_type=ConditionType.CONTROL_STATE_VALID,
    parameters={
        "control_id": "UCL-038",
        "evaluation_context": '{"service": "ocsp_crl_validator", "required_state": "available"}',
    },
    description="Restore OCSP/CRL validation service to available state",
)


class EidasAdmissionGate:
    def __init__(
        self,
        validation_service: QualifiedValidationService,
        violation_writer: ControlViolationWriter,
        dispatch_bridge: DispatchEnforcementBridge,
        consequence_owner: str = "Engineering",
        accountable_role: str = "Architect",
        ownership_basis: str = "eIDAS 2.0 Art 33 qualified signature enforcement",
        event_log: Optional[ImmutableEventLog] = None,
    ) -> None:
        self._validation_service = validation_service
        self._violation_writer = violation_writer
        self._dispatch_bridge = dispatch_bridge
        self._consequence_owner = consequence_owner
        self._accountable_role = accountable_role
        self._ownership_basis = ownership_basis
        self._event_log = event_log

    def check(
        self,
        signature_id: str,
        verified_by: str,
        *,
        document_bytes: Optional[bytes] = None,
        chain_validator: Optional[CertificateChainValidator] = None,
        condition_context: Optional[ConditionContext] = None,
    ) -> EnforcementDecision:
        report = self._validation_service.validate_qualified_signature(
            signature_id=signature_id,
            verified_by=verified_by,
            document_bytes=document_bytes,
            chain_validator=chain_validator,
        )

        if self._event_log is not None:
            self._event_log.append_event(
                trace_id=f"eidas_check_{signature_id}",
                turn_number=0,
                event_type="ucl_control_violation" if not report.qualified_signature_valid else "governance_decision",
                payload={
                    "signature_id": signature_id,
                    "verified_by": verified_by,
                    "qualified_signature_valid": report.qualified_signature_valid,
                },
                ai_system_id="eidas_admission_gate",
            )

        if report.qualified_signature_valid:
            return self._allowed_decision()

        return self._enforce_failure(report, condition_context)

    def _allowed_decision(self) -> EnforcementDecision:
        return EnforcementDecision(
            decision_id=str(uuid.uuid4()),
            enforcement_state=EnforcementState.ALLOWED,
            violation_id=f"eidas_allowed_{uuid.uuid4().hex[:12]}",
            control_id=_UCL_SIGNATURE_VALIDITY,
            tier=ViolationTier.T1,
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=(),
            exception_eligible=False,
            authority_required=None,
            temporal_context=datetime.now(timezone.utc).isoformat(),
        )

    def _enforce_failure(
        self,
        report: QualifiedValidationReport,
        condition_context: Optional[ConditionContext],
    ) -> EnforcementDecision:
        is_unavailable = report.certificate_status == "unavailable"
        control_id = _UCL_VALIDATOR_UNAVAILABLE if is_unavailable else _UCL_SIGNATURE_VALIDITY
        violation_type = (
            "eidas_validator_unavailable"
            if is_unavailable
            else "eidas_qualified_signature_invalid"
        )
        resolution_type = ResolutionType.EXISTENCE if is_unavailable else ResolutionType.STRUCTURAL
        unblocking = (_OCSP_RESTORE_CONDITION,) if is_unavailable else ()
        violation_id = f"eidas_{uuid.uuid4().hex[:12]}"

        record = ControlViolationRecord(
            control_id=control_id,
            rule_id="EIDAS_ART33_QUALIFIED_VALIDATION",
            actor_id=report.signature_id,
            violation_type=violation_type,
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=True,
            consequence_owner=self._consequence_owner,
            accountable_role=self._accountable_role,
            ownership_basis=self._ownership_basis,
        )
        self._violation_writer.write(
            violation=record,
            trace_id=f"eidas_gate_{violation_id}",
            turn_number=0,
            sequence=0,
        )

        return self._dispatch_bridge.evaluate_for_framework(
            framework_id=_EIDAS_FRAMEWORK_ID,
            violation_id=violation_id,
            control_id=control_id,
            resolution_type=resolution_type,
            unblocking_conditions=unblocking,
            condition_context=condition_context,
        )


__all__ = ["EidasAdmissionGate"]
