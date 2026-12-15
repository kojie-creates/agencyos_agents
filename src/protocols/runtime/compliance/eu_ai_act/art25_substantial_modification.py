# coding: utf-8
# WQ-UNI-3114
"""
runtime/compliance/eu_ai_act/art25_substantial_modification.py -- WQ-UNI-3114-A

EU AI Act Article 25 substantial-modification engine.

Surfaces:
    - classify_change          Threshold-based classifier
    - record_gate_response     State machine for SUBSTANTIAL responses
    - mark_conformity_voided   Idempotent void ack (supersedes prior record)
    - generate_package         Regulator-readable snapshot
    - get_active_response      Read-only seam for 3114-C bridge

Design constraints (architect plan §4 / §6 / §10):
    - Pure thresholding only (no inference, no ML).
    - All state transitions deterministic and reproducible.
    - ImmutableEventLog is system of record for emitted events.
    - WQ-UNI-204: every append_event carries region and jurisdiction.
    - Thread-safe: internal state protected by threading.RLock.
    - No bridge / drift_detector / cert-state mutations (see plan §11).

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 25.
"""

from __future__ import annotations

import hashlib
import threading
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from typing import Callable, Optional, TYPE_CHECKING

from src.protocols.runtime.compliance.eu_ai_act.art25_event_types import (
    ART25_ANCHORS,
    ART25_VALID_DIMENSIONS,
    art25_change_classified,
    art25_conformity_voided,
    art25_gate_response_recorded,
    art25_reclassification_emitted,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification_schema import (
    Art25ReclassificationPackage,
    Band,
    ChangeDescriptor,
    Classification,
    EngineState,
    GateResponse,
    ReclassificationRecord,
    SubstantialModificationDecision,
    SubstantialModificationThresholds,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter, canonical_incident_emit

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


ART25_CONTROL_ID: str = "EU-AI-ACT-ART25"
ART25_RULE_ID: str = "art25-substantial-modification"


class Art25SubstantialModificationEngine:
    """
    EU AI Act Article 25 substantial-modification engine.

    See module docstring for surface summary.
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        provider_name: str,
        system_id: str,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
        thresholds: Optional[SubstantialModificationThresholds] = None,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
        now_fn: Optional[Callable[[], datetime]] = None,
    ) -> None:
        """
        Initialize the Art-25 engine.

        Args:
            event_log:      ImmutableEventLog used for event emission.
            provider_name:  Legal provider name.
            system_id:      AI system identifier.
            region:         WQ-UNI-204 region binding (default "EU").
            jurisdiction:   WQ-UNI-204 jurisdiction binding (default "EU").
            thresholds:     Optional override; defaults to
                            SubstantialModificationThresholds().
            control_writer: Optional ControlViolationWriter; None is no-op.
            incident_engine: Optional IncidentResponseEngine for canonical V110
                             incident promotion.
            now_fn:         Injectable clock (returns timezone-aware datetime).
                            Defaults to datetime.now(timezone.utc).
        """
        self._event_log = event_log
        self._provider_name = provider_name
        self._system_id = system_id
        self._region = region
        self._jurisdiction = jurisdiction
        self._thresholds = thresholds or SubstantialModificationThresholds()
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()
        self._now_fn: Callable[[], datetime] = now_fn or (
            lambda: datetime.now(timezone.utc)
        )

        self._decisions: list[SubstantialModificationDecision] = []
        self._records: list[ReclassificationRecord] = []
        self._engine_state: EngineState = EngineState.STABLE
        self._lock = threading.RLock()

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    def classify_change(
        self,
        change: ChangeDescriptor,
        trace_id: str,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> SubstantialModificationDecision:
        """
        Classify a candidate change against the Art-25 threshold scheme.

        Always emits `art25_change_classified`. Emits
        `art25_reclassification_emitted` only when the classification is
        SUBSTANTIAL.

        Raises:
            ValueError on input validation failures (empty change_id,
            severity outside [0,1], unknown dimension, ISO8601 parse failure
            on detected_at).
        """
        self._validate_change(change)

        band = _band_for_severity(change.severity, self._thresholds)
        classification = _classify((band,))
        dimension_bands = ((change.dimension, band.value),)

        decision_id = uuid.uuid4().hex
        decided_at = self._now_fn().isoformat()
        prior_cert_id = change.prior_cert_id or ""

        decision = SubstantialModificationDecision(
            decision_id=decision_id,
            change_id=change.change_id,
            classification=classification,
            dimension_bands=dimension_bands,
            severity_max=change.severity,
            prior_cert_id=prior_cert_id,
            decided_at=decided_at,
            entry_hash="",
        )
        decision = replace(decision, entry_hash=_hash_dataclass(decision))

        with self._lock:
            self._decisions.append(decision)

        # Always emit classification event
        self._emit_event(
            event_type=art25_change_classified,
            payload={
                "decision_id": decision.decision_id,
                "change_id": decision.change_id,
                "system_id": self._system_id,
                "provider_name": self._provider_name,
                "classification": decision.classification.value,
                "dimension_bands": [list(p) for p in decision.dimension_bands],
                "severity_max": decision.severity_max,
                "prior_cert_id": decision.prior_cert_id,
                "decided_at": decision.decided_at,
                "entry_hash": decision.entry_hash,
            },
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )

        # Drift-shaped reclassification event only on SUBSTANTIAL
        if classification == Classification.SUBSTANTIAL:
            anchor = ART25_ANCHORS[change.dimension]
            self._emit_event(
                event_type=art25_reclassification_emitted,
                payload={
                    "decision_id": decision.decision_id,
                    "agent_id": self._system_id,
                    "dimension": change.dimension,
                    "severity": change.severity,
                    "divergence": change.divergence,
                    "baseline": dict(change.baseline),
                    "observed": dict(change.observed),
                    "evidence_refs": list(change.evidence_refs),
                    "detected_at": change.detected_at,
                    "art25_anchor": anchor,
                },
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=sequence,
            )

        return decision

    def record_gate_response(
        self,
        decision_id: str,
        grace_window_iso: str = "",
        notify_targets: tuple[str, ...] = (),
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> ReclassificationRecord:
        """
        Record the gate response for a SUBSTANTIAL decision per plan §6
        state machine.

        Selection rules:
            SUBSTANTIAL + prior_cert_id + no grace_window  -> BLOCK   -> VOIDED
            SUBSTANTIAL + prior_cert_id + grace_window     -> RE_ASSESS
                                                            -> RE_ASSESS_PENDING
            SUBSTANTIAL + no prior_cert_id                 -> NOTIFY_ONLY
                                                            -> NOTIFIED

        Raises:
            ValueError if decision_id is unknown or the underlying
            classification is not SUBSTANTIAL.
        """
        decision = self._find_decision(decision_id)
        if decision.classification != Classification.SUBSTANTIAL:
            raise ValueError(
                f"record_gate_response requires SUBSTANTIAL classification; "
                f"decision {decision_id} is {decision.classification.value}"
            )

        if decision.prior_cert_id:
            if grace_window_iso:
                response = GateResponse.RE_ASSESS
                next_state = EngineState.RE_ASSESS_PENDING
                emit_void = True
            else:
                response = GateResponse.BLOCK
                next_state = EngineState.VOIDED
                emit_void = True
        else:
            response = GateResponse.NOTIFY_ONLY
            next_state = EngineState.NOTIFIED
            emit_void = False

        recorded_at = self._now_fn().isoformat()
        record = ReclassificationRecord(
            decision_id=decision_id,
            response=response,
            recorded_at=recorded_at,
            grace_window_iso=grace_window_iso,
            notify_targets=tuple(notify_targets),
            superseded_by=None,
            entry_hash="",
        )
        record = replace(record, entry_hash=_hash_dataclass(record))

        with self._lock:
            self._records.append(record)
            self._engine_state = next_state

        if emit_void:
            self._emit_void(
                decision=decision,
                trace_id=trace_id or f"art25-void-{decision_id[:8]}",
                turn_number=turn_number,
                sequence=sequence,
            )

        self._emit_event(
            event_type=art25_gate_response_recorded,
            payload={
                "decision_id": decision_id,
                "response": response.value,
                "recorded_at": recorded_at,
                "grace_window_iso": grace_window_iso,
                "notify_targets": list(notify_targets),
            },
            trace_id=trace_id or f"art25-gate-{decision_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return record

    def mark_conformity_voided(
        self,
        decision_id: str,
        prior_cert_id: str,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> ReclassificationRecord:
        """
        Acknowledge that the prior conformity assessment has been voided
        downstream. Idempotent: a second call supersedes the first record
        (mirrors WQ-UNI-191 supersede semantics from Art-72).

        Always emits `art25_conformity_voided`. Does not change engine state.

        Raises:
            ValueError if decision_id is unknown.
        """
        decision = self._find_decision(decision_id)

        recorded_at = self._now_fn().isoformat()
        new_record = ReclassificationRecord(
            decision_id=decision_id,
            response=GateResponse.NONE,
            recorded_at=recorded_at,
            grace_window_iso="",
            notify_targets=(),
            superseded_by=None,
            entry_hash="",
        )
        new_record = replace(new_record, entry_hash=_hash_dataclass(new_record))

        with self._lock:
            # Supersede any existing void-ack record for the same decision_id
            # whose response is GateResponse.NONE (the void-ack family).
            for i, existing in enumerate(self._records):
                if (
                    existing.decision_id == decision_id
                    and existing.response == GateResponse.NONE
                    and existing.superseded_by is None
                ):
                    self._records[i] = replace(
                        existing, superseded_by=new_record.entry_hash
                    )
            self._records.append(new_record)

        self._emit_void(
            decision=decision,
            prior_cert_id_override=prior_cert_id,
            trace_id=trace_id or f"art25-void-{decision_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return new_record

    def generate_package(
        self,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> Art25ReclassificationPackage:
        """Produce a regulator-readable snapshot."""
        with self._lock:
            decisions = tuple(self._decisions)
            active = tuple(r for r in self._records if r.superseded_by is None)
            state = self._engine_state

        return Art25ReclassificationPackage(
            package_id=uuid.uuid4().hex,
            provider_name=self._provider_name,
            system_id=self._system_id,
            decisions=decisions,
            active_records=active,
            engine_state=state,
            generated_at=self._now_fn().isoformat(),
        )

    def get_active_response(
        self, system_id: str
    ) -> tuple[EngineState, Optional[GateResponse]]:
        """
        Read-only seam consumed by 3114-C.

        Returns the engine's current (state, latest_active_gate_response).
        Latest gate response is the most recent non-superseded record whose
        response != GateResponse.NONE; returns None if no such record exists
        or system_id does not match this engine's binding.
        """
        with self._lock:
            if system_id != self._system_id:
                return (self._engine_state, None)

            latest: Optional[GateResponse] = None
            for record in reversed(self._records):
                if record.superseded_by is not None:
                    continue
                if record.response == GateResponse.NONE:
                    continue
                latest = record.response
                break
            return (self._engine_state, latest)

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _validate_change(self, change: ChangeDescriptor) -> None:
        if not change.change_id:
            raise ValueError("ChangeDescriptor.change_id must be non-empty")
        if not 0.0 <= change.severity <= 1.0:
            raise ValueError(
                f"ChangeDescriptor.severity must be in [0.0, 1.0], "
                f"got {change.severity}"
            )
        if change.dimension not in ART25_VALID_DIMENSIONS:
            raise ValueError(
                f"ChangeDescriptor.dimension {change.dimension!r} is not "
                f"one of {sorted(ART25_VALID_DIMENSIONS)}"
            )
        try:
            datetime.fromisoformat(change.detected_at)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"ChangeDescriptor.detected_at must be ISO8601 UTC, "
                f"got {change.detected_at!r}"
            ) from exc

    def _find_decision(self, decision_id: str) -> SubstantialModificationDecision:
        with self._lock:
            for d in self._decisions:
                if d.decision_id == decision_id:
                    return d
        raise ValueError(f"decision_id {decision_id!r} not found")

    def _emit_void(
        self,
        decision: SubstantialModificationDecision,
        trace_id: str,
        turn_number: int,
        sequence: int,
        prior_cert_id_override: Optional[str] = None,
    ) -> None:
        prior_cert_id = (
            prior_cert_id_override
            if prior_cert_id_override is not None
            else decision.prior_cert_id
        )
        # Anchor uses the dominant dimension (single-dimension input today)
        dim = decision.dimension_bands[0][0] if decision.dimension_bands else ""
        anchor = ART25_ANCHORS.get(dim, "Reg(EU)2024/1689 Art 25")
        voided_at = self._now_fn().isoformat()

        self._emit_event(
            event_type=art25_conformity_voided,
            payload={
                "decision_id": decision.decision_id,
                "prior_cert_id": prior_cert_id,
                "system_id": self._system_id,
                "provider_name": self._provider_name,
                "voided_at": voided_at,
                "art25_anchor": anchor,
            },
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )

        if self._control_writer is not None:
            self._emit_violation(
                decision_id=decision.decision_id,
                prior_cert_id=prior_cert_id,
                voided_at=voided_at,
            )

    def _emit_violation(
        self,
        decision_id: str,
        prior_cert_id: str,
        voided_at: str,
    ) -> None:
        """Emit ControlViolationRecord for an Art-25 conformity void."""
        try:
            from src.protocols.runtime.compliance.control_violation_writer import (
                ControlViolationRecord,
                canonical_incident_emit,
            )
        except ImportError:
            return

        record = ControlViolationRecord(
            control_id=ART25_CONTROL_ID,
            rule_id=ART25_RULE_ID,
            actor_id=self._system_id,
            violation_type="art25_substantial_modification",
            detected_at=voided_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns EU AI Act Art 25 "
                "substantial-modification engine implementation; violation "
                "fires when a substantial modification voids a prior "
                "conformity assessment."
            ),
        )
        trace_id = f"art25-violation-{decision_id[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def _emit_event(
        self,
        event_type: str,
        payload: dict,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> None:
        enriched = {
            "event_family": "art25_substantial_modification",
            "system_id": self._system_id,
            "provider_name": self._provider_name,
        }
        enriched.update(payload)

        self._event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=enriched,
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id=self._system_id,
        )


# ---------------------------------------------------------------------------
# Module-level helpers (pure thresholding — no state, no I/O)
# ---------------------------------------------------------------------------

def _band_for_severity(
    severity: float,
    thresholds: SubstantialModificationThresholds,
) -> Band:
    """
    Map a numeric severity to a Band.

    severity <  low_max   -> LOW
    low_max <= s < high_min -> MEDIUM
    severity >= high_min  -> HIGH
    """
    if severity < thresholds.low_max:
        return Band.LOW
    if severity >= thresholds.high_min:
        return Band.HIGH
    return Band.MEDIUM


def _classify(bands: tuple[Band, ...]) -> Classification:
    """
    Apply plan §4 decision rule to a tuple of per-dimension bands.

        any HIGH                  -> SUBSTANTIAL
        >= 2 MEDIUM               -> SUBSTANTIAL
        exactly 1 MEDIUM, no HIGH -> BORDERLINE
        all LOW                   -> NOT_SUBSTANTIAL
    """
    high = sum(1 for b in bands if b == Band.HIGH)
    medium = sum(1 for b in bands if b == Band.MEDIUM)
    if high >= 1:
        return Classification.SUBSTANTIAL
    if medium >= 2:
        return Classification.SUBSTANTIAL
    if medium == 1:
        return Classification.BORDERLINE
    return Classification.NOT_SUBSTANTIAL


def _hash_dataclass(obj: object) -> str:
    """SHA-256 hex of str(obj) for tamper-evidence (Art-72 precedent)."""
    return hashlib.sha256(str(obj).encode("utf-8")).hexdigest()
