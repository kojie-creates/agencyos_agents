"""
WQ-UNI-077 — AI High-Risk Logging & Oversight Engine: Service

Orchestrates high-risk AI system logging and human oversight capture.

Design constraints:
  - Deterministic: Same inputs produce same log records
  - Explicit: All oversight actions are explicitly recorded
  - Failure on missing: Missing logs result in explicit validation gap
  - Traceable: All logs and oversight emit trace events for audit
  - EU AI Act compliance: Meets high-risk system logging requirements
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter
    from src.protocols.runtime.governance.ai_system_store import AISystemClassificationStore

from .high_risk_log_schema import (
    LogRecord,
    LogValidationResult,
    LoggingSummary,
    OversightRecord,
    LogType,
    OversightLevel,
    OversightType,
    ValidationStatus,
    LOG_TYPES,
    OVERSIGHT_LEVELS,
)
from .high_risk_log_store import HighRiskLogStore, get_high_risk_log_store

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Oversight Decision Matrix
# ---------------------------------------------------------------------------

# Maps risk tier (from WQ-UNI-048) to required oversight level
_RISK_TIER_TO_OVERSIGHT: Dict[str, OversightLevel] = {
    "high": OversightLevel.APPROVAL_REQUIRED,
    "medium": OversightLevel.REVIEW,
    "low": OversightLevel.NOTIFICATION,
}


# ---------------------------------------------------------------------------
# HighRiskLogger
# ---------------------------------------------------------------------------

class HighRiskLogger:
    """
    High-Risk AI System Logger with traceability emission.

    Logs high-risk AI system decisions and captures human oversight actions.
    All operations are deterministic and emit trace events.

    Usage:
        logger = HighRiskLogger(store, trace_emitter, ai_classification_store)
        log_record = logger.log_decision(system_id, inputs, outputs, risk_tier, ...)
        oversight_record = logger.record_oversight(log_id, oversight_type, ...)
    """

    def __init__(
        self,
        store: Optional[HighRiskLogStore] = None,
        trace_emitter: Optional[TraceEmitter] = None,
        ai_classification_store: Optional[AISystemClassificationStore] = None,
    ) -> None:
        self._store = store or get_high_risk_log_store()
        self._trace_emitter = trace_emitter
        self._ai_classification_store = ai_classification_store

    def log_decision(
        self,
        system_id: str,
        decision_inputs: Dict[str, Any],
        decision_outputs: Dict[str, Any],
        risk_tier: str,
        logged_by: str,
        oversight_level: Optional[OversightLevel] = None,
        trace_id: Optional[str] = None,
        temporal_validity: Optional[str] = None,
    ) -> LogRecord:
        """
        Log a high-risk AI system decision.

        Args:
            system_id: Unique identifier of the AI system
            decision_inputs: Input data for the decision
            decision_outputs: Output/result of the decision
            risk_tier: Risk tier from AI system classification (WQ-UNI-048)
            oversight_level: Required oversight level (auto-derived from risk_tier if not provided)
            logged_by: Actor performing the logging
            trace_id: Optional trace ID for correlation
            temporal_validity: Optional temporal validity context

        Returns:
            LogRecord with deterministic hash
        """
        # Derive oversight level from risk tier if not provided
        if oversight_level is None:
            oversight_level = _RISK_TIER_TO_OVERSIGHT.get(risk_tier.lower(), OversightLevel.REVIEW)

        # Build decision data
        decision_data = {
            "inputs": decision_inputs,
            "outputs": decision_outputs,
            "risk_tier": risk_tier,
        }

        # Create log record
        logged_at = datetime.now(timezone.utc).isoformat()
        log_id = f"log_{uuid.uuid4().hex[:16]}"
        trace_id = trace_id or f"trace_{uuid.uuid4().hex[:16]}"

        record = LogRecord(
            log_id=log_id,
            system_id=system_id,
            log_type=LogType.DECISION_LOG,
            oversight_level=oversight_level,
            decision_data=decision_data,
            logged_at=logged_at,
            logged_by=logged_by,
            temporal_validity=temporal_validity,
            trace_id=trace_id,
        )

        # Compute deterministic hash
        deterministic_hash = self._compute_hash(record)
        # Update record with hash (need to recreate since frozen)
        record = LogRecord(
            log_id=log_id,
            system_id=system_id,
            log_type=LogType.DECISION_LOG,
            oversight_level=oversight_level,
            decision_data=decision_data,
            logged_at=logged_at,
            logged_by=logged_by,
            temporal_validity=temporal_validity,
            trace_id=trace_id,
            deterministic_hash=deterministic_hash,
        )

        # Persist to store
        self._store.append(record)

        # Emit trace event
        self._emit_log_trace_event(record)

        logger.info(
            "Logged high-risk decision for system %s (log_id=%s, oversight=%s)",
            system_id, log_id, oversight_level.value
        )

        return record

    def record_oversight(
        self,
        log_id: str,
        oversight_type: OversightType,
        oversight_outcome: str,
        overseer_id: str,
        overseer_reason: str,
        original_decision: Dict[str, Any],
        modified_decision: Optional[Dict[str, Any]] = None,
    ) -> OversightRecord:
        """
        Record a human oversight action for a logged decision.

        Args:
            log_id: Reference to the LogRecord being overseen
            oversight_type: Type of oversight action (closed taxonomy)
            oversight_outcome: Outcome (approved, rejected, modified, escalated)
            overseer_id: Human actor ID who performed oversight
            overseer_reason: Justification for oversight decision
            original_decision: Snapshot of original decision
            modified_decision: Optional modified decision (if modification)

        Returns:
            OversightRecord with oversight details
        """
        oversight_timestamp = datetime.now(timezone.utc).isoformat()
        oversight_id = f"oversight_{uuid.uuid4().hex[:16]}"

        record = OversightRecord(
            oversight_id=oversight_id,
            log_id=log_id,
            oversight_type=oversight_type,
            oversight_outcome=oversight_outcome,
            overseer_id=overseer_id,
            overseer_reason=overseer_reason,
            oversight_timestamp=oversight_timestamp,
            original_decision=original_decision,
            modified_decision=modified_decision,
        )

        # Persist to store
        self._store.append_oversight(record)

        # Emit trace event
        self._emit_oversight_trace_event(record)

        logger.info(
            "Recorded oversight for log %s (oversight_id=%s, type=%s, outcome=%s)",
            log_id, oversight_id, oversight_type.value, oversight_outcome
        )

        return record

    def validate_logging_compliance(
        self,
        system_id: str,
        validated_by: str,
    ) -> LogValidationResult:
        """
        Validate logging compliance for a system.

        Checks:
        - All decisions logged
        - All high-risk logs have required oversight
        - No critical gaps in logging

        Args:
            system_id: AI system to validate
            validated_by: Actor performing validation

        Returns:
            LogValidationResult with gap analysis
        """
        result = self._store.generate_validation_result(system_id, validated_by)

        # Emit trace event
        self._emit_validation_trace_event(result)

        if result.validation_status == ValidationStatus.CRITICAL_GAP:
            logger.warning(
                "Critical logging gaps detected for system %s: %d oversight gaps",
                system_id, result.oversight_gaps
            )
        elif result.validation_status == ValidationStatus.INCOMPLETE:
            logger.info(
                "Logging incomplete for system %s: %d missing logs",
                system_id, result.logs_missing
            )
        else:
            logger.info("Logging compliance validated for system %s", system_id)

        return result

    def get_logs_requiring_oversight(self, system_id: str) -> List[LogRecord]:
        """
        Get all logs for a system that require oversight but don't have it.

        Args:
            system_id: AI system to check

        Returns:
            List of LogRecords requiring oversight
        """
        logs = self._store.get_by_system_id(system_id)
        requiring_oversight = []

        for log in logs:
            if log.oversight_level != OversightLevel.NONE:
                if log.log_id not in self._store._oversight_by_log:
                    requiring_oversight.append(log)

        return requiring_oversight

    def get_oversight_for_log(self, log_id: str) -> Optional[OversightRecord]:
        """
        Get oversight record for a specific log.

        Args:
            log_id: Log record ID to look up

        Returns:
            OversightRecord if exists, None otherwise
        """
        return self._store.get_oversight_for_log(log_id)

    def generate_summary(self, system_id: str) -> LoggingSummary:
        """
        Generate logging summary for a system.

        Args:
            system_id: AI system to summarize

        Returns:
            LoggingSummary with aggregate statistics
        """
        return self._store.generate_summary(system_id)

    def _compute_hash(self, record: LogRecord) -> str:
        """Compute deterministic hash for replay validation."""
        hash_input = json.dumps({
            "system_id": record.system_id,
            "log_type": record.log_type.value,
            "oversight_level": record.oversight_level.value,
            "logged_by": record.logged_by,
            "decision_data_keys": sorted(record.decision_data.keys()),
        }, sort_keys=True)
        return hashlib.sha256(hash_input.encode()).hexdigest()

    def _emit_log_trace_event(self, record: LogRecord) -> None:
        """Emit trace event for log record."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="high_risk_decision_logged",
                actor="high_risk_logger",
                input_state={
                    "system_id": record.system_id,
                    "log_type": record.log_type.value,
                },
                output_state={
                    "log_id": record.log_id,
                    "oversight_level": record.oversight_level.value,
                    "deterministic_hash": record.deterministic_hash,
                },
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace emission failed: %s", exc)

    def _emit_oversight_trace_event(self, record: OversightRecord) -> None:
        """Emit trace event for oversight record."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="oversight_interaction_logged",
                actor="high_risk_logger",
                input_state={
                    "log_id": record.log_id,
                    "oversight_type": record.oversight_type.value,
                },
                output_state={
                    "oversight_id": record.oversight_id,
                    "oversight_outcome": record.oversight_outcome,
                    "overseer_id": record.overseer_id,
                },
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace emission failed: %s", exc)

    def _emit_validation_trace_event(self, result: LogValidationResult) -> None:
        """Emit trace event for validation result."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="log_completeness_validated",
                actor="high_risk_logger",
                input_state={
                    "system_id": result.system_id,
                },
                output_state={
                    "validation_id": result.validation_id,
                    "validation_status": result.validation_status.value,
                    "logs_validated": result.logs_validated,
                    "oversight_gaps": result.oversight_gaps,
                },
                verdict="pass" if result.validation_status == ValidationStatus.COMPLETE else "fail",
                cause=result.missing_log_types[0] if result.missing_log_types else None,
            )
        except Exception as exc:
            logger.warning("Trace emission failed: %s", exc)


# ---------------------------------------------------------------------------
# Module-level convenience
# ---------------------------------------------------------------------------

def get_high_risk_logger(
    trace_emitter: Optional[TraceEmitter] = None,
    ai_classification_store: Optional[AISystemClassificationStore] = None,
) -> HighRiskLogger:
    """Get a HighRiskLogger instance with optional dependencies."""
    return HighRiskLogger(
        trace_emitter=trace_emitter,
        ai_classification_store=ai_classification_store,
    )
