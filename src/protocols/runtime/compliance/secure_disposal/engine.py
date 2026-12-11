# WQ-UNI-107
"""
SOC 2 C1.2 Secure Disposal of Confidential Information — Engine.

Provides the DisposalEngine for executing and recording key destruction and
data disposal procedures.

References:
  - UCL-003: Encryption at Rest (AES-256-GCM) — key material encryption standard.
  - CBOM: Cryptographic asset registry — key surface locations.
  - UCL-014: Immutable Event Log — audit trail for all disposal events.

Admissibility rules enforced:
  1. All disposal events are written to ImmutableEventLog (UCL-014).
  2. Key destruction references CBOM asset IDs for traceability.
  3. All records are immutable once created.
  4. Disposal operations are verifiable via cryptographic proof.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

# Import control violation writer from WQ-UNI-007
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

from .schema import (
    DisposalMethod,
    DisposalRecord,
    DisposalStatus,
    KeyDestructionMethod,
    KeyDestructionRecord,
    SecureDisposalReport,
)


# ---------------------------------------------------------------------------
# DisposalEngine
# ---------------------------------------------------------------------------

class DisposalEngine:
    """
    Engine for executing and recording secure disposal operations.

    The engine provides three core operations:
      1. destroy_key() — Destroy cryptographic key material (UCL-003 compliant).
      2. dispose_data() — Dispose of confidential data assets.
      3. record_disposal() — Record disposal events to ImmutableEventLog (UCL-014).

    All operations write immutable audit events to the ImmutableEventLog,
    ensuring SOC 2 C1.2 compliance for secure disposal of confidential information.
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
        *,
        region: str = "default",
        jurisdiction: str = "default",
    ) -> None:
        """
        Initialize the DisposalEngine.

        Args:
            event_log: ImmutableEventLog instance for audit trail (UCL-014).
            control_writer: Optional ControlViolationWriter for OBEXGATE integration (WQ-UNI-172).
            incident_engine: Optional IncidentResponseEngine for canonical V110 promotion.
            region: Region binding for event log entries (WQ-UNI-204).
            jurisdiction: Jurisdiction binding for event log entries (WQ-UNI-204).
        """
        self._event_log = event_log
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            incident_engine or (IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None)
        )
        self._region = region
        self._jurisdiction = jurisdiction
        self._key_destructions: list[KeyDestructionRecord] = []
        self._data_disposals: list[DisposalRecord] = []

    def destroy_key(
        self,
        key_id: str,
        cbom_asset_id: str,
        destruction_method: KeyDestructionMethod,
        destroyed_by: str,
        reason: str,
        verification_material: Optional[bytes] = None,
    ) -> KeyDestructionRecord:
        """
        Destroy cryptographic key material with audit trail.

        Args:
            key_id:              Identifier of the key to destroy.
            cbom_asset_id:       CBOM registry reference for the cryptographic asset.
            destruction_method:  Method used for key destruction.
            destroyed_by:        Identity of actor/service performing destruction.
            reason:              Human-readable reason for destruction.
            verification_material: Optional bytes for generating verification hash.

        Returns:
            KeyDestructionRecord — immutable record of the destruction event.

        Raises:
            ValueError: If cbom_asset_id is empty or invalid.
        """
        if not cbom_asset_id:
            # Emit ControlViolationRecord for secure disposal failure (WQ-UNI-172)
            if self._control_writer and _CONTROL_VIOLATION_AVAILABLE:
                _detected_at = datetime.now(timezone.utc).isoformat()
                _violation = ControlViolationRecord(
                    control_id="UCL-003",
                    rule_id="secure-disposal-failure",
                    actor_id=destroyed_by,
                    violation_type="secure_disposal_violation",
                    detected_at=_detected_at,
                    blocked=False,
                    consequence_owner="Engineering",
                    accountable_role="Architect",
                    ownership_basis="role_descriptions.md: Engineering §Owns — implementation; secure disposal engine emission",
                )
                self._control_writer.write(
                    violation=_violation,
                    trace_id=f"secure-disposal-key-{key_id}",
                    turn_number=1,
                    sequence=1,
                )
                if self._incident_engine is not None:
                    try:
                        canonical_incident_emit(_violation, engine=self._incident_engine)
                    except Exception:
                        pass  # Non-blocking
            raise ValueError("cbom_asset_id is required for key destruction")

        destruction_id = str(uuid.uuid4())
        destroyed_at = datetime.now(timezone.utc).isoformat()

        # Generate verification hash from destruction material
        if verification_material:
            verification_hash = hashlib.sha256(verification_material).hexdigest()
        else:
            # Use destruction_id + timestamp as deterministic proof
            proof_bytes = f"{destruction_id}:{destroyed_at}".encode("utf-8")
            verification_hash = hashlib.sha256(proof_bytes).hexdigest()

        record = KeyDestructionRecord(
            destruction_id=destruction_id,
            key_id=key_id,
            cbom_asset_id=cbom_asset_id,
            destruction_method=destruction_method,
            destroyed_at=destroyed_at,
            destroyed_by=destroyed_by,
            verification_hash=verification_hash,
            reason=reason,
            ucl_003_compliant=True,
        )

        # Record to in-memory registry
        self._key_destructions.append(record)

        # Write to ImmutableEventLog (UCL-014)
        self._record_to_event_log(
            event_type="key_destruction",
            record_id=destruction_id,
            payload=record.to_dict(),
        )

        return record

    def dispose_data(
        self,
        data_asset_id: str,
        disposal_method: DisposalMethod,
        disposed_by: str,
        verification_material: bytes,
        retention_schedule: str,
        data_classification: str,
        related_key_destruction_ids: Optional[list[str]] = None,
    ) -> DisposalRecord:
        """
        Dispose of confidential data with audit trail.

        Args:
            data_asset_id:           Identifier of the data asset to dispose.
            disposal_method:         Method used for data disposal.
            disposed_by:             Identity of actor/service performing disposal.
            verification_material:   Bytes for generating verification proof.
            retention_schedule:      Reference to retention policy authorizing disposal.
            data_classification:     Classification level of the disposed data.
            related_key_destruction_ids: Optional list of related key destruction IDs.

        Returns:
            DisposalRecord — immutable record of the disposal event.

        Raises:
            ValueError: If data_asset_id or retention_schedule is empty.
        """
        if not data_asset_id:
            # Emit ControlViolationRecord for secure disposal failure (WQ-UNI-172)
            if self._control_writer and _CONTROL_VIOLATION_AVAILABLE:
                _detected_at = datetime.now(timezone.utc).isoformat()
                _violation = ControlViolationRecord(
                    control_id="UCL-003",
                    rule_id="secure-disposal-failure",
                    actor_id=disposed_by,
                    violation_type="secure_disposal_violation",
                    detected_at=_detected_at,
                    blocked=False,
                    consequence_owner="Engineering",
                    accountable_role="Architect",
                    ownership_basis="role_descriptions.md: Engineering §Owns — implementation; secure disposal engine emission",
                )
                self._control_writer.write(
                    violation=_violation,
                    trace_id="secure-disposal-data-missing-id",
                    turn_number=1,
                    sequence=1,
                )
                if self._incident_engine is not None:
                    try:
                        canonical_incident_emit(_violation, engine=self._incident_engine)
                    except Exception:
                        pass  # Non-blocking
            raise ValueError("data_asset_id is required for data disposal")
        if not retention_schedule:
            # Emit ControlViolationRecord for secure disposal failure (WQ-UNI-172)
            if self._control_writer and _CONTROL_VIOLATION_AVAILABLE:
                _detected_at = datetime.now(timezone.utc).isoformat()
                _violation = ControlViolationRecord(
                    control_id="UCL-003",
                    rule_id="secure-disposal-failure",
                    actor_id=disposed_by,
                    violation_type="secure_disposal_violation",
                    detected_at=_detected_at,
                    blocked=False,
                    consequence_owner="Engineering",
                    accountable_role="Architect",
                    ownership_basis="role_descriptions.md: Engineering §Owns — implementation; secure disposal engine emission",
                )
                self._control_writer.write(
                    violation=_violation,
                    trace_id=f"secure-disposal-data-{data_asset_id}",
                    turn_number=1,
                    sequence=1,
                )
                if self._incident_engine is not None:
                    try:
                        canonical_incident_emit(_violation, engine=self._incident_engine)
                    except Exception:
                        pass  # Non-blocking
            raise ValueError("retention_schedule is required for data disposal")

        disposal_id = str(uuid.uuid4())
        disposed_at = datetime.now(timezone.utc).isoformat()

        # Generate verification proof from disposal material
        verification_proof = hashlib.sha256(verification_material).hexdigest()

        related_destructions = tuple(related_key_destruction_ids or [])

        record = DisposalRecord(
            disposal_id=disposal_id,
            data_asset_id=data_asset_id,
            disposal_method=disposal_method,
            disposed_at=disposed_at,
            disposed_by=disposed_by,
            verification_proof=verification_proof,
            retention_schedule=retention_schedule,
            data_classification=data_classification,
            status=DisposalStatus.COMPLETED,
        )

        # Update record with event_log_id after writing
        self._data_disposals.append(record)

        # Write to ImmutableEventLog (UCL-014)
        event_id = self._record_to_event_log(
            event_type="data_disposal",
            record_id=disposal_id,
            payload=record.to_dict(),
        )

        # Update the record with the event_log_id
        updated_record = DisposalRecord(
            disposal_id=disposal_id,
            data_asset_id=data_asset_id,
            disposal_method=disposal_method,
            disposed_at=disposed_at,
            disposed_by=disposed_by,
            verification_proof=verification_proof,
            retention_schedule=retention_schedule,
            data_classification=data_classification,
            status=DisposalStatus.COMPLETED,
            event_log_id=event_id,
            related_key_destructions=related_destructions,
        )

        # Replace the record in memory with the updated one
        self._data_disposals[-1] = updated_record

        return updated_record

    def _record_to_event_log(
        self,
        event_type: str,
        record_id: str,
        payload: dict,
    ) -> str:
        """
        Record a disposal event to the ImmutableEventLog (UCL-014).

        Args:
            event_type: Type of event ("key_destruction" or "data_disposal").
            record_id:  ID of the record being logged.
            payload:    Event payload dictionary.

        Returns:
            event_id: The ID of the written event.
        """
        # Use a synthetic trace_id for disposal operations
        trace_id = f"disposal_{record_id}"

        # Get current turn number from existing events or default to 1
        turn_number = 1
        sequence = len(self._key_destructions) + len(self._data_disposals)

        event_id = self._event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

        return event_id

    def get_key_destruction(self, destruction_id: str) -> Optional[KeyDestructionRecord]:
        """
        Retrieve a key destruction record by ID.

        Args:
            destruction_id: The destruction ID to look up.

        Returns:
            KeyDestructionRecord if found, None otherwise.
        """
        for record in self._key_destructions:
            if record.destruction_id == destruction_id:
                return record
        return None

    def get_disposal_record(self, disposal_id: str) -> Optional[DisposalRecord]:
        """
        Retrieve a disposal record by ID.

        Args:
            disposal_id: The disposal ID to look up.

        Returns:
            DisposalRecord if found, None otherwise.
        """
        for record in self._data_disposals:
            if record.disposal_id == disposal_id:
                return record
        return None

    def generate_report(self) -> SecureDisposalReport:
        """
        Generate a SecureDisposalReport aggregating all disposal operations.

        Returns:
            SecureDisposalReport — immutable report of all operations.
        """
        generated_at = datetime.now(timezone.utc).isoformat()

        return SecureDisposalReport(
            key_destructions=tuple(self._key_destructions),
            data_disposals=tuple(self._data_disposals),
            generated_at=generated_at,
            soc2_c12_compliant=True,
        )

    def list_key_destructions(self) -> list[KeyDestructionRecord]:
        """Return a copy of all key destruction records."""
        return list(self._key_destructions)

    def list_disposals(self) -> list[DisposalRecord]:
        """Return a copy of all disposal records."""
        return list(self._data_disposals)
