"""
WQ-UNI-3084 -- CCPA Compliance Engine.

Orchestrates all six CCPA consumer rights and provides:
  - Entity-level compliance assessment
  - Consumer request evaluation
  - Opt-out signal verification
  - GDPR overlap mapping
  - SLA registration and tracking
  - Violation emission via ControlViolationWriter

Opt-out enforcement mode: Enforce (statutory right with mandatory compliance).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAComplianceRecord,
    CCPAOptOutSignal,
    CCPARequest,
    CCPAAssessmentResult,
    CCPA_FAILURE_TYPES,
    get_gdpr_cross_reference,
)
from src.protocols.runtime.compliance.ccpa.right_to_know import (
    check_right_to_know,
    assess_right_to_know_request,
)
from src.protocols.runtime.compliance.ccpa.right_to_delete import (
    check_right_to_delete,
    assess_right_to_delete_request,
)
from src.protocols.runtime.compliance.ccpa.right_to_opt_out import (
    check_right_to_opt_out,
    assess_opt_out_signal,
    assess_opt_out_request,
)
from src.protocols.runtime.compliance.ccpa.right_to_correct import (
    check_right_to_correct,
    assess_right_to_correct_request,
)
from src.protocols.runtime.compliance.ccpa.right_to_limit_use import (
    check_right_to_limit_use,
    assess_limit_use_request,
)
from src.protocols.runtime.compliance.ccpa.right_to_non_discrimination import (
    check_non_discrimination,
)


# ---------------------------------------------------------------------------
# UCL Control ID Mapping
# ---------------------------------------------------------------------------

UCL_CONTROL_MAP: Dict[CCPARight, str] = {
    CCPARight.RIGHT_TO_KNOW: "UCL-042a",
    CCPARight.RIGHT_TO_DELETE: "UCL-042b",
    CCPARight.RIGHT_TO_OPT_OUT: "UCL-042c",
    CCPARight.RIGHT_TO_CORRECT: "UCL-042d",
    CCPARight.RIGHT_TO_LIMIT_USE: "UCL-042e",
    CCPARight.RIGHT_TO_NON_DISCRIMINATION: "UCL-042f",
}

VIOLATION_RULE_MAP: Dict[CCPARight, str] = {
    CCPARight.RIGHT_TO_KNOW: "ccpa_right_to_know_violation",
    CCPARight.RIGHT_TO_DELETE: "ccpa_right_to_delete_violation",
    CCPARight.RIGHT_TO_OPT_OUT: "ccpa_right_to_opt_out_violation",
    CCPARight.RIGHT_TO_CORRECT: "ccpa_right_to_correct_violation",
    CCPARight.RIGHT_TO_LIMIT_USE: "ccpa_right_to_limit_use_violation",
    CCPARight.RIGHT_TO_NON_DISCRIMINATION: "ccpa_right_to_non_discrimination_violation",
}


# ---------------------------------------------------------------------------
# Optional ControlViolationWriter import
# ---------------------------------------------------------------------------

_control_writer: Optional["ControlViolationWriter"] = None  # type: ignore  # noqa: F821


def configure_engine_control_writer(writer: "ControlViolationWriter") -> None:  # type: ignore  # noqa: F821
    """Configure the ControlViolationWriter for the CCPA engine."""
    global _control_writer
    _control_writer = writer


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class CCPAComplianceEngine:
    """
    CCPA compliance orchestrator.

    Public methods:
        assess_entity(entity_id, rights=None) -> CCPAAssessmentResult
            Assess an entity's compliance across specified (or all) CCPA rights.

        evaluate_request(request: CCPARequest, evidence) -> CCPAAssessmentResult
            Evaluate a single consumer request.

        check_opt_out_signal(signal: CCPAOptOutSignal) -> bool
            Verify opt-out signal was honored.

        get_gdpr_overlap(right: CCPARight) -> str | None
            Return GDPR cross-reference string for a CCPA right.

        register_sla_tracking(request_id, sla_deadline) -> None
            Register a CCPA request for SLA monitoring.
    """

    def __init__(self, control_writer: Optional[object] = None):
        """
        Initialize the CCPA compliance engine.

        Args:
            control_writer: Optional ControlViolationWriter instance for
                emitting violation records.
        """
        if control_writer is not None:
            configure_engine_control_writer(control_writer)

        self._sla_registry: Dict[str, str] = {}

    def assess_entity(
        self,
        entity_id: str,
        rights: Optional[Tuple[CCPARight, ...]] = None,
    ) -> CCPAAssessmentResult:
        """
        Assess an entity's compliance across specified (or all) CCPA rights.

        Args:
            entity_id: Entity identifier.
            rights: Specific rights to assess. If None, assesses all 6 rights.

        Returns:
            CCPAAssessmentResult with per-right records and overall status.
        """
        if rights is None:
            rights = tuple(CCPARight)

        assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        records: List[CCPAComplianceRecord] = []
        non_compliant_count = 0
        partial_count = 0

        for right in rights:
            record = self._assess_single_right(entity_id, right, assessed_at)
            records.append(record)
            if record.status == CCPAComplianceStatus.non_compliant:
                non_compliant_count += 1
                self._emit_violation(record)
            elif record.status == CCPAComplianceStatus.partial:
                partial_count += 1

        if non_compliant_count > 0:
            overall_status = "non_compliant"
        elif partial_count > 0:
            overall_status = "partial"
        else:
            overall_status = "compliant"

        # Build GDPR overlap summary
        gdpr_summary: Dict[str, str] = {}
        for right in rights:
            ref = get_gdpr_cross_reference(right)
            if ref:
                gdpr_summary[right.value] = ref

        return CCPAAssessmentResult(
            entity_id=entity_id,
            rights=tuple(records),
            overall_status=overall_status,
            assessed_at=assessed_at,
            gdpr_overlap_summary=gdpr_summary,
        )

    def _assess_single_right(
        self,
        entity_id: str,
        right: CCPARight,
        assessed_at: str,
    ) -> CCPAComplianceRecord:
        """Assess a single CCPA right for an entity."""
        if right == CCPARight.RIGHT_TO_KNOW:
            return check_right_to_know(entity_id, assessed_at=assessed_at)
        elif right == CCPARight.RIGHT_TO_DELETE:
            return check_right_to_delete(entity_id, assessed_at=assessed_at)
        elif right == CCPARight.RIGHT_TO_OPT_OUT:
            return check_right_to_opt_out(entity_id, assessed_at=assessed_at)
        elif right == CCPARight.RIGHT_TO_CORRECT:
            return check_right_to_correct(entity_id, assessed_at=assessed_at)
        elif right == CCPARight.RIGHT_TO_LIMIT_USE:
            return check_right_to_limit_use(entity_id, assessed_at=assessed_at)
        elif right == CCPARight.RIGHT_TO_NON_DISCRIMINATION:
            return check_non_discrimination(entity_id, assessed_at=assessed_at)
        else:
            raise ValueError(f"Unknown CCPARight: {right}")

    def evaluate_request(
        self,
        request: CCPARequest,
        evidence: Optional[Dict[str, bool]] = None,
    ) -> CCPAAssessmentResult:
        """
        Evaluate a single consumer request.

        Args:
            request: The CCPARequest to evaluate.
            evidence: Optional dict of evidence flags to pass to the
                right-specific assess function.

        Returns:
            CCPAAssessmentResult with the evaluated record.
        """
        if evidence is None:
            evidence = {}

        assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        right = request.right
        gdpr_ref = get_gdpr_cross_reference(right)
        gdpr_summary: Dict[str, str] = {}
        if gdpr_ref:
            gdpr_summary[right.value] = gdpr_ref

        if right == CCPARight.RIGHT_TO_KNOW:
            record = assess_right_to_know_request(request, **evidence, assessed_at=assessed_at)
        elif right == CCPARight.RIGHT_TO_DELETE:
            record = assess_right_to_delete_request(request, **evidence, assessed_at=assessed_at)
        elif right == CCPARight.RIGHT_TO_OPT_OUT:
            record = assess_opt_out_request(request, **evidence, assessed_at=assessed_at)
        elif right == CCPARight.RIGHT_TO_CORRECT:
            record = assess_right_to_correct_request(request, **evidence, assessed_at=assessed_at)
        elif right == CCPARight.RIGHT_TO_LIMIT_USE:
            record = assess_limit_use_request(request, **evidence, assessed_at=assessed_at)
        elif right == CCPARight.RIGHT_TO_NON_DISCRIMINATION:
            record = check_non_discrimination(
                entity_id=request.consumer_id,
                rights_exercised=True,
                assessed_at=assessed_at,
            )
        else:
            raise ValueError(f"Unknown CCPARight: {right}")

        if record.status == CCPAComplianceStatus.non_compliant:
            self._emit_violation(record)

        overall_status = record.status.value

        return CCPAAssessmentResult(
            entity_id=request.consumer_id,
            rights=(record,),
            overall_status=overall_status,
            assessed_at=assessed_at,
            gdpr_overlap_summary=gdpr_summary,
        )

    def check_opt_out_signal(self, signal: CCPAOptOutSignal) -> bool:
        """
        Verify opt-out signal was honored.

        Args:
            signal: The CCPAOptOutSignal to check.

        Returns:
            True if the signal was honored, False otherwise.
        """
        return signal.honored

    def get_gdpr_overlap(self, right: CCPARight) -> Optional[str]:
        """
        Return GDPR cross-reference string for a CCPA right.

        Args:
            right: The CCPARight to look up.

        Returns:
            GDPR article reference string, or None if no direct analog.
        """
        return get_gdpr_cross_reference(right)

    def register_sla_tracking(self, request_id: str, sla_deadline: str) -> None:
        """
        Register a CCPA request for SLA monitoring.

        Args:
            request_id: Unique request identifier.
            sla_deadline: ISO8601 UTC deadline string.
        """
        self._sla_registry[request_id] = sla_deadline

    def check_sla_compliance(self, request_id: str) -> bool:
        """
        Check if a registered SLA deadline has been met.

        Args:
            request_id: Request identifier previously registered.

        Returns:
            True if within SLA deadline, False if expired or not found.
        """
        deadline = self._sla_registry.get(request_id)
        if deadline is None:
            return False
        now = datetime.now(timezone.utc)
        deadline_dt = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
        return now <= deadline_dt

    def _emit_violation(self, record: CCPAComplianceRecord) -> None:
        """Emit ``ucl_control_violation`` event via the module-level writer."""
        if _control_writer is None:
            return

        control_id = UCL_CONTROL_MAP.get(record.right, "UCL-042-unknown")
        rule_id = VIOLATION_RULE_MAP.get(record.right, "ccpa_unknown_violation")

        try:
            _control_writer._emit(
                payload={
                    "control_id": control_id,
                    "rule_id": rule_id,
                    "violation_type": "ccpa_violation",
                    "entity_id": record.entity_id,
                    "evidence_ref": record.evidence_ref,
                    "consequence_owner": "Engineering",
                    "accountable_role": "Architect",
                    "assessed_at": record.assessed_at,
                    "source": "runtime.compliance.ccpa",
                },
                trace_id=f"ccpa-violation-{uuid.uuid4().hex[:8]}",
                turn_number=1,
                sequence=1,
            )
        except Exception:  # pragma: no cover
            pass  # Writer failure must not crash the engine


def configure_ccpa_control_writer(writer: object) -> None:
    """
    Module-level control writer configuration.

    This is called by the regulatory surface factory to wire the shared
    ControlViolationWriter into the CCPA module.

    Args:
        writer: A ControlViolationWriter instance.
    """
    configure_engine_control_writer(writer)
