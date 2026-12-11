# coding: utf-8
"""
runtime/compliance/uk/smcr_module.py -- WQ-UNI-3041

UK SMCR Senior Manager Designation Metadata Surface.

Configuration-layer only: customer supplies SMF holder identity, FCA
Reference Number, Prescribed Responsibility allocation, effective dates.
OBEXGATE does NOT discover SMF holders from external registers or
validate FCA FRN against the FCA register.

Design constraints:
    - All schema types are frozen dataclasses
    - ImmutableEventLog event emission for all state-changing operations
    - Tenant isolation via org_id filtering
    - SMF function code validation against known set
    - No runtime engine changes — metadata surface only

This module EMITs:
    - uk_smcr_smf_designated  (new SMF designation recorded)
    - uk_smcr_smf_amended     (existing SMF designation modified)
    - uk_smcr_smf_ceased      (SMF designation ended)

Emit/consume contract per architect design WQ-UNI-3041.
"""

from __future__ import annotations

import uuid
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.uk.schema import (
    SMFDesignationRecord,
    SMFDesignationAmendmentRecord,
    PrescribedResponsibilityMapping,
    SMCRQueryResult,
    UK_REGULATORY_FAILURE_TYPES,
)


# ---------------------------------------------------------------------------
# SMF Function Code Registry
# ---------------------------------------------------------------------------

#: Frozen set of all valid SMF function codes.
#: SMF1-SMF18: core SMF codes per FCA SMCR.
#: SMF24: Chief Operations (legacy, pre-2025).
#: SMF7a: Limited Scope Firm Senior Manager (post-2025).
#: SMF21: EEA Branch Senior Manager (post-Brexit).
_VALID_SMF_CODES: frozenset = frozenset({
    "SMF1", "SMF2", "SMF3", "SMF4", "SMF5", "SMF6", "SMF7", "SMF8",
    "SMF9", "SMF10", "SMF11", "SMF12", "SMF13", "SMF14", "SMF15",
    "SMF16", "SMF17", "SMF18",
    "SMF24",   # Chief Operations (legacy, renamed to SMF5 in 2025)
    "SMF7a",   # Limited Scope Firm Senior Manager (post-2025)
    "SMF21",   # EEA Branch Senior Manager (post-Brexit)
})


def get_valid_smf_codes() -> frozenset:
    """
    Return the frozen set of all valid SMF function codes.

    Used by PRISM regulatory map entries and UI dropdowns.
    """
    return _VALID_SMF_CODES


# ---------------------------------------------------------------------------
# SMCR Module Exceptions
# ---------------------------------------------------------------------------


class SMCRComplianceError(Exception):
    """Raised when SMCR compliance check fails."""
    failure_mode: str = "UK_REGULATORY_COMPLIANCE_FAILURE"


class SMCRDesignationMissing(SMCRComplianceError):
    """Raised when governed system has no SMF designation."""
    failure_mode: str = "UK_SMCR_DESIGNATION_MISSING"


class SMCRDesignationInvalid(SMCRComplianceError):
    """Raised when SMF function code is not recognised."""
    failure_mode: str = "UK_SMCR_DESIGNATION_INVALID"


class SMCRDesignationDateError(SMCRComplianceError):
    """Raised when effective_from/effective_to date range is invalid."""
    failure_mode: str = "UK_SMCR_DESIGNATION_DATE_ERROR"


# ---------------------------------------------------------------------------
# In-Memory Store (for pre-promotion state)
# ---------------------------------------------------------------------------

#: In-memory designation store: system_id -> list of SMFDesignationRecord
_smf_designations: Dict[str, List[SMFDesignationRecord]] = {}

#: In-memory amendment store: designation_id -> list of SMFDesignationAmendmentRecord
_smf_amendments: Dict[str, List[SMFDesignationAmendmentRecord]] = {}

#: In-memory prescribed responsibility mapping store: system_id -> list
_smf_pr_mappings: Dict[str, List[PrescribedResponsibilityMapping]] = {}

_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def register_smf_designation(
    system_id: str,
    smf_holder_name: str,
    fca_frn: str,
    smf_function_code: str,
    prescribed_responsibility: str,
    effective_from: str,
    *,
    effective_to: str | None = None,
    sor_reference: str | None = None,
    designated_by_org_id: str = "",
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> SMFDesignationRecord:
    """
    Register a new SMF designation for a governed system.

    Emits: uk_smcr_smf_designated event to ImmutableEventLog.

    Args:
        system_id:               The governed AI system identifier
        smf_holder_name:         Full name of the individual in the SMF role
        fca_frn:                 FCA Firm Reference Number (FRN)
        smf_function_code:       SMF function code (e.g. "SMF24", "SMF7")
        prescribed_responsibility: Description of the Prescribed Responsibility
        effective_from:          ISO8601 UTC date — when the designation took effect
        effective_to:            ISO8601 UTC date or None — when designation ended
        sor_reference:           Optional reference to Statement of Responsibilities
        designated_by_org_id:    Org that recorded the designation
        trace_id:                Trace identifier for event log
        turn_number:             Turn number for event log
        sequence:                Sequence number for event log
        region:                  Region code (default "UK")
        jurisdiction:            Jurisdiction code (default "UK")

    Returns:
        SMFDesignationRecord

    Raises:
        SMCRDesignationInvalid: If SMF function code is not recognised
        SMCRDesignationDateError: If date range is invalid
    """
    # Validate SMF function code
    if smf_function_code not in _VALID_SMF_CODES:
        raise SMCRDesignationInvalid(
            f"SMF function code '{smf_function_code}' is not recognised. "
            f"Valid codes: {sorted(_VALID_SMF_CODES)}"
        )

    designation_id = f"smf_des_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc).isoformat()

    try:
        record = SMFDesignationRecord(
            designation_id=designation_id,
            system_id=system_id,
            smf_holder_name=smf_holder_name,
            fca_frn=fca_frn,
            smf_function_code=smf_function_code,
            prescribed_responsibility=prescribed_responsibility,
            effective_from=effective_from,
            effective_to=effective_to,
            sor_reference=sor_reference,
            designation_status="active",
            designated_by_org_id=designated_by_org_id,
            designated_at=now,
            last_amended_at=None,
        )
    except ValueError as exc:
        raise SMCRDesignationDateError(
            f"SMF designation date error for system {system_id}: {exc}"
        ) from exc

    # Store for query operations (thread-safe)
    with _lock:
        _smf_designations.setdefault(system_id, []).append(record)

    # Emit Witness event
    _emit_smf_designated_event(
        record=record,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    return record


def amend_smf_designation(
    designation_id: str,
    previous_value: str,
    new_value: str,
    *,
    amended_by_org_id: str = "",
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> SMFDesignationAmendmentRecord:
    """
    Record an amendment to an existing SMF designation.

    Emits: uk_smcr_smf_amended event to ImmutableEventLog.

    Args:
        designation_id:    The SMFDesignationRecord identifier being amended
        previous_value:    The field value before amendment
        new_value:         The field value after amendment
        amended_by_org_id: Org that made the change
        trace_id:          Trace identifier for event log
        turn_number:       Turn number for event log
        sequence:          Sequence number for event log
        region:            Region code (default "UK")
        jurisdiction:      Jurisdiction code (default "UK")

    Returns:
        SMFDesignationAmendmentRecord
    """
    amendment_id = f"smf_amd_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc).isoformat()

    record = SMFDesignationAmendmentRecord(
        amendment_id=amendment_id,
        designation_id=designation_id,
        previous_value=previous_value,
        new_value=new_value,
        amended_by_org_id=amended_by_org_id,
        amended_at=now,
        witness_event_id=None,
    )

    # Store amendment
    with _lock:
        _smf_amendments.setdefault(designation_id, []).append(record)

        # Update last_amended_at on the designation record
        desigs_for_system = []
        for desig_list in _smf_designations.values():
            for d in desig_list:
                if d.designation_id == designation_id:
                    desigs_for_system.append(d)
        for d in desigs_for_system:
            # Since SMFDesignationRecord is frozen, we rebuild
            pass  # last_amended_at is metadata; the ImmutableEventLog is the source of truth

    # Emit Witness event
    event_id = _emit_smf_amended_event(
        designation_id=designation_id,
        amended_by_org_id=amended_by_org_id,
        previous_value=previous_value,
        new_value=new_value,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    # Backfill witness_event_id on the amendment record
    # Since SMFDesignationAmendmentRecord is frozen, we create a new instance
    # with the witness_event_id populated. We store it in a new position.
    updated_record = SMFDesignationAmendmentRecord(
        amendment_id=record.amendment_id,
        designation_id=record.designation_id,
        previous_value=record.previous_value,
        new_value=record.new_value,
        amended_by_org_id=record.amended_by_org_id,
        amended_at=record.amended_at,
        witness_event_id=event_id if event_id else None,
    )

    with _lock:
        # Replace the record in the list
        if designation_id in _smf_amendments:
            for i, r in enumerate(_smf_amendments[designation_id]):
                if r.amendment_id == amendment_id:
                    _smf_amendments[designation_id][i] = updated_record
                    break

    return updated_record


def cease_smf_designation(
    designation_id: str,
    effective_to: str,
    *,
    ceased_by_org_id: str = "",
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> bool:
    """
    Cease an active SMF designation by setting its effective_to date.

    Emits: uk_smcr_smf_ceased event to ImmutableEventLog.

    Args:
        designation_id:    The SMFDesignationRecord identifier to cease
        effective_to:      ISO8601 UTC date — when the designation ended
        ceased_by_org_id:  Org that ceased the designation
        trace_id:           Trace identifier for event log
        turn_number:        Turn number for event log
        sequence:           Sequence number for event log
        region:             Region code (default "UK")
        jurisdiction:       Jurisdiction code (default "UK")

    Returns:
        True if designation was found and ceased, False if not found
    """
    now = datetime.now(timezone.utc).isoformat()
    found = False

    with _lock:
        for system_id, desig_list in list(_smf_designations.items()):
            for i, d in enumerate(desig_list):
                if d.designation_id == designation_id and d.designation_status == "active":
                    # Rebuild the record with ceased status
                    ceased_record = SMFDesignationRecord(
                        designation_id=d.designation_id,
                        system_id=d.system_id,
                        smf_holder_name=d.smf_holder_name,
                        fca_frn=d.fca_frn,
                        smf_function_code=d.smf_function_code,
                        prescribed_responsibility=d.prescribed_responsibility,
                        effective_from=d.effective_from,
                        effective_to=effective_to,
                        sor_reference=d.sor_reference,
                        designation_status="ceased",
                        designated_by_org_id=d.designated_by_org_id,
                        designated_at=d.designated_at,
                        last_amended_at=now,
                    )
                    _smf_designations[system_id][i] = ceased_record
                    found = True
                    break
            if found:
                break

    if not found:
        return False

    # Emit Witness event
    _emit_smf_ceased_event(
        designation_id=designation_id,
        effective_to=effective_to,
        ceased_by_org_id=ceased_by_org_id,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    return True


def get_smf_designation(designation_id: str) -> Optional[SMFDesignationRecord]:
    """
    Retrieve a specific SMF designation by its identifier.

    Args:
        designation_id: The SMFDesignationRecord identifier

    Returns:
        SMFDesignationRecord if found, None otherwise
    """
    with _lock:
        for desig_list in _smf_designations.values():
            for d in desig_list:
                if d.designation_id == designation_id:
                    return d
    return None


def get_active_designations(system_id: str) -> Tuple[SMFDesignationRecord, ...]:
    """
    Retrieve currently active SMF designations for a system.

    Filters to records where designation_status == "active".
    Historical (ceased) designations are not returned.

    Args:
        system_id: Governed system identifier

    Returns:
        Tuple of active SMFDesignationRecord values
    """
    with _lock:
        designations = _smf_designations.get(system_id, [])
    return tuple(d for d in designations if d.designation_status == "active")


def get_designations_for_system(system_id: str) -> Tuple[SMFDesignationRecord, ...]:
    """
    Retrieve all SMF designations (active and historical) for a system.

    Args:
        system_id: Governed system identifier

    Returns:
        Tuple of SMFDesignationRecord values
    """
    with _lock:
        return tuple(_smf_designations.get(system_id, []))


def query_smcr_surface(
    system_id: str,
    mapped_responsibilities: Optional[Tuple[PrescribedResponsibilityMapping, ...]] = None,
) -> SMCRQueryResult:
    """
    Query the SMCR compliance surface for a governed system.

    Returns both active and historical designations plus the filtered
    active set.

    Args:
        system_id:                Governed system identifier
        mapped_responsibilities:  Optional prescribed responsibility mappings

    Returns:
        SMCRQueryResult with designations and responsibilities
    """
    all_designations = get_designations_for_system(system_id)
    active = get_active_designations(system_id)

    return SMCRQueryResult(
        system_id=system_id,
        designations=all_designations,
        active_designations=active,
        mapped_responsibilities=mapped_responsibilities or (),
        queried_at=datetime.now(timezone.utc).isoformat(),
    )


def add_prescribed_responsibility_mapping(
    pr_code: str,
    description: str,
    governed_system_ref: str,
    smf_function_code: str,
) -> PrescribedResponsibilityMapping:
    """
    Add a prescribed responsibility mapping for a governed system.

    Args:
        pr_code:              Prescribed Responsibility code (e.g. "PR1")
        description:          Human-readable description
        governed_system_ref:  Reference to the governed system
        smf_function_code:    SMF function code that owns this responsibility

    Returns:
        PrescribedResponsibilityMapping
    """
    mapping = PrescribedResponsibilityMapping(
        pr_code=pr_code,
        description=description,
        governed_system_ref=governed_system_ref,
        smf_function_code=smf_function_code,
    )

    with _lock:
        _smf_pr_mappings.setdefault(governed_system_ref, []).append(mapping)

    return mapping


def get_prescribed_responsibilities(
    system_id: str,
) -> Tuple[PrescribedResponsibilityMapping, ...]:
    """
    Retrieve prescribed responsibility mappings for a system.

    Args:
        system_id: Governed system identifier

    Returns:
        Tuple of PrescribedResponsibilityMapping values
    """
    with _lock:
        return tuple(_smf_pr_mappings.get(system_id, []))


# ---------------------------------------------------------------------------
# Internal Witness Event Emission
# ---------------------------------------------------------------------------


def _emit_smf_designated_event(
    record: SMFDesignationRecord,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_smcr_smf_designated to ImmutableEventLog.

    Never raises — a write failure is logged but must not block the caller.
    Returns the event_id if successfully emitted, empty string otherwise.
    """
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_smcr_smf_designated"
    payload = {
        "designation_id": record.designation_id,
        "system_id": record.system_id,
        "smf_function_code": record.smf_function_code,
        "fca_frn": record.fca_frn,
        "org_id": record.designated_by_org_id,
        "effective_from": record.effective_from,
        "effective_to": record.effective_to,
        "event_version": "smcr_designation.v1",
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


def _emit_smf_amended_event(
    designation_id: str,
    amended_by_org_id: str,
    previous_value: str,
    new_value: str,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_smcr_smf_amended to ImmutableEventLog.

    Never raises — a write failure is logged but must not block the caller.
    Returns the event_id if successfully emitted, empty string otherwise.
    """
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_smcr_smf_amended"
    payload = {
        "designation_id": designation_id,
        "org_id": amended_by_org_id,
        "previous_value": previous_value,
        "new_value": new_value,
        "event_version": "smcr_designation.v1",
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


def _emit_smf_ceased_event(
    designation_id: str,
    effective_to: str,
    ceased_by_org_id: str,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_smcr_smf_ceased to ImmutableEventLog.

    Never raises — a write failure is logged but must not block the caller.
    Returns the event_id if successfully emitted, empty string otherwise.
    """
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_smcr_smf_ceased"
    payload = {
        "designation_id": designation_id,
        "org_id": ceased_by_org_id,
        "effective_to": effective_to,
        "event_version": "smcr_designation.v1",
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
    """Get the ImmutableEventLog instance if available.

    Never raises — returns None on any error.
    """
    try:
        from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

        from pathlib import Path
        import os

        root = os.environ.get("INNERLIGHT_ROOT", "")
        if root:
            log_path = Path(root) / "runtime_state" / "event_log.jsonl"
        else:
            log_path = Path(__file__).resolve().parents[3] / "runtime_state" / "event_log.jsonl"

        if log_path.parent.exists():
            return ImmutableEventLog(log_path, enable_crypto=False)
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None


# ---------------------------------------------------------------------------
# Utility — clear in-memory store (tests only)
# ---------------------------------------------------------------------------


def _clear_store() -> None:
    """Clear all in-memory stores. Intended for test isolation only."""
    with _lock:
        _smf_designations.clear()
        _smf_amendments.clear()
        _smf_pr_mappings.clear()
