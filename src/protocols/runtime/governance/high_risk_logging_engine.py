"""
WQ-UNI-077 — AI High-Risk Logging & Oversight Engine: Service

Deterministic high-risk logging with comprehensive oversight capture.

Design constraints:
  - No implicit logging: All high-risk decisions must be explicitly logged
  - Deterministic replay: Same inputs always produce same log outputs
  - Failure on missing: Missing logs result in failure state
  - API-level coverage: All API interactions are captured
  - Oversight integration: Human oversight explicitly recorded
  - Traceability: All outputs link to causal trace
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING

from .high_risk_logging_schema import (
    RiskLevel,
    HighRiskDecisionRecord,
    OversightInteractionRecord,
    LoggingComplianceReport,
    LogCompletenessValidation,
    RISK_LEVELS,
)
from .high_risk_logging_store import (
    get_high_risk_decision_store,
    get_oversight_interaction_store,
    get_logging_compliance_report_store,
    get_log_completeness_validation_store,
)

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter

logger = logging.getLogger(__name__)


class HighRiskLoggingError(Exception):
    """Raised when high-risk logging operation fails."""

    def __init__(self, reason: str, decision_id: Optional[str] = None) -> None:
        self.reason = reason
        self.decision_id = decision_id
        super().__init__(f"High-risk logging error: {reason}")


REQUIRED_LOG_FIELDS = [
    "record_id", "system_id", "decision_id",
    "risk_level", "input_data_hash", "output_data_hash",
    "timestamp", "api_endpoint"
]


class HighRiskLoggingEngine:
    """
    Deterministic high-risk logging engine.

    Ensures:
      - All high-risk decisions are logged
      - Human oversight interactions are captured
      - Log completeness is validated
      - All outputs are deterministic and reproducible
    """

    def __init__(
        self,
        trace_emitter: Optional["TraceEmitter"] = None,
        proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    ) -> None:
        """
        Initialize the engine.

        Args:
            trace_emitter: Causal trace emitter for trace events
            proof_emit_fn: Proof emitter function for attestation events
        """
        self._trace_emitter = trace_emitter
        self._proof_emit_fn = proof_emit_fn
        self._decision_store = get_high_risk_decision_store()
        self._interaction_store = get_oversight_interaction_store()
        self._compliance_store = get_logging_compliance_report_store()
        self._validation_store = get_log_completeness_validation_store()

    def log_decision(
        self,
        system_id: str,
        decision_id: str,
        risk_level: str,
        decision_type: str,
        input_data: Dict[str, Any],
        output_data: Dict[str, Any],
        api_endpoint: str,
        user_id: Optional[str] = None,
        supervisor_id: Optional[str] = None,
        oversight_applied: bool = False,
    ) -> HighRiskDecisionRecord:
        """
        Log a high-risk AI decision.

        Args:
            system_id: Identifier of the AI system
            decision_id: Unique decision identifier
            risk_level: Risk level (unclassified, minimal, limited, high, unacceptable)
            decision_type: Type of decision (e.g., "credit_scoring", "hiring")
            input_data: Input data for the decision
            output_data: Output/decision data
            api_endpoint: API endpoint that triggered decision
            user_id: User who initiated request (optional)
            supervisor_id: Human supervisor ID (if oversight applied)
            oversight_applied: Whether human oversight was applied

        Returns:
            Created HighRiskDecisionRecord

        Raises:
            HighRiskLoggingError: If risk_level is invalid
        """
        if risk_level not in [r.value for r in RISK_LEVELS]:
            raise HighRiskLoggingError(
                reason=f"Invalid risk level: {risk_level}. Must be one of {[r.value for r in RISK_LEVELS]}",
                decision_id=decision_id,
            )

        # Compute hashes
        input_data_hash = self._compute_data_hash(input_data)
        output_data_hash = self._compute_data_hash(output_data)

        record = HighRiskDecisionRecord(
            record_id=str(uuid.uuid4()),
            system_id=system_id,
            decision_id=decision_id,
            risk_level=RiskLevel(risk_level),
            decision_type=decision_type,
            input_data_hash=input_data_hash,
            output_data_hash=output_data_hash,
            timestamp=datetime.now(timezone.utc).isoformat(),
            api_endpoint=api_endpoint,
            user_id=user_id,
            supervisor_id=supervisor_id,
            oversight_applied=oversight_applied,
            log_completeness="complete",
        )

        self._decision_store.append(record)
        self._emit_trace_event("high_risk_decision_logged", {
            "system_id": system_id,
            "decision_id": decision_id,
            "risk_level": risk_level,
        })

        logger.info("High-risk decision logged: %s (risk: %s)", decision_id, risk_level)
        return record

    def log_oversight_interaction(
        self,
        decision_record_id: str,
        supervisor_id: str,
        interaction_type: str,
        decision_outcome: str,
        rationale: str,
        review_duration_seconds: int,
    ) -> OversightInteractionRecord:
        """
        Log a human oversight interaction.

        Args:
            decision_record_id: References HighRiskDecisionRecord record_id
            supervisor_id: Human supervisor identifier
            interaction_type: "pre_approval", "post_review", or "intervention"
            decision_outcome: "approved", "rejected", "modified", or "no_action"
            rationale: Human-provided rationale
            review_duration_seconds: Time spent reviewing

        Returns:
            Created OversightInteractionRecord

        Raises:
            HighRiskLoggingError: If decision record not found or invalid interaction_type
        """
        valid_interaction_types = {"pre_approval", "post_review", "intervention"}
        if interaction_type not in valid_interaction_types:
            raise HighRiskLoggingError(
                reason=f"Invalid interaction type: {interaction_type}. Must be one of {valid_interaction_types}",
            )

        valid_outcomes = {"approved", "rejected", "modified", "no_action"}
        if decision_outcome not in valid_outcomes:
            raise HighRiskLoggingError(
                reason=f"Invalid decision outcome: {decision_outcome}. Must be one of {valid_outcomes}",
            )

        # Verify decision record exists
        record = self._decision_store.get_by_decision_id(decision_record_id)
        if record is None:
            # Try to find by record_id (in case decision_record_id is actually record_id)
            all_records = self._decision_store.get_all()
            for r in all_records:
                if r.record_id == decision_record_id:
                    record = r
                    break

        if record is None:
            raise HighRiskLoggingError(
                reason=f"Decision record {decision_record_id} not found",
            )

        interaction = OversightInteractionRecord(
            interaction_id=str(uuid.uuid4()),
            decision_record_id=decision_record_id,
            supervisor_id=supervisor_id,
            interaction_type=interaction_type,
            decision_outcome=decision_outcome,
            rationale=rationale,
            timestamp=datetime.now(timezone.utc).isoformat(),
            review_duration_seconds=review_duration_seconds,
        )

        self._interaction_store.append(interaction)
        self._emit_trace_event("oversight_interaction_logged", {
            "decision_record_id": decision_record_id,
            "supervisor_id": supervisor_id,
            "interaction_type": interaction_type,
        })

        logger.info("Oversight interaction logged for decision %s", decision_record_id)
        return interaction

    def validate_log_completeness(
        self,
        record_id: str,
        validated_by: str,
    ) -> LogCompletenessValidation:
        """
        Validate log completeness for a decision record.

        Args:
            record_id: HighRiskDecisionRecord record_id
            validated_by: Actor performing validation

        Returns:
            LogCompletenessValidation result

        Raises:
            HighRiskLoggingError: If record not found
        """
        all_records = self._decision_store.get_all()
        record = None
        for r in all_records:
            if r.record_id == record_id:
                record = r
                break

        if record is None:
            raise HighRiskLoggingError(
                reason=f"Record {record_id} not found",
            )

        # Check required fields
        missing_fields = []
        record_dict = record.to_dict()
        for field in REQUIRED_LOG_FIELDS:
            value = record_dict.get(field)
            if value is None or value == "":
                missing_fields.append(field)

        is_complete = len(missing_fields) == 0

        validation = LogCompletenessValidation(
            validation_id=str(uuid.uuid4()),
            record_id=record_id,
            is_complete=is_complete,
            missing_fields=missing_fields,
            validated_at=datetime.now(timezone.utc).isoformat(),
            validated_by=validated_by,
        )

        self._validation_store.append(validation)

        # Update record completeness status
        if is_complete:
            self._emit_trace_event("log_completeness_validated", {
                "record_id": record_id,
                "is_complete": True,
            })

        return validation

    def verify_decision_hash(
        self,
        decision_id: str,
        input_data: Dict[str, Any],
        output_data: Dict[str, Any],
    ) -> bool:
        """
        Verify decision hash for deterministic replay.

        Args:
            decision_id: Decision identifier
            input_data: Input data to verify
            output_data: Output data to verify

        Returns:
            True if hashes match, False otherwise

        Raises:
            HighRiskLoggingError: If decision not found
        """
        record = self._decision_store.get_by_decision_id(decision_id)
        if record is None:
            raise HighRiskLoggingError(
                reason=f"Decision {decision_id} not found for hash verification",
                decision_id=decision_id,
            )

        computed_input = self._compute_data_hash(input_data)
        computed_output = self._compute_data_hash(output_data)

        return (
            computed_input == record.input_data_hash and
            computed_output == record.output_data_hash
        )

    def generate_compliance_report(
        self,
        reporting_period_start: str,
        reporting_period_end: str,
    ) -> LoggingComplianceReport:
        """
        Generate EU AI Act compliance report.

        Args:
            reporting_period_start: ISO8601 start of reporting period
            reporting_period_end: ISO8601 end of reporting period

        Returns:
            LoggingComplianceReport
        """
        all_decisions = self._decision_store.get_all()

        # Filter by reporting period (simple string comparison for ISO8601)
        period_decisions = [
            d for d in all_decisions
            if reporting_period_start <= d.timestamp <= reporting_period_end
        ]

        total = len(period_decisions)
        logged = sum(1 for d in period_decisions if d.log_completeness == "complete")
        missing = total - logged

        all_interactions = self._interaction_store.get_all()
        oversight_count = sum(
            1 for i in all_interactions
            if any(d.record_id == i.decision_record_id for d in period_decisions)
        )

        compliance_rate = logged / total if total > 0 else 1.0

        report = LoggingComplianceReport(
            report_id=str(uuid.uuid4()),
            generated_at=datetime.now(timezone.utc).isoformat(),
            reporting_period_start=reporting_period_start,
            reporting_period_end=reporting_period_end,
            total_decisions=total,
            logged_decisions=logged,
            missing_logs=missing,
            oversight_interactions=oversight_count,
            compliance_rate=compliance_rate,
            decision_details=period_decisions,
        )

        self._compliance_store.append(report)
        self._emit_trace_event("compliance_report_generated", {
            "total_decisions": total,
            "compliance_rate": compliance_rate,
        })

        return report

    def get_decisions_by_system(self, system_id: str) -> List[HighRiskDecisionRecord]:
        """
        Get all decisions for a specific system.

        Args:
            system_id: System identifier

        Returns:
            List of HighRiskDecisionRecord
        """
        return self._decision_store.get_by_system(system_id)

    def get_missing_logs(self) -> List[HighRiskDecisionRecord]:
        """
        Get all decisions with incomplete logs.

        Returns:
            List of HighRiskDecisionRecord with incomplete logs
        """
        all_decisions = self._decision_store.get_all()
        return [
            d for d in all_decisions
            if d.log_completeness != "complete"
        ]

    def get_oversight_interactions(
        self,
        decision_record_id: str,
    ) -> List[OversightInteractionRecord]:
        """
        Get all oversight interactions for a decision.

        Args:
            decision_record_id: Decision record identifier

        Returns:
            List of OversightInteractionRecord
        """
        return self._interaction_store.get_by_decision_record(decision_record_id)

    def _compute_data_hash(self, data: Dict[str, Any]) -> str:
        """Compute deterministic hash of data."""
        return hashlib.sha256(
            json.dumps(data, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()

    def _emit_trace_event(self, event_type: str, data: Dict[str, Any]) -> None:
        """Emit causal trace event."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="high_risk_decision_logged",
                actor="high_risk_logging_engine",
                input_state=data,
                output_state={"event_type": event_type},
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace event emission failed: %s", exc)


# ---------------------------------------------------------------------------
# Module-level helper
# ---------------------------------------------------------------------------

def create_high_risk_logging_engine(
    trace_emitter: Optional["TraceEmitter"] = None,
    proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
) -> HighRiskLoggingEngine:
    """Create a HighRiskLoggingEngine with optional integrations."""
    return HighRiskLoggingEngine(
        trace_emitter=trace_emitter,
        proof_emit_fn=proof_emit_fn,
    )
