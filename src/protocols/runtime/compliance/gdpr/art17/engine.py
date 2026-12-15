"""
GDPR Art 17 Right to Erasure Engine — WQ-UNI-366.

Top-level orchestration of the Art 17 enforcement pipeline:
  1. Accept ErasureRequest (data subject OR Art 5 breach trigger)
  2. Evaluate all five Art 17(3) refusal grounds
  3. Execute cascading erasure OR produce refusal attestation
  4. Emit LateErasureAlert if SLA breached

EVF instrument: gdpr-art17-v1

Usage::

    engine = Art17Engine()

    # Reactive path
    result = engine.submit_erasure_request(
        data_subject_id="actor_123",
        trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
    )

    # Proactive path (Art 5 breach subscription)
    breach = StorageLimitationBreach(...)
    result = engine.submit_from_art5_breach(breach)

    # Evaluate grounds
    result = engine.evaluate_refusal_grounds(req_id, evaluations)

    # Execute erasure
    result = engine.execute_erasure(req_id, store_ids=["store_a", "store_b"])
    result = engine.update_store_status(req_id, "store_a", StoreErasureStatus.ERASED)
    result = engine.update_store_status(req_id, "store_b", StoreErasureStatus.ERASED)

Regulatory basis: GDPR Art 17 (EU) 2016/679
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional

# WQ-UNI-422: Import control violation writer
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
except ImportError:
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

from src.protocols.runtime.compliance.gdpr.art5.events import StorageLimitationBreach
from src.protocols.runtime.compliance.gdpr.art17.schema import (
    ErasureAttestation,
    ErasurePhase,
    ErasureRefusalAttestation,
    ErasureRequest,
    ErasureRequestTrigger,
    GroundEvaluationResult,
    LateErasureAlert,
    RefusalGround,
    StoreErasureStatus,
)
from src.protocols.runtime.compliance.gdpr.art17.erasure_engine import CascadingErasureEngine
from src.protocols.runtime.compliance.gdpr.art17.erasure_engine import CascadingErasureResult
from src.protocols.runtime.compliance.gdpr.art17.event_handlers import StorageLimitationBreachHandler
from src.protocols.runtime.compliance.gdpr.art17.lifecycle import Art17LifecycleStateMachine
from src.protocols.runtime.compliance.gdpr.art17.request import create_erasure_request


# ---------------------------------------------------------------------------
# Engine result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art17EngineResult:
    """
    Outcome of an Art 17 engine operation.

    Fields:
      erasure_request:   The current ErasureRequest (may be None).
      erasure_attestation: ErasureAttestation if erasure is complete.
      refusal_attestation: ErasureRefusalAttestation if refusal is complete.
      next_phase:         Next expected phase (if incomplete).
      late_alert:         LateErasureAlert if SLA was breached.
      breach_events:      Any breach events emitted during this operation.
    """
    erasure_request: Optional[ErasureRequest] = None
    erasure_attestation: Optional[ErasureAttestation] = None
    refusal_attestation: Optional[ErasureRefusalAttestation] = None
    next_phase: Optional[ErasurePhase] = None
    late_alert: Optional[LateErasureAlert] = None
    breach_events: List = field(default_factory=list)


# ---------------------------------------------------------------------------
# Art17Engine
# ---------------------------------------------------------------------------

class Art17Engine:
    """
    GDPR Art 17 Right to Erasure enforcement engine.

    Thread-safe: all internal state protected by reentrant lock.

    Architecture:
      - submit_erasure_request / submit_from_art5_breach: create request
      - evaluate_refusal_grounds: evaluate all 5 Art 17(3) grounds
      - execute_erasure: initiate cascading erasure
      - update_store_status: update per-store status
      - check_sla: check 72h deadline and emit LateErasureAlert if needed
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.RLock()
        # request_id -> ErasureRequest (mutable state)
        self._requests: Dict[str, ErasureRequest] = {}
        # request_id -> Art17LifecycleStateMachine
        self._lifecycles: Dict[str, Art17LifecycleStateMachine] = {}
        # Erasure engine for cascading erasure
        self._erasure_engine = CascadingErasureEngine()
        # Art 5 breach event handler
        self._breach_handler = StorageLimitationBreachHandler()
        # WQ-UNI-422: Control violation writer
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        request_id: str,
        data_subject_id: str,
        violation_type: str,
        rule_id: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art 17 violations."""
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id="UCL-032",
            rule_id=rule_id,
            actor_id=data_subject_id,
            violation_type=violation_type,
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Art 17 engine emission",
        )
        trace_id = f"art17-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    # ---- Submission ----

    def submit_erasure_request(
        self,
        data_subject_id: str,
        trigger: ErasureRequestTrigger = ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        processing_activity_id: Optional[str] = None,
        data_categories: Optional[tuple[str, ...]] = None,
        actor_store_lookup=None,
    ) -> Art17EngineResult:
        """
        Submit a new erasure request (data subject reactive path).

        Parameters
        ----------
        data_subject_id:
            Actor ID of the data subject.
        trigger:
            Always DATA_SUBJECT_REQUEST for this method.
        processing_activity_id:
            Which processing activity is in scope.
        data_categories:
            Data categories in scope (all if None).
        actor_store_lookup:
            Optional callable for actor store lookup (defaults to stub).

        Returns
        -------
        Art17EngineResult with the created ErasureRequest.
        """
        with self._lock:
            request = create_erasure_request(
                data_subject_id=data_subject_id,
                trigger=trigger,
                processing_activity_id=processing_activity_id,
                data_categories=data_categories,
                actor_store_lookup=actor_store_lookup,
            )
            self._requests[request.request_id] = request

            sm = Art17LifecycleStateMachine(
                request_id=request.request_id,
                data_subject_id=data_subject_id,
                trigger=trigger,
                processing_activity_id=processing_activity_id,
            )
            self._lifecycles[request.request_id] = sm

            return Art17EngineResult(
                erasure_request=request,
                erasure_attestation=None,
                refusal_attestation=None,
                next_phase=ErasurePhase.REFUSAL_GROUNDS_EVALUATION,
                late_alert=None,
                breach_events=[],
            )

    def submit_from_art5_breach(
        self,
        breach: StorageLimitationBreach,
    ) -> Art17EngineResult:
        """
        Submit a new erasure request from Art 5 StorageLimitationBreach (proactive path).

        Parameters
        ----------
        breach:
            The StorageLimitationBreach event from Art 5.

        Returns
        -------
        Art17EngineResult with the created ErasureRequest.
        """
        with self._lock:
            request = self._breach_handler.handle_storage_limitation_breach(breach)
            self._requests[request.request_id] = request

            sm = Art17LifecycleStateMachine(
                request_id=request.request_id,
                data_subject_id=request.data_subject_id,
                trigger=ErasureRequestTrigger.ART5_STORAGE_BREACH,
                processing_activity_id=request.processing_activity_id,
            )
            self._lifecycles[request.request_id] = sm

            return Art17EngineResult(
                erasure_request=request,
                erasure_attestation=None,
                refusal_attestation=None,
                next_phase=ErasurePhase.REFUSAL_GROUNDS_EVALUATION,
                late_alert=None,
                breach_events=[],
            )

    # ---- Ground evaluation ----

    def evaluate_refusal_grounds(
        self,
        erasure_request_id: str,
        ground_evaluations: Dict[RefusalGround, GroundEvaluationResult],
    ) -> Art17EngineResult:
        """
        Evaluate all five Art 17(3) refusal grounds.

        If any ground applies -> refusal path.
        If all grounds do not apply -> erasure path.

        Parameters
        ----------
        erasure_request_id:
            The request to evaluate.
        ground_evaluations:
            Dict mapping each ground to its evaluation result.

        Returns
        -------
        Art17EngineResult with next_phase and either refusal_attestation or None.
        """
        with self._lock:
            if erasure_request_id not in self._requests:
                raise ValueError(f"Erasure request '{erasure_request_id}' not found")

            sm = self._lifecycles[erasure_request_id]
            req = self._requests[erasure_request_id]

            # Transition to evaluation phase
            sm.transition_to_evaluation()

            # Store ground results in request
            for ground, result in ground_evaluations.items():
                req = req.add_ground_result(result)
            # Also update in the request dict (currently only sm is updated)
            self._requests[erasure_request_id] = req

            # Determine if any ground applies
            any_applies = any(r.applies for r in ground_evaluations.values())

            if any_applies:
                # Refusal path - emit violation
                now = datetime.now(timezone.utc).isoformat()
                self._emit_violation(
                    request_id=erasure_request_id,
                    data_subject_id=req.data_subject_id,
                    violation_type="gdpr_art17_erasure_violation",
                    rule_id="art17-refusal-grounds",
                    detected_at=now,
                )
                applicable_grounds = [
                    g for g, r in ground_evaluations.items() if r.applies
                ]
                justification = "; ".join(
                    f"{g.value}: {ground_evaluations[g].reason}"
                    for g in applicable_grounds
                )
                sm.transition_to_erasure_or_refusal(
                    all_grounds_apply=True,
                    ground_results=ground_evaluations,
                )
                sm.complete_refusal(
                    applicable_grounds=applicable_grounds,
                    refusal_justification=justification,
                )
                refusal_att = sm.get_refusal_attestation()
                return Art17EngineResult(
                    erasure_request=req,
                    erasure_attestation=None,
                    refusal_attestation=refusal_att,
                    next_phase=ErasurePhase.REFUSAL_DECISION,
                    late_alert=None,
                    breach_events=[],
                )
            else:
                # Erasure path
                sm.transition_to_erasure_or_refusal(
                    all_grounds_apply=False,
                    ground_results=ground_evaluations,
                )
                return Art17EngineResult(
                    erasure_request=req,
                    erasure_attestation=None,
                    refusal_attestation=None,
                    next_phase=ErasurePhase.EXECUTE_ERASURE,
                    late_alert=None,
                    breach_events=[],
                )

    # ---- Erasure execution ----

    def execute_erasure(
        self,
        erasure_request_id: str,
        store_ids: List[str],
    ) -> Art17EngineResult:
        """
        Initiate cascading erasure across the given stores.

        Parameters
        ----------
        erasure_request_id:
            The erasure request to execute.
        store_ids:
            List of data store identifiers.

        Returns
        -------
        Art17EngineResult with updated request.
        """
        with self._lock:
            if erasure_request_id not in self._requests:
                raise ValueError(f"Erasure request '{erasure_request_id}' not found")

            req = self._requests[erasure_request_id]

            # Update request phase
            req = ErasureRequest(
                request_id=req.request_id,
                data_subject_id=req.data_subject_id,
                triggered_by=req.triggered_by,
                processing_activity_id=req.processing_activity_id,
                data_categories=req.data_categories,
                phase=ErasurePhase.EXECUTE_ERASURE,
                refusal_ground_results=req.refusal_ground_results,
                per_store_status={sid: StoreErasureStatus.PENDING for sid in store_ids},
                request_received_at=req.request_received_at,
                validation_completed_at=req.validation_completed_at,
                erasure_initiated_at=datetime.now(timezone.utc).isoformat(),
                erasure_completed_at=req.erasure_completed_at,
                refusal_notice_sent_at=req.refusal_notice_sent_at,
                refused=req.refused,
                attestation_id=req.attestation_id,
            )
            self._requests[erasure_request_id] = req

            # Run erasure engine
            erasure_result = self._erasure_engine.execute_erasure(
                erasure_request_id=erasure_request_id,
                store_ids=store_ids,
                data_subject_id=req.data_subject_id,
                processing_activity_id=req.processing_activity_id,
            )

            # Check SLA
            late_alert = None
            sm = self._lifecycles[erasure_request_id]
            val_completed = sm.get_validation_completed_at()
            if val_completed:
                late_alert = sm.check_sla(val_completed)
                if late_alert:
                    now = datetime.now(timezone.utc).isoformat()
                    self._emit_violation(
                        request_id=erasure_request_id,
                        data_subject_id=req.data_subject_id,
                        violation_type="gdpr_art17_erasure_violation",
                        rule_id="art17-sla-breach",
                        detected_at=now,
                    )

            return Art17EngineResult(
                erasure_request=req,
                erasure_attestation=None,
                refusal_attestation=None,
                next_phase=ErasurePhase.EXECUTE_ERASURE,
                late_alert=late_alert,
                breach_events=[],
            )

    def update_store_status(
        self,
        erasure_request_id: str,
        store_id: str,
        new_status: StoreErasureStatus,
    ) -> Art17EngineResult:
        """
        Update a store's erasure status and produce attestation when complete.

        Parameters
        ----------
        erasure_request_id:
            The erasure request.
        store_id:
            Which store to update.
        new_status:
            New status (ERASED, FAILED, NOT_FOUND).

        Returns
        -------
        Art17EngineResult. When all stores complete, attestation is populated.
        """
        with self._lock:
            if erasure_request_id not in self._requests:
                raise ValueError(f"Erasure request '{erasure_request_id}' not found")

            req = self._requests[erasure_request_id]
            sm = self._lifecycles[erasure_request_id]

            # Update via erasure engine
            erasure_result = self._erasure_engine.update_store_status(
                erasure_request_id, store_id, new_status
            )

            # Update request per_store_status
            new_per_store = dict(req.per_store_status)
            new_per_store[store_id] = new_status

            attestation = None
            if erasure_result.is_complete:
                sm.complete_erasure(
                    per_store_status=new_per_store,
                    data_categories_erased=list(req.data_categories) if req.data_categories else [],
                    erasure_completed_at=erasure_result.erasure_completed_at,
                )
                attestation = sm.get_erasure_attestation()

                # Update request with completion info
                req = ErasureRequest(
                    request_id=req.request_id,
                    data_subject_id=req.data_subject_id,
                    triggered_by=req.triggered_by,
                    processing_activity_id=req.processing_activity_id,
                    data_categories=req.data_categories,
                    phase=ErasurePhase.EXECUTE_ERASURE,
                    refusal_ground_results=req.refusal_ground_results,
                    per_store_status=new_per_store,
                    request_received_at=req.request_received_at,
                    validation_completed_at=req.validation_completed_at,
                    erasure_initiated_at=req.erasure_initiated_at,
                    erasure_completed_at=erasure_result.erasure_completed_at,
                    refusal_notice_sent_at=req.refusal_notice_sent_at,
                    refused=False,
                    attestation_id=attestation.attestation_id if attestation else None,
                )
                self._requests[erasure_request_id] = req

            return Art17EngineResult(
                erasure_request=req,
                erasure_attestation=attestation,
                refusal_attestation=None,
                next_phase=sm.phase,
                late_alert=None,
                breach_events=[],
            )

    # ---- Accessors ----

    def get_request(self, erasure_request_id: str) -> Optional[ErasureRequest]:
        """Return the ErasureRequest by ID, or None if not found."""
        with self._lock:
            return self._requests.get(erasure_request_id)

    def list_requests(self) -> List[ErasureRequest]:
        """Return all managed ErasureRequests."""
        with self._lock:
            return list(self._requests.values())

    @property
    def instrument_id(self) -> str:
        """EVF instrument identifier."""
        return "gdpr-art17-v1"

    @property
    def instrument_version(self) -> str:
        """EVF instrument version."""
        return "1.0"
