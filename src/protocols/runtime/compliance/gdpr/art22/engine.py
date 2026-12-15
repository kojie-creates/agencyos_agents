"""
GDPR Art 22 Engine — WQ-UNI-367.

Top-level orchestration of the Art 22 enforcement pipeline:
  1. Run scope determination
  2. Evaluate exceptions
  3. Produce gate verdict
  4. Persist Art22Attestation to store
  5. Return Art22AssessmentResult

Usage:
  engine = Art22Engine(attestation_store_path="/path/to/store")
  result = engine.run_assessment(
      decision_id="dec_001",
      processing_activity_id="pa_001",
      decision_type="credit_scoring",
      profiling_used=True,
      effect_type="legal",
      scale="individual",
      data_category="financial_data",
  )

Regulatory basis: GDPR Art 22(1)-(3)
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Optional

# WQ-UNI-424: Import control violation writer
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

from src.protocols.runtime.compliance.gdpr.art22.schema import (
    Art22Attestation,
    GateVerdict,
    ExceptionType,
)
from src.protocols.runtime.compliance.gdpr.art22.gate import Art22Gate, GateVerdictResult
from src.protocols.runtime.compliance.gdpr.art22.human_review import HumanReviewSubmission


_logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Assessment result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art22AssessmentResult:
    """
    Outcome of a full Art 22 assessment run.

    Fields:
        attestation:     The Art22Attestation produced.
        verdict_result:  The GateVerdictResult from gate evaluation.
    """
    attestation: Art22Attestation
    verdict_result: GateVerdictResult


# ---------------------------------------------------------------------------
# Art22Engine
# ---------------------------------------------------------------------------

class Art22Engine:
    """
    GDPR Art 22 Automated Decision-Making enforcement engine.

    Orchestrates:
      scope determination → exception evaluation → gate verdict → persist

    Thread-safe: all internal state is instance-local.
    """

    def __init__(
        self,
        attestation_store_path: Optional[str] = None,
        persist: bool = True,
        window_days: int = 365,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialise the Art 22 engine.

        Parameters
        ----------
        attestation_store_path:
            Path to attestation store directory. If provided, attestations
            are written as JSON files. If None, persistence is skipped.
        persist:
            If True (default), persist attestations to store_path.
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
        self._gate = Art22Gate()
        # WQ-UNI-424: Control violation writer
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        decision_id: str,
        gate_verdict: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art 22 violations."""
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id="UCL-034",
            rule_id="art22-gate-verdict",
            actor_id=decision_id,
            violation_type="gdpr_art22_automated_decision_violation",
            detected_at=detected_at,
            blocked=True,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Art 22 engine emission",
        )
        trace_id = f"art22-violation-{uuid.uuid4().hex[:8]}"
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
        decision_id: str,
        processing_activity_id: str,
        decision_type: str,
        profiling_used: bool,
        effect_type: str,
        scale: str,
        data_category: str,
        exceptions: Optional[dict] = None,
        human_review_submission: Optional[HumanReviewSubmission] = None,
    ) -> Art22AssessmentResult:
        """
        Run a full Art 22 assessment against an automated decision.

        Parameters
        ----------
        decision_id:
            Unique identifier for this decision.
        processing_activity_id:
            Identifier of the processing activity.
        decision_type:
            Categorical type (e.g. "credit_scoring").
        profiling_used:
            True if profiling is involved.
        effect_type:
            Significance of effects: "legal" | "financial" | "significant" | "minor" | etc.
        scale:
            "individual" | "population" | "system".
        data_category:
            Category of data processed.
        exceptions:
            Dict of exception evidence to evaluate.
        human_review_submission:
            If provided, used for re-evaluation with human review on record.

        Returns
        -------
        Art22AssessmentResult
            Contains the Art22Attestation and GateVerdictResult.
        """
        # Step 1: Evaluate gate
        verdict_result = self._gate.evaluate(
            decision_id=decision_id,
            processing_activity_id=processing_activity_id,
            decision_type=decision_type,
            profiling_used=profiling_used,
            effect_type=effect_type,
            scale=scale,
            data_category=data_category,
            attestation_store_path=self._attestation_store_path,
            exceptions=exceptions,
            human_review_submission=human_review_submission,
        )

        # Step 2: Emit control violation when gate verdict is not passed
        now = datetime.now(timezone.utc)
        detected_at = now.isoformat()
        if verdict_result.gate_verdict != GateVerdict.APPROVED:
            self._emit_violation(
                decision_id=decision_id,
                gate_verdict=verdict_result.gate_verdict.value,
                detected_at=detected_at,
            )

        window_end = now + timedelta(days=self._window_days)

        attestation = Art22Attestation(
            attestation_id=str(uuid.uuid4()),
            decision_id=decision_id,
            processing_activity_id=processing_activity_id,
            scope_determination=verdict_result.scope_determination,
            exception_results=verdict_result.exception_results,
            gate_verdict=verdict_result.gate_verdict,
            human_review_submission=verdict_result.human_review_submission,
            art5_legitimacy_basis_verified=verdict_result.art5_legitimacy_basis_verified,
            assessed_at=now.isoformat(),
            window_end=window_end.isoformat(),
        )

        # Step 3: Persist if configured
        if self._persist and self._attestation_store_path is not None:
            self._persist_attestation(attestation)

        return Art22AssessmentResult(
            attestation=attestation,
            verdict_result=verdict_result,
        )

    def _persist_attestation(self, attestation: Art22Attestation) -> None:
        """
        Persist an Art22Attestation to the configured store path.

        Filename pattern:
          attestation_art22_scope_unblocked_{decision_id}_{date}.json

        Per architect design: Art 22 attestation stored with control_id
        "art22_scope_unblocked" for ATTESTATION_EXISTS condition lookups.
        """
        if self._attestation_store_path is None:
            return

        window_dt = None
        try:
            window_dt = datetime.fromisoformat(attestation.window_end)
        except Exception:
            pass

        date_suffix = window_dt.strftime("%Y%m%d") if window_dt else "unknown"

        filename = (
            f"attestation_art22_scope_unblocked_"
            f"{attestation.decision_id}_{date_suffix}.json"
        )
        filepath = os.path.join(self._attestation_store_path, filename)

        try:
            os.makedirs(self._attestation_store_path, exist_ok=True)
            with open(filepath, "w", encoding="utf-8") as fh:
                json.dump(attestation.to_dict(), fh, indent=2, default=str)
        except OSError as e:
            _logger.warning(
                "Failed to persist Art22Attestation to %s: %s",
                filepath, e,
            )

    @property
    def instrument_id(self) -> str:
        """EVF instrument identifier."""
        return "gdpr-art22-v1"

    @property
    def instrument_version(self) -> str:
        """EVF instrument version."""
        return "1.0"
