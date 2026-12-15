"""
GDPR Art 5 Principles Engine — WQ-UNI-365.

Top-level orchestration of the Art 5 enforcement pipeline:
  1. Run all 7 principle validators against a ProcessingActivity
  2. Aggregate results into an Art5Attestation
  3. Persist attestation to the attestation store
  4. Return the attestation and any breach events

EVFSubmissionEngine-compatible:
  - Implements the same submit-and-validate pipeline as EVFSubmissionEngine
  - Accepts EVF field data as a dict and validates against Art5PrinciplesSchema
  - Used by downstream Article engines (Art 22, Art 25) via the EVF pipeline

Usage:
  engine = Art5PrinciplesEngine()
  result = engine.run_assessment(
      processing_activity={"lawful_basis": "consent", ...},
      submission_id="optional-submission-id",
  )
  # result.attestation, result.breach_events

Regulatory basis:
  - GDPR Art 5 — principles relating to processing of personal data
  - GDPR Art 5(2) — accountability: controller must be able to demonstrate compliance
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import List, Optional

# WQ-UNI-421: Import control violation writer
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

from src.protocols.runtime.compliance.gdpr.art5.schema import (
    Art5Attestation,
    PrincipleResult,
)
from src.protocols.runtime.compliance.gdpr.art5.validators import (
    LawfulnessValidator,
    PurposeLimitationValidator,
    DataMinimisationValidator,
    StorageLimitationValidator,
    AccuracyValidator,
    IntegrityValidator,
    AccountabilityValidator,
)
from src.protocols.runtime.compliance.gdpr.art5.aggregator import Art5PrinciplesAggregator


# ---------------------------------------------------------------------------
# Validators list (ordered as per Art 5(1)(a)–(f) + Art 5(2))
# ---------------------------------------------------------------------------

_ALL_VALIDATORS = [
    LawfulnessValidator(),
    PurposeLimitationValidator(),
    DataMinimisationValidator(),
    StorageLimitationValidator(),
    AccuracyValidator(),
    IntegrityValidator(),
    AccountabilityValidator(),
]

_logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Engine result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art5AssessmentResult:
    """
    Outcome of a full Art 5 principles assessment run.

    attestation:    The Art5Attestation produced by the aggregator.
    breach_events:  Flat list of all breach events from all validators.
                   Art 17 engines subscribe to StorageLimitationBreach
                   events from this list.
    """
    attestation: Art5Attestation
    breach_events: list


# ---------------------------------------------------------------------------
# Art5PrinciplesEngine
# ---------------------------------------------------------------------------

class Art5PrinciplesEngine:
    """
    GDPR Art 5 Principles enforcement engine.

    Orchestrates the full assessment pipeline:
      validate -> aggregate -> persist -> return

    Thread-safe: all internal state is stored in instance-local collections.
    """

    def __init__(
        self,
        attestation_store_path: str | None = None,
        persist: bool = True,
        window_days: int = 365,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialise the Art 5 engine.

        Parameters
        ----------
        attestation_store_path:
            Path to the attestation store directory. If provided, attestations
            are written as JSON files to this directory. If None, persistence
            is skipped (useful for purely in-memory assessment).
        persist:
            If True (default), persist attestations to store_path when produced.
            If False, skip persistence even when store_path is configured.
        window_days:
            Number of days the attestation validity window spans. Defaults to 365.
        control_writer:
            Optional ControlViolationWriter for emitting UCL control violations.
        incident_engine:
            Optional IncidentResponseEngine for canonical V110 incident promotion.
        """
        self._attestation_store_path = attestation_store_path
        self._persist = persist
        self._window_days = window_days
        self._aggregator = Art5PrinciplesAggregator(window_days=window_days)
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        processing_activity_id: str,
        breach_events: list,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for each Art 5 principle breach."""
        if not self._control_writer:
            return
        for event in breach_events:
            rule_id = getattr(event, "principle_id", getattr(event, "event_type", "unknown"))
            record = ControlViolationRecord(
                control_id="UCL-031",
                rule_id=rule_id,
                actor_id=processing_activity_id,
                violation_type="gdpr_art5_principles_violation",
                detected_at=detected_at,
                blocked=False,
                consequence_owner="Engineering",
                accountable_role="Architect",
                ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Art 5 engine emission",
            )
            trace_id = f"art5-violation-{uuid.uuid4().hex[:8]}"
            self._control_writer.write(
                violation=record,
                trace_id=trace_id,
                turn_number=1,
                sequence=1,
            )
            if self._incident_engine:
                canonical_incident_emit(violation=record, engine=self._incident_engine)

    def run_assessment(
        self,
        processing_activity: dict,
        submission_id: str | None = None,
    ) -> Art5AssessmentResult:
        """
        Run a full Art 5 principles assessment against a processing activity.

        Parameters
        ----------
        processing_activity:
            Dict of processing activity attributes. Must include at minimum
            the fields expected by each validator.
        submission_id:
            Optional stable identifier for this assessment run. Included in
            the attestation metadata for traceability.

        Returns
        -------
        Art5AssessmentResult
            Contains the Art5Attestation and a flat list of all breach events.
        """
        # Step 1: Run all 7 validators
        principle_results: dict[str, PrincipleResult] = {}
        all_breach_events: list = []

        for validator in _ALL_VALIDATORS:
            result = validator.validate(processing_activity)
            principle_results[validator.principle_id] = result
            all_breach_events.extend(result.breach_events)

        # Step 2: Emit control violations for any principle breaches
        processing_activity_id = processing_activity.get(
            "processing_activity_id",
            submission_id or "unknown",
        )
        if all_breach_events:
            detected_at = datetime.now(timezone.utc).isoformat()
            self._emit_violation(processing_activity_id, all_breach_events, detected_at)

        # Step 3: Aggregate into attestation
        attestation = self._aggregator.aggregate(
            processing_activity_id=processing_activity_id,
            principle_results=principle_results,
        )

        # Step 4: Persist if configured
        if self._persist and self._attestation_store_path is not None:
            self._persist_attestation(attestation)

        return Art5AssessmentResult(
            attestation=attestation,
            breach_events=all_breach_events,
        )

    def _persist_attestation(self, attestation: Art5Attestation) -> None:
        """
        Persist an Art5Attestation to the configured store path.

        Filename pattern:
          attestation_{control_id}_{processing_activity_id}_{date}.json

        The filename encodes both the control_id and system_id for
        ATTESTATION_EXISTS condition lookup.
        """
        if self._attestation_store_path is None:
            return

        # Derive window end date for filename
        window_dt = None
        try:
            window_dt = datetime.fromisoformat(attestation.window_end)
        except Exception:
            pass

        date_suffix = window_dt.strftime("%Y%m%d") if window_dt else "unknown"

        filename = (
            f"attestation_{attestation.control_id}_"
            f"{attestation.processing_activity_id}_{date_suffix}.json"
        )
        filepath = os.path.join(self._attestation_store_path, filename)

        try:
            os.makedirs(self._attestation_store_path, exist_ok=True)
            with open(filepath, "w", encoding="utf-8") as fh:
                json.dump(attestation.to_dict(), fh, indent=2, default=str)
        except OSError as e:
            _logger.warning(
                "Failed to persist Art5Attestation to %s: %s",
                filepath, e,
            )

    def get_validators(self) -> list:
        """Return the list of all 7 principle validators (copy)."""
        return list(_ALL_VALIDATORS)

    @property
    def instrument_id(self) -> str:
        """EVF instrument identifier for this engine."""
        return "gdpr-art5-v1"

    @property
    def instrument_version(self) -> str:
        """EVF instrument version."""
        return "1.0"