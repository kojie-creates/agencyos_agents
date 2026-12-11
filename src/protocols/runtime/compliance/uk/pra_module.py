# coding: utf-8
"""
runtime/compliance/uk/pra_module.py -- WQ-UNI-225

PRA SS1/23 Model Risk Management Surface.

Implements PRA SS1/23 model risk management compliance:
  - SS1/23 para 2: Model Risk Governance
  - SS1/23 para 3: Model Inventory
  - SS1/23 para 4: Model Validation
  - SS1/23 para 5: Model Monitoring
  - SS1/23 para 6: Model Oversight

This module EMITs:
  - uk_pra_model_inventory_updated
  - uk_pra_model_validation_recorded

This module CONSUMEs:
  - uk_fca_* events (for cross-regulator visibility)

Emit/consume contract per architect design §6.
"""

from __future__ import annotations

import uuid
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional

# WQ-UNI-430: ControlViolationWriter integration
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

from src.protocols.runtime.compliance.uk.schema import (
    PRAModelInventoryEntry,
    PRAModelValidationRecord,
    UK_REGULATORY_FAILURE_TYPES,
)


# ---------------------------------------------------------------------------
# PRA Module Exceptions
# ---------------------------------------------------------------------------


class PRAComplianceError(Exception):
    """Raised when PRA compliance check fails."""
    failure_mode: str = "UK_REGULATORY_COMPLIANCE_FAILURE"


class PRAModelInventoryIncomplete(PRAComplianceError):
    """Raised when model not in PRA inventory where required."""
    failure_mode: str = "UK_PRA_MODEL_INVENTORY_INCOMPLETE"


class PRAModelValidationExpired(PRAComplianceError):
    """Raised when PRA model validation past due date."""
    failure_mode: str = "UK_PRA_MODEL_VALIDATION_EXPIRED"


# ---------------------------------------------------------------------------
# WQ-UNI-430: ControlViolationWriter integration
# ---------------------------------------------------------------------------

_pra_control_writer: Optional["ControlViolationWriter"] = None
_incident_engine = None


def _get_incident_engine():
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


def _emit_pra_violation(
    model_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for PRA model risk violations (WQ-UNI-430)."""
    if not _pra_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040c",
        rule_id="uk-pra-model-risk-gap",
        actor_id=model_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis="role_descriptions.md: Engineering owns PRA model risk compliance; UCL-040c fires when model validation is expired or inventory is incomplete",
    )
    trace_id = f"uk-pra-violation-{uuid.uuid4().hex[:8]}"
    _pra_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    canonical_incident_emit(record, engine=_get_incident_engine())


def configure_pra_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for PRA violations."""
    global _pra_control_writer
    _pra_control_writer = control_writer


def evaluate_model(
    model_id: str,
    control_writer: Optional["ControlViolationWriter"] = None,
) -> bool:
    """
    Evaluate PRA model risk compliance posture.

    Emits uk_pra_violation when:
      - Model validation is expired, OR
      - Model is not in the PRA inventory.

    Args:
        model_id: Model identifier.
        control_writer: Optional ControlViolationWriter for OBEXGATE integration.

    Returns:
        True if compliant, False if violation emitted.
    """
    global _pra_control_writer
    if control_writer is not None:
        _pra_control_writer = control_writer

    detected_at = datetime.now(timezone.utc).isoformat()

    # Check inventory
    inventory_entry = _pra_model_inventory.get(model_id)
    if inventory_entry is None:
        _emit_pra_violation(
            model_id=model_id,
            violation_type="uk_pra_violation",
            detected_at=detected_at,
        )
        return False

    # Check validation expiry
    if check_validation_expiry(model_id):
        _emit_pra_violation(
            model_id=model_id,
            violation_type="uk_pra_violation",
            detected_at=detected_at,
        )
        return False

    return True


# ---------------------------------------------------------------------------
# In-Memory Store (for query operations)
# ---------------------------------------------------------------------------

_pra_model_inventory: Dict[str, PRAModelInventoryEntry] = {}
_pra_model_validations: Dict[str, List[PRAModelValidationRecord]] = {}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def update_model_inventory(
    model_id: str,
    model_name: str,
    model_version: str,
    model_purpose: str,
    pra_risk_tier: str,
    validation_status: str,
    validation_ref: str,
    monitoring_schedule: str,
    owner_role: str,
    cross_border_scope: tuple[str, ...],
    updated_by: str,
    *,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> PRAModelInventoryEntry:
    """
    Add or update a PRA SS1/23 model inventory entry.

    Per SS1/23 para 3: firms must maintain a model inventory covering
    model purpose, risk tier, validation status, and monitoring schedule.

    Emits: uk_pra_model_inventory_updated event to ImmutableEventLog.

    Args:
        model_id:            Internal model identifier
        model_name:          Human-readable model name
        model_version:       Version identifier
        model_purpose:       "credit_risk" | "market_risk" | "operational_risk" | "other"
        pra_risk_tier:       "low" | "medium" | "high" | "critical"
        validation_status:   "pending" | "validated" | "expired" | "challenged"
        validation_ref:      Reference to validation record
        monitoring_schedule: "quarterly" | "monthly" | "ad_hoc"
        owner_role:          Role accountable for model
        cross_border_scope:  Jurisdiction codes where model is deployed
        updated_by:          Updating role
        trace_id:            Trace identifier for event log
        turn_number:         Turn number for event log
        sequence:            Sequence number for event log
        region:              Region code (default "UK")
        jurisdiction:         Jurisdiction code (default "UK")

    Returns:
        PRAModelInventoryEntry

    Raises:
        PRAModelInventoryIncomplete: If inventory update fails
    """
    try:
        record = PRAModelInventoryEntry(
            model_id=model_id,
            model_name=model_name,
            model_version=model_version,
            model_purpose=model_purpose,
            pra_risk_tier=pra_risk_tier,
            validation_status=validation_status,
            validation_ref=validation_ref,
            monitoring_schedule=monitoring_schedule,
            last_monitored_at=datetime.now(timezone.utc).isoformat(),
            owner_role=owner_role,
            cross_border_scope=cross_border_scope,
        )
    except ValueError as exc:
        raise PRAModelInventoryIncomplete(
            f"PRA model inventory update failed for model {model_id}: {exc}"
        ) from exc

    # Store for query operations
    _pra_model_inventory[model_id] = record

    # Emit event to ImmutableEventLog
    _emit_pra_inventory_event(
        record=record,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    return record


def record_model_validation(
    model_id: str,
    validation_type: str,
    methodology_review: bool,
    data_quality_assessment: bool,
    output_accuracy_score: float,
    ongoing_suitability: bool,
    material_concerns: tuple[str, ...],
    validated_by: str,
    next_validation_due: str,
    *,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> PRAModelValidationRecord:
    """
    Record a PRA SS1/23 model validation.

    Per SS1/23 para 4: model validation must assess methodology,
    data quality, output accuracy, and ongoing suitability.

    Emits: uk_pra_model_validation_recorded event to ImmutableEventLog.

    Args:
        model_id:                 Internal model identifier
        validation_type:         "initial" | "periodic" | "triggered" | "challenged"
        methodology_review:       Model methodology sound
        data_quality_assessment:  Input data quality adequate
        output_accuracy_score:    0.0-1.0 accuracy measure
        ongoing_suitability:       Model remains suitable
        material_concerns:         Identified concerns (empty = none)
        validated_by:            Validator role
        next_validation_due:     ISO8601 UTC
        trace_id:                 Trace identifier for event log
        turn_number:              Turn number for event log
        sequence:                 Sequence number for event log
        region:                   Region code (default "UK")
        jurisdiction:             Jurisdiction code (default "UK")

    Returns:
        PRAModelValidationRecord

    Raises:
        PRAModelValidationExpired: If validation record creation fails
    """
    validation_id = f"pra_val_{uuid.uuid4().hex[:12]}"

    try:
        record = PRAModelValidationRecord(
            validation_id=validation_id,
            model_id=model_id,
            validation_type=validation_type,
            methodology_review=methodology_review,
            data_quality_assessment=data_quality_assessment,
            output_accuracy_score=output_accuracy_score,
            ongoing_suitability=ongoing_suitability,
            material_concerns=material_concerns,
            validated_by=validated_by,
            validated_at=datetime.now(timezone.utc).isoformat(),
            next_validation_due=next_validation_due,
        )
    except ValueError as exc:
        raise PRAModelValidationExpired(
            f"PRA model validation failed for model {model_id}: {exc}"
        ) from exc

    # Store for query operations
    if model_id not in _pra_model_validations:
        _pra_model_validations[model_id] = []
    _pra_model_validations[model_id].append(record)

    # Emit event to ImmutableEventLog
    _emit_pra_validation_event(
        record=record,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    return record


def get_model_inventory_entry(model_id: str) -> Optional[PRAModelInventoryEntry]:
    """
    Retrieve PRA model inventory entry.

    Args:
        model_id: Internal model identifier

    Returns:
        PRAModelInventoryEntry if found, None otherwise
    """
    return _pra_model_inventory.get(model_id)


def get_model_validations(model_id: str) -> List[PRAModelValidationRecord]:
    """
    Retrieve all PRA model validations for a model.

    Args:
        model_id: Internal model identifier

    Returns:
        List of PRAModelValidationRecord (empty if none)
    """
    return _pra_model_validations.get(model_id, [])


def check_validation_expiry(model_id: str) -> bool:
    """
    Check if PRA model validation is expired.

    Args:
        model_id: Internal model identifier

    Returns:
        True if validation is expired (past next_validation_due), False otherwise
    """
    validations = _pra_model_validations.get(model_id, [])
    if not validations:
        # No validations means inventory entry exists but validation is missing
        return True

    # Check the most recent validation
    latest = validations[-1]
    from datetime import datetime

    next_due = datetime.fromisoformat(latest.next_validation_due.replace("Z", "+00:00"))
    return datetime.now(timezone.utc) > next_due


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_pra_inventory_event(
    record: PRAModelInventoryEntry,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_pra_model_inventory_updated to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_pra_model_inventory_updated"
    payload = {
        "model_id": record.model_id,
        "model_name": record.model_name,
        "pra_risk_tier": record.pra_risk_tier,
        "validation_status": record.validation_status,
    }

    return event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=event_type,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )


def _emit_pra_validation_event(
    record: PRAModelValidationRecord,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_pra_model_validation_recorded to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_pra_model_validation_recorded"
    payload = {
        "validation_id": record.validation_id,
        "model_id": record.model_id,
        "validation_type": record.validation_type,
        "output_accuracy_score": record.output_accuracy_score,
        "material_concerns": list(record.material_concerns),
    }

    return event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=event_type,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )


def _get_event_log():
    """Get the ImmutableEventLog instance if available."""
    try:
        from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

        from pathlib import Path
        import os

        root = os.environ.get("INNERLIGHT_ROOT", "")
        if root:
            log_path = Path(root) / "runtime_state" / "event_log.jsonl"
        else:
            log_path = Path(__file__).resolve().parents[3] / "runtime_state" / "event_log.jsonl"

        if log_path.parent.exists():  # pragma: no cover
            return ImmutableEventLog(log_path, enable_crypto=False)  # pragma: no cover
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None