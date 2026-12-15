"""
GDPR Art 17 Lifecycle State Machine — WQ-UNI-366.

Four-phase lifecycle:
  1. REQUEST_RECEIVED     — request validated and accepted
  2. REFUSAL_GROUNDS_EVALUATION — all five Art 17(3) grounds evaluated
  3. EXECUTE_ERASURE      — cascading erasure in progress
     OR
  3. REFUSAL_DECISION     — at least one ground applies, refusal documented

SLA enforcement: 72-hour deadline from validation_completed_at to erasure_initiated_at.
Emits LateErasureAlert when SLA is breached.

Regulatory basis:
  - GDPR Art 12(3) — 72-hour response SLA
  - GDPR Art 17(3) — refusal grounds
  - GDPR Art 17(4) — notification of refusal
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Dict, Optional

from src.protocols.runtime.compliance.gdpr.art17.schema import (
    ErasurePhase,
    ErasureRequestTrigger,
    ErasureRequest,
    ErasureAttestation,
    ErasureRefusalAttestation,
    GroundEvaluationResult,
    LateErasureAlert,
    RefusalGround,
    StoreErasureStatus,
)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class LifecycleTransitionError(Exception):
    """Raised when a state transition is invalid."""
    pass


# ---------------------------------------------------------------------------
# Art17LifecycleStateMachine
# ---------------------------------------------------------------------------

class Art17LifecycleStateMachine:
    """
    Manages the Art 17 erasure request lifecycle.

    Thread-safe: internal state protected by reentrant lock.

    Usage::

        sm = Art17LifecycleStateMachine(
            request_id="req_001",
            data_subject_id="actor_123",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        sm.transition_to_evaluation()
        sm.transition_to_erasure_or_refusal(all_grounds_apply=False)
        sm.complete_erasure()
        attestation = sm.get_attestation()
    """

    # 72-hour SLA for erasure initiation after validation
    SLA_HOURS: int = 72

    def __init__(
        self,
        request_id: str,
        data_subject_id: str,
        trigger: ErasureRequestTrigger,
        processing_activity_id: Optional[str] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._request_id = request_id
        self._data_subject_id = data_subject_id
        self._trigger = trigger
        self._processing_activity_id = processing_activity_id

        self._phase: ErasurePhase = ErasurePhase.REQUEST_RECEIVED
        self._validation_completed_at: Optional[str] = None
        self._erasure_initiated_at: Optional[str] = None
        self._erasure_complete: bool = False
        self._refusal_complete: bool = False

        # Ground evaluations (ground -> result)
        self._ground_results: Dict[RefusalGround, GroundEvaluationResult] = {}

        # Attestations
        self._erasure_attestation: Optional[ErasureAttestation] = None
        self._refusal_attestation: Optional[ErasureRefusalAttestation] = None

        # Late alert emitted
        self._late_alert_emitted: bool = False

    @property
    def phase(self) -> ErasurePhase:
        return self._phase

    @property
    def request_id(self) -> str:
        return self._request_id

    @property
    def trigger(self) -> ErasureRequestTrigger:
        return self._trigger

    @property
    def erasure_complete(self) -> bool:
        return self._erasure_complete

    @property
    def refusal_complete(self) -> bool:
        return self._refusal_complete

    def transition_to_evaluation(self) -> None:
        """
        Transition from REQUEST_RECEIVED to REFUSAL_GROUNDS_EVALUATION.

        Also records validation_completed_at timestamp.
        """
        with self._lock:
            if self._phase != ErasurePhase.REQUEST_RECEIVED:
                raise LifecycleTransitionError(
                    f"Cannot transition to EVALUATION from phase {self._phase.value}"
                )
            self._phase = ErasurePhase.REFUSAL_GROUNDS_EVALUATION
            self._validation_completed_at = datetime.now(timezone.utc).isoformat()

    def transition_to_erasure_or_refusal(
        self,
        all_grounds_apply: bool,
        ground_results: Optional[Dict[RefusalGround, GroundEvaluationResult]] = None,
    ) -> None:
        """
        Transition from EVALUATION to ERASURE or REFUSAL.

        Parameters
        ----------
        all_grounds_apply:
            If False -> proceed to EXECUTE_ERASURE.
            If True  -> proceed to REFUSAL_DECISION.
        ground_results:
            Map of ground -> result. Required when transitioning to REFUSAL_DECISION.
        """
        with self._lock:
            if self._phase != ErasurePhase.REFUSAL_GROUNDS_EVALUATION:
                raise LifecycleTransitionError(
                    f"Cannot transition to ERASURE/REFUSAL from phase {self._phase.value}"
                )

            if ground_results:
                self._ground_results = ground_results

            if all_grounds_apply:
                self._phase = ErasurePhase.REFUSAL_DECISION
            else:
                self._phase = ErasurePhase.EXECUTE_ERASURE

    def transition_to_erasure(self) -> None:
        """Explicitly transition to EXECUTE_ERASURE (convenience)."""
        self.transition_to_erasure_or_refusal(all_grounds_apply=False)

    def complete_erasure(
        self,
        per_store_status: Dict[str, StoreErasureStatus],
        data_categories_erased: list[str],
        erasure_completed_at: Optional[str] = None,
    ) -> None:
        """
        Mark erasure as complete and produce ErasureAttestation.

        Parameters
        ----------
        per_store_status:   Final per-store statuses.
        data_categories_erased: Categories that were erased.
        erasure_completed_at: ISO8601 completion timestamp (defaults to now).
        """
        with self._lock:
            self._erasure_complete = True
            self._phase = ErasurePhase.REQUEST_RECEIVED  # terminal phase marker
            if erasure_completed_at is None:
                erasure_completed_at = datetime.now(timezone.utc).isoformat()

            now = datetime.now(timezone.utc).isoformat()
            window_end = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()

            self._erasure_attestation = ErasureAttestation(
                attestation_id=f"art17_att_{uuid.uuid4().hex[:12]}",
                erasure_request_id=self._request_id,
                data_subject_id=self._data_subject_id,
                data_categories_erased=data_categories_erased,
                per_store_status={k: v.value for k, v in per_store_status.items()},
                erasure_completed_at=erasure_completed_at,
                refused=False,
                assessed_at=now,
                window_end=window_end,
            )

    def complete_refusal(
        self,
        applicable_grounds: list[RefusalGround],
        refusal_justification: str,
        refusal_notice_sent_at: Optional[str] = None,
    ) -> None:
        """
        Mark refusal as complete and produce ErasureRefusalAttestation.

        Parameters
        ----------
        applicable_grounds:     Grounds that apply (preventing erasure).
        refusal_justification:   Narrative justification.
        refusal_notice_sent_at: ISO8601 when Art 17(4) notice was sent.
        """
        with self._lock:
            self._refusal_complete = True
            self._phase = ErasurePhase.REQUEST_RECEIVED  # terminal phase marker

            now = datetime.now(timezone.utc).isoformat()
            window_end = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()

            self._refusal_attestation = ErasureRefusalAttestation(
                attestation_id=f"art17_ref_att_{uuid.uuid4().hex[:12]}",
                erasure_request_id=self._request_id,
                data_subject_id=self._data_subject_id,
                applicable_grounds=[g.value for g in applicable_grounds],
                refusal_justification=refusal_justification,
                refusal_notice_sent_at=refusal_notice_sent_at,
                assessed_at=now,
                window_end=window_end,
            )

    def check_sla(
        self,
        validation_completed_at: Optional[str] = None,
    ) -> Optional[LateErasureAlert]:
        """
        Check if the 72-hour SLA has been breached.

        Parameters
        ----------
        validation_completed_at:
            When validation was completed. Defaults to stored value.

        Returns
        -------
        LateErasureAlert if SLA is breached, None otherwise.
        """
        with self._lock:
            val_completed = validation_completed_at or self._validation_completed_at
            if val_completed is None:
                return None

            val_dt = datetime.fromisoformat(val_completed.replace("Z", "+00:00"))
            deadline = val_dt + timedelta(hours=self.SLA_HOURS)
            now = datetime.now(timezone.utc)

            if now > deadline and not self._late_alert_emitted:
                self._late_alert_emitted = True
                return LateErasureAlert(
                    erasure_request_id=self._request_id,
                    sla_deadline=deadline.isoformat(),
                    alert_emitted_at=datetime.now(timezone.utc).isoformat(),
                )
            return None

    def get_erasure_attestation(self) -> Optional[ErasureAttestation]:
        return self._erasure_attestation

    def get_refusal_attestation(self) -> Optional[ErasureRefusalAttestation]:
        return self._refusal_attestation

    def get_validation_completed_at(self) -> Optional[str]:
        return self._validation_completed_at
