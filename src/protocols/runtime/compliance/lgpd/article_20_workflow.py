# coding: utf-8
"""
WQ-UNI-409 — LGPD Article 20: Right to Explanation.

Implements LGPD Article 20 data subject right to explanation — when a data
subject requests an explanation of how their personal data was processed and
the system denies or fails to provide the explanation.

Article 20 requires that data subjects receive clear and adequate information
about how their data is being processed when requested.

Control: UCL-019
Violation type: lgpd_art20_explanation_violation
Trigger: when explanation request is denied or not fulfilled
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

# Import control violation writer — same guard as art13_transparency.py
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class Article20ExplanationError(ValueError):
    """
    Raised when an explanation request cannot be fulfilled or validation fails.
    """


# ---------------------------------------------------------------------------
# Request / Response dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Article20ExplanationRequest:
    """
    Immutable LGPD Art. 20 explanation request record.

    Fields:
        request_id        — Unique identifier; UUID4 string
        data_subject_id  — Identifier of the data subject making the request
        system_id        — AI/system that processed the data
        request_payload  — Request-specific details from the data subject
        trace_id         — Runtime trace identifier for audit binding
        submitted_at     — ISO8601 UTC when the request was submitted
    """
    request_id: str
    data_subject_id: str
    system_id: str
    request_payload: Dict[str, Any]
    trace_id: str
    submitted_at: str

    def to_dict(self) -> dict:
        return {
            "request_id": self.request_id,
            "data_subject_id": self.data_subject_id,
            "system_id": self.system_id,
            "request_payload": dict(self.request_payload),
            "trace_id": self.trace_id,
            "submitted_at": self.submitted_at,
        }


@dataclass(frozen=True)
class Article20ExplanationResponse:
    """
    Immutable LGPD Art. 20 explanation response record.

    Fields:
        request_id        — Reference to the original request
        data_subject_id  — Data subject who received (or was denied) the explanation
        system_id        — AI/system the explanation pertains to
        explanation      — The explanation content; None if denied
        provided         — True if explanation was provided; False if denied
        denied_reason    — Reason for denial; None if explanation was provided
        trace_id         — Runtime trace identifier for audit binding
        responded_at     — ISO8601 UTC when response was generated
    """
    request_id: str
    data_subject_id: str
    system_id: str
    explanation: Optional[str]
    provided: bool
    denied_reason: Optional[str]
    trace_id: str
    responded_at: str

    def to_dict(self) -> dict:
        return {
            "request_id": self.request_id,
            "data_subject_id": self.data_subject_id,
            "system_id": self.system_id,
            "explanation": self.explanation,
            "provided": self.provided,
            "denied_reason": self.denied_reason,
            "trace_id": self.trace_id,
            "responded_at": self.responded_at,
        }


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class Article20ExplanationEngine:
    """
    LGPD Art. 20 Right to Explanation engine.

    Responsibilities:
      - request_explanation(): Process an explanation request and return
        a response. Emits a control violation when explanation is denied
        or cannot be provided.

    Thread-safe. All state is held in the instance; no external persistence.

    Control traceability:
      - control_id: UCL-019
      - violation_type: lgpd_art20_explanation_violation
      - rule_id: lgpd-art20-explanation-denied
    """

    CONTROL_ID = "UCL-019"
    VIOLATION_TYPE = "lgpd_art20_explanation_violation"
    RULE_ID = "lgpd-art20-explanation-denied"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._control_writer = control_writer
        self._incident_engine: Optional["IncidentResponseEngine"] = IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None

    def _emit_violation(
        self,
        request_id: str,
        system_id: str,
        reason: str,
        detected_at: str,
    ) -> None:
        """
        Emit a ControlViolationRecord when explanation is denied.

        Args:
            request_id   — The request that was denied
            system_id    — System the explanation was requested for
            reason       — Human-readable denial reason
            detected_at  — ISO8601 UTC timestamp
        """
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id=self.RULE_ID,
            actor_id=system_id,
            violation_type=self.VIOLATION_TYPE,
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="WQ-UNI-409: LGPD Art. 20 explanation denial — Engineering owns downstream remediation",
        )
        trace_id = f"art20-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def request_explanation(
        self,
        request_id: str,
        data_subject_id: str,
        system_id: str,
        request_payload: Dict[str, Any],
        trace_id: str,
        explanation: Optional[str] = None,
    ) -> Article20ExplanationResponse:
        """
        Process an LGPD Art. 20 explanation request.

        If explanation is provided (non-None), the compliant path is taken and
        no violation is emitted.

        If explanation is None (denied or not available), the violation path
        is taken and a control violation is emitted.

        Args:
            request_id       — Unique identifier for this request
            data_subject_id  — Data subject requesting the explanation
            system_id        — System that processed the data
            request_payload  — Details of what the data subject asked for
            trace_id         — Runtime trace identifier
            explanation      — The explanation content; None means denied

        Returns:
            Article20ExplanationResponse
        """
        with self._lock:
            submitted_at = datetime.now(timezone.utc).isoformat()
            responded_at = submitted_at

            if explanation is not None:
                # Compliant path — explanation provided, no violation
                return Article20ExplanationResponse(
                    request_id=request_id,
                    data_subject_id=data_subject_id,
                    system_id=system_id,
                    explanation=explanation,
                    provided=True,
                    denied_reason=None,
                    trace_id=trace_id,
                    responded_at=responded_at,
                )
            else:
                # Violation path — explanation denied
                reason = "explanation not available or request denied"
                self._emit_violation(request_id, system_id, reason, responded_at)

                return Article20ExplanationResponse(
                    request_id=request_id,
                    data_subject_id=data_subject_id,
                    system_id=system_id,
                    explanation=None,
                    provided=False,
                    denied_reason=reason,
                    trace_id=trace_id,
                    responded_at=responded_at,
                )
