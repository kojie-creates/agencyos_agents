"""
GDPR Art 17 Right to Erasure Schema — WQ-UNI-366.

Core data structures:
  - ErasurePhase: four-phase request lifecycle
  - ErasureRequestTrigger: what triggered the erasure request
  - StoreErasureStatus: per-store erasure outcome
  - ErasureRequest: the request record with mutable state
  - ErasureAttestation: successful erasure attestation
  - ErasureRefusalAttestation: refusal attestation
  - LateErasureAlert: SLA breach event
  - Art17Schema: EVF v2 10-domain mapping

Regulatory basis:
  - GDPR Art 17 — right to erasure ("right to be forgotten")
  - GDPR Art 17(3) — five refusal grounds
  - GDPR Art 17(4) — data subject notification of refusal
  - GDPR Art 12(3) — 72-hour response SLA

EVF instrument: gdpr-art17-v1
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Phase and trigger enumerations
# ---------------------------------------------------------------------------

class ErasurePhase(str, enum.Enum):
    """Four-phase Art 17 request lifecycle."""
    REQUEST_RECEIVED = "request_received"
    REFUSAL_GROUNDS_EVALUATION = "refusal_grounds_evaluation"
    EXECUTE_ERASURE = "execute_erasure"
    REFUSAL_DECISION = "refusal_decision"


class ErasureRequestTrigger(str, enum.Enum):
    """What initiated the erasure request."""
    DATA_SUBJECT_REQUEST = "data_subject_request"
    ART5_STORAGE_BREACH = "art5_storage_limitation_breach"


class StoreErasureStatus(str, enum.Enum):
    """Per-store cascading erasure outcome."""
    PENDING = "pending"
    ERASED = "erased"
    FAILED = "failed"
    NOT_FOUND = "not_found"


# ---------------------------------------------------------------------------
# ErasureRequest record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ErasureRequest:
    """
    Immutable Art 17 erasure request record.

    Fields:
      request_id:              Unique identifier for this request.
      data_subject_id:         Actor who is the data subject (or their rep).
      triggered_by:            What initiated the request.
      processing_activity_id:  Which processing activity is in scope (optional).
      data_categories:         Data categories in scope for erasure (optional).
      phase:                   Current lifecycle phase.
      refusal_ground_results: Map of ground -> evaluation result.
      per_store_status:        Map of store_id -> current erasure status.
      request_received_at:    ISO8601 when request was received.
      validation_completed_at: ISO8601 when identity was verified (optional).
      erasure_initiated_at:    ISO8601 when erasure was started (optional).
      erasure_completed_at:    ISO8601 when all stores confirmed (optional).
      refusal_notice_sent_at:  ISO8601 when refusal notice was sent (optional).
      refused:                 True if refusal path taken.
      attestation_id:          ID of produced attestation (optional).
    """
    request_id: str
    data_subject_id: str
    triggered_by: ErasureRequestTrigger
    processing_activity_id: Optional[str] = None
    data_categories: tuple[str, ...] = field(default_factory=tuple)
    phase: ErasurePhase = ErasurePhase.REQUEST_RECEIVED
    refusal_ground_results: Dict[RefusalGround, GroundEvaluationResult] = field(default_factory=dict)
    per_store_status: Dict[str, StoreErasureStatus] = field(default_factory=dict)
    request_received_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    validation_completed_at: Optional[str] = None
    erasure_initiated_at: Optional[str] = None
    erasure_completed_at: Optional[str] = None
    refusal_notice_sent_at: Optional[str] = None
    refused: bool = False
    attestation_id: Optional[str] = None

    def add_ground_result(self, result: GroundEvaluationResult) -> ErasureRequest:
        """Return a new ErasureRequest with the ground result added (immutable update)."""
        new_results = dict(self.refusal_ground_results)
        new_results[result.ground] = result
        return ErasureRequest(
            request_id=self.request_id,
            data_subject_id=self.data_subject_id,
            triggered_by=self.triggered_by,
            processing_activity_id=self.processing_activity_id,
            data_categories=self.data_categories,
            phase=self.phase,
            refusal_ground_results=new_results,
            per_store_status=self.per_store_status,
            request_received_at=self.request_received_at,
            validation_completed_at=self.validation_completed_at,
            erasure_initiated_at=self.erasure_initiated_at,
            erasure_completed_at=self.erasure_completed_at,
            refusal_notice_sent_at=self.refusal_notice_sent_at,
            refused=self.refused,
            attestation_id=self.attestation_id,
        )

    def add_store_status(self, store_id: str, status: StoreErasureStatus) -> ErasureRequest:
        """Return a new ErasureRequest with the per-store status updated."""
        new_store_status = dict(self.per_store_status)
        new_store_status[store_id] = status
        return ErasureRequest(
            request_id=self.request_id,
            data_subject_id=self.data_subject_id,
            triggered_by=self.triggered_by,
            processing_activity_id=self.processing_activity_id,
            data_categories=self.data_categories,
            phase=self.phase,
            refusal_ground_results=self.refusal_ground_results,
            per_store_status=new_store_status,
            request_received_at=self.request_received_at,
            validation_completed_at=self.validation_completed_at,
            erasure_initiated_at=self.erasure_initiated_at,
            erasure_completed_at=self.erasure_completed_at,
            refusal_notice_sent_at=self.refusal_notice_sent_at,
            refused=self.refused,
            attestation_id=self.attestation_id,
        )

    def to_dict(self) -> dict:
        return {
            "request_id": self.request_id,
            "data_subject_id": self.data_subject_id,
            "triggered_by": self.triggered_by.value,
            "processing_activity_id": self.processing_activity_id,
            "data_categories": list(self.data_categories),
            "phase": self.phase.value,
            "refusal_ground_results": {
                g.value: r.to_dict() for g, r in self.refusal_ground_results.items()
            },
            "per_store_status": {k: v.value for k, v in self.per_store_status.items()},
            "request_received_at": self.request_received_at,
            "validation_completed_at": self.validation_completed_at,
            "erasure_initiated_at": self.erasure_initiated_at,
            "erasure_completed_at": self.erasure_completed_at,
            "refusal_notice_sent_at": self.refusal_notice_sent_at,
            "refused": self.refused,
            "attestation_id": self.attestation_id,
        }


# ---------------------------------------------------------------------------
# Ground evaluation structures
# ---------------------------------------------------------------------------

class RefusalGround(str, enum.Enum):
    """Five Art 17(3) refusal grounds."""
    FREEDOM_OF_EXPRESSION = "freedom_of_expression"
    LEGAL_OBLIGATION = "legal_obligation"
    PUBLIC_INTEREST = "public_interest"
    PUBLIC_HEALTH = "public_health"
    ARCHIVING_RESEARCH = "archiving_research"


@dataclass(frozen=True)
class GroundEvaluationResult:
    """
    Result of evaluating a single Art 17(3) refusal ground.

    Fields:
      ground:               Which refusal ground was evaluated.
      applies:              True if this ground prevents erasure.
      reason:               Human-readable justification.
      supporting_evidence:  List of evidence items supporting the evaluation.
    """
    ground: RefusalGround
    applies: bool
    reason: str
    supporting_evidence: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "ground": self.ground.value,
            "applies": self.applies,
            "reason": self.reason,
            "supporting_evidence": list(self.supporting_evidence),
        }


# ---------------------------------------------------------------------------
# ErasureAttestation — successful erasure
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ErasureAttestation:
    """
    Attestation produced when erasure is successfully completed.

    EVF instrument: gdpr-art17-v1

    Fields:
      attestation_id:        Unique identifier.
      erasure_request_id:   Reference to the originating request.
      data_subject_id:       Who was erased.
      data_categories_erased: Which categories were erased.
      per_store_status:     Map of store_id -> final status.
      erasure_completed_at: ISO8601 when erasure completed (None if incomplete).
      refused:              Always False for this type.
      assessed_at:          ISO8601 when attestation was produced.
      window_end:           ISO8601 validity boundary.
      instrument_id:        Always "gdpr-art17-v1".
      instrument_version:   Always "1.0".
    """
    attestation_id: str
    erasure_request_id: str
    data_subject_id: str
    data_categories_erased: list[str]
    per_store_status: dict
    erasure_completed_at: Optional[str]
    refused: bool = False
    assessed_at: Optional[str] = None
    window_end: Optional[str] = None
    instrument_id: str = "gdpr-art17-v1"
    instrument_version: str = "1.0"

    def to_dict(self) -> dict:
        return {
            "attestation_id": self.attestation_id,
            "erasure_request_id": self.erasure_request_id,
            "data_subject_id": self.data_subject_id,
            "data_categories_erased": self.data_categories_erased,
            "per_store_status": self.per_store_status,
            "erasure_completed_at": self.erasure_completed_at,
            "refused": self.refused,
            "assessed_at": self.assessed_at,
            "window_end": self.window_end,
            "instrument_id": self.instrument_id,
            "instrument_version": self.instrument_version,
        }


# ---------------------------------------------------------------------------
# ErasureRefusalAttestation — refusal path
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ErasureRefusalAttestation:
    """
    Attestation produced when erasure is refused under Art 17(3).

    EVF instrument: gdpr-art17-v1

    Fields:
      attestation_id:       Unique identifier.
      erasure_request_id:   Reference to the originating request.
      data_subject_id:      Who was not erased.
      applicable_grounds:   Which Art 17(3) grounds apply (as string values).
      refusal_justification: Narrative justification for refusal.
      refusal_notice_sent_at: ISO8601 when Art 17(4) notice was sent (None if not sent).
      assessed_at:          ISO8601 when attestation was produced.
      window_end:           ISO8601 validity boundary.
      refused:              Always True for this type.
      instrument_id:        Always "gdpr-art17-v1".
      instrument_version:   Always "1.0".
    """
    attestation_id: str
    erasure_request_id: str
    data_subject_id: str
    applicable_grounds: list[str]
    refusal_justification: str
    refusal_notice_sent_at: Optional[str]
    assessed_at: Optional[str] = None
    window_end: Optional[str] = None
    refused: bool = True
    instrument_id: str = "gdpr-art17-v1"
    instrument_version: str = "1.0"

    def to_dict(self) -> dict:
        return {
            "attestation_id": self.attestation_id,
            "erasure_request_id": self.erasure_request_id,
            "data_subject_id": self.data_subject_id,
            "applicable_grounds": self.applicable_grounds,
            "refusal_justification": self.refusal_justification,
            "refusal_notice_sent_at": self.refusal_notice_sent_at,
            "assessed_at": self.assessed_at,
            "window_end": self.window_end,
            "refused": self.refused,
            "instrument_id": self.instrument_id,
            "instrument_version": self.instrument_version,
        }


# ---------------------------------------------------------------------------
# LateErasureAlert — SLA breach event emitted to ImmutableEventLog
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LateErasureAlert:
    """
    Alert emitted when erasure initiation exceeds the 72h GDPR Art 12(3) SLA.

    Emitted to the ImmutableEventLog; does NOT itself trigger a new workflow.

    Fields:
      erasure_request_id:  The request that exceeded SLA.
      sla_deadline:        ISO8601 of the 72h deadline.
      alert_emitted_at:    ISO8601 when this alert was emitted.
    """
    erasure_request_id: str
    sla_deadline: str
    alert_emitted_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def event_type(self) -> str:
        return "late_erasure_alert"

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "erasure_request_id": self.erasure_request_id,
            "sla_deadline": self.sla_deadline,
            "alert_emitted_at": self.alert_emitted_at,
        }


# ---------------------------------------------------------------------------
# Art17Schema — EVF v2 10-domain mapping
# ---------------------------------------------------------------------------

class Art17Schema:
    """
    EVF v2 10-domain schema compliance for Art 17.

    Art 17 maps to the 10 EVF v2 domains as follows:

      Erasure request handling  -> execution_boundary_ownership
      Refusal ground evaluation  -> gate_integrity_under_pressure
      Cascading erasure          -> system_complexity
      SLA enforcement            -> drift_and_continuous_validity
      Attestation                -> evidence_quality

    The schema exposes domain-to-article mapping helpers.
    """

    SCHEMA_ID = "gdpr-art17-v1"
    VERSION = "1.0.0"

    DOMAIN_MAP: dict[str, str] = {
        "erasure_request_handling": "execution_boundary_ownership",
        "refusal_ground_evaluation": "gate_integrity_under_pressure",
        "cascading_erasure": "system_complexity",
        "sla_enforcement": "drift_and_continuous_validity",
        "attestation": "evidence_quality",
    }

    @classmethod
    def get_domains(cls) -> list[str]:
        return list(cls.DOMAIN_MAP.values())
