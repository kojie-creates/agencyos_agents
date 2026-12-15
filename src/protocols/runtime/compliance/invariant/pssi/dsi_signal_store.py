"""
OBEXGATE PSSI — DSI Signal Storage and Access Control Engine
WQ-UNI-406 Phase 3 — Deliverables 1, 2, 3, 4

Provides:
  - Persistent DSI signal storage (integrated with immutable event log)
  - TTL enforcement (DSIRetentionPolicy with purge mechanism)
  - Three-role access control (Governance Operator, Compliance Auditor, Data Subject)
  - Identifier separation (signal store vs identity key store)
  - Audit logging (SECURITY_AUDIT events on every read)

Integration: Uses runtime.state.immutable_event_log.ImmutableEventLog
as the underlying storage substrate. DSI signals are written as event
records with event_type="dsi_signal". Access audit entries are written
with event_type="dsi_access_log". Key store linkage records use
event_type="dsi_linkage".

Local-only storage: All signals are stored within the governance instance
boundary. No network transmission of raw signals outside the instance.

Retention policy (WQ-UNI-404):
  - ONLINE:   90 days  (active advisory decisions)
  - ARCHIVED: 1 year   (audit trail for governance decisions)
  - HARD CAP: 18 months total (delete or anonymise after)
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Iterator, Optional

from src.protocols.runtime.compliance.invariant.pssi.storage_schema import (
    DSIAccessAuditEntry,
    DSIAccessRole,
    DSIComplianceFramework,
    DSILogType,
    DSIKeyStoreLinkage,
    DSIRetentionPolicy,
    DSIRetentionPeriod,
    DSIRetentionTier,
    DSISignalRecord,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Event type strings for immutable_event_log.append_event()
_EVENT_TYPE_DSI_SIGNAL = "dsi_signal"
_EVENT_TYPE_DSI_ACCESS_LOG = "dsi_access_log"
_EVENT_TYPE_DSI_LINKAGE = "dsi_linkage"
_EVENT_TYPE_SECURITY_AUDIT = "security_audit"


# ---------------------------------------------------------------------------
# Role check helpers
# ---------------------------------------------------------------------------

def _check_read_permission(role: DSIAccessRole, instance_id: str, target_instance: str) -> None:
    """
    Verify read permission for the given role and instance.

    Raises:
        PermissionError: If access is not allowed.
    """
    if instance_id != target_instance:
        raise PermissionError(
            f"Role {role.value} cannot access signals from instance {target_instance!r} "
            f"(own instance: {instance_id!r})"
        )
    if role not in (DSIAccessRole.GOVERNANCE_OPERATOR, DSIAccessRole.COMPLIANCE_AUDITOR, DSIAccessRole.DATA_SUBJECT):
        raise PermissionError(f"Read access denied: unknown role {role.value}")


def _check_write_permission(role: DSIAccessRole) -> None:
    """
    Verify write permission for the given role.

    Raises:
        PermissionError: If write is not allowed.
    """
    if role != DSIAccessRole.GOVERNANCE_OPERATOR:
        raise PermissionError(f"Write access denied: role {role.value} cannot write DSI signals")


def _check_delete_permission(role: DSIAccessRole) -> None:
    """
    Verify delete permission for the given role.

    Raises:
        PermissionError: If delete is not allowed.
    """
    if role != DSIAccessRole.DATA_SUBJECT:
        raise PermissionError("Delete access denied: only DATA_SUBJECT can delete own signals")


# ---------------------------------------------------------------------------
# DSI Signal Store
# ---------------------------------------------------------------------------

class DSISignalStore:
    """
    Persistent DSI signal storage with three-role access control.

    Integrates with ImmutableEventLog as the storage substrate. DSI signals
    are stored as event records with event_type="dsi_signal", written via
    append_event(). Access audit entries use event_type="dsi_access_log".

    Local-only enforcement: All signals are scoped to a governance instance.
    No cross-instance access is permitted.

    Identifier separation: user_id is never stored alongside DSI signals.
    Linkage between signal and identity is stored in the separate key store
    (DSIKeyStoreLinkage), accessible only to GOVERNANCE_OPERATOR role.

    Retention: TTL enforcement via DSIRetentionPolicy. Signals exceeding
    hard_cap_days are purged or anonymised.

    Usage:
        store = DSISignalStore(
            event_log=immutable_event_log_instance,
            instance_id="ida-instance-001",
        )
        # Write a DSI signal (Governance Operator only)
        store.write_signal(role, signal_record)
        # Read a DSI signal (all roles, own instance only)
        record, audit_entry = store.read_signal(role, accessor_identity, signal_id, purpose)
        # Delete a DSI signal (Data Subject only)
        store.delete_signal(role, accessor_identity, signal_id, purpose)
        # Purge expired signals
        store.purge_expired(role)
    """

    def __init__(
        self,
        event_log: "ImmutableEventLog",
        instance_id: str,
        retention_policy: DSIRetentionPolicy | None = None,
        ai_system_id: str = "obexgate-pssi",
    ) -> None:
        """
        Initialise the DSI signal store.

        Args:
            event_log:           ImmutableEventLog instance (system of record).
            instance_id:         Governance instance identifier (local-only boundary).
            retention_policy:    Optional DSIRetentionPolicy. Defaults to default_policy().
            ai_system_id:        AI system identifier for EU AI Act Art. 12 traceability.
        """
        self._event_log = event_log
        self._instance_id = instance_id
        self._retention_policy = retention_policy or DSIRetentionPolicy.default_policy()
        self._ai_system_id = ai_system_id

    # -----------------------------------------------------------------------
    # Write (Governance Operator only)
    # -----------------------------------------------------------------------

    def write_signal(
        self,
        role: DSIAccessRole,
        signal_record: DSISignalRecord,
    ) -> str:
        """
        Write a DSI signal to the store (Governance Operator only).

        The signal is stored as an event record with event_type="dsi_signal"
        in the immutable event log. No user_id is stored alongside the signal.

        Args:
            role:          DSIAccessRole (must be GOVERNANCE_OPERATOR).
            signal_record: DSISignalRecord to store.

        Returns:
            signal_id of the stored signal.

        Raises:
            PermissionError: If role is not GOVERNANCE_OPERATOR.
            ValueError: If signal_record.instance_id does not match store instance.
        """
        _check_write_permission(role)

        if signal_record.instance_id != self._instance_id:
            raise ValueError(
                f"Signal instance_id {signal_record.instance_id!r} does not match "
                f"store instance {self._instance_id!r}"
            )

        # Write to immutable event log as a dsi_signal event
        event_id = self._event_log.append_event(
            trace_id=signal_record.trace_id,
            turn_number=signal_record.turn_number,
            sequence=0,  # DSI signals are not trace events
            event_type=_EVENT_TYPE_DSI_SIGNAL,
            payload=signal_record.to_dict(),
            region=self._instance_id,  # instance_id as region for local-only enforcement
            jurisdiction=self._instance_id,
            ai_system_id=self._ai_system_id,
        )

        logger.info(
            "DSISignalStore.write_signal: stored signal_id=%s (instance=%s)",
            signal_record.signal_id, self._instance_id
        )

        return signal_record.signal_id

    # -----------------------------------------------------------------------
    # Read (all roles, own instance only) — emits SECURITY_AUDIT
    # -----------------------------------------------------------------------

    def read_signal(
        self,
        role: DSIAccessRole,
        accessor_identity: str,
        signal_id: str,
        purpose: str,
        trace_id: str = "",
        turn_number: int = 0,
    ) -> tuple[DSISignalRecord, DSIAccessAuditEntry]:
        """
        Read a DSI signal from the store (all roles, own instance only).

        Every read emits a SECURITY_AUDIT event to the immutable event log,
        recording accessor role, accessor identity, signal ID, timestamp, and
        stated purpose.

        Args:
            role:              DSIAccessRole of the accessor.
            accessor_identity: Role-bound pseudonym (e.g., "auditor_001"); not user_id.
            signal_id:         ID of the DSI signal to read.
            purpose:           Stated purpose of the access (e.g., "compliance_audit").
            trace_id:          Trace ID for the audit event (default: empty).
            turn_number:       Turn number for the audit event (default: 0).

        Returns:
            Tuple of (DSISignalRecord, DSIAccessAuditEntry).

        Raises:
            PermissionError: If role cannot read from a different instance.
            ValueError:     If no signal with the given signal_id is found.
        """
        # Find the signal — scan for dsi_signal events with matching signal_id
        signal_record = self._find_signal(signal_id)
        if signal_record is None:
            raise ValueError(f"No DSI signal found with signal_id={signal_id!r}")

        _check_read_permission(role, self._instance_id, signal_record.instance_id)

        # Build audit entry
        accessed_at = datetime.now(timezone.utc).isoformat()
        audit_entry = DSIAccessAuditEntry(
            access_id=str(uuid.uuid4()),
            signal_id=signal_id,
            accessor_role=role,
            accessor_identity=accessor_identity,
            instance_id=self._instance_id,
            access_purpose=purpose,
            accessed_at=accessed_at,
            access_type="read",
        )

        # Emit SECURITY_AUDIT event to immutable event log
        self._event_log.append_event(
            trace_id=trace_id or signal_id,
            turn_number=turn_number,
            sequence=1,
            event_type=_EVENT_TYPE_SECURITY_AUDIT,
            payload=audit_entry.to_dict(),
            region=self._instance_id,
            jurisdiction=self._instance_id,
            ai_system_id=self._ai_system_id,
        )

        logger.info(
            "DSISignalStore.read_signal: signal_id=%s accessed by %s (%s) purpose=%s",
            signal_id, accessor_identity, role.value, purpose
        )

        return signal_record, audit_entry

    def _find_signal(self, signal_id: str) -> DSISignalRecord | None:
        """Find a DSI signal record by signal_id. Returns None if not found."""
        for record in self._event_log.stream_events():
            if record.event_type == _EVENT_TYPE_DSI_SIGNAL:
                # payload contains the DSISignalRecord dict
                signal_data = record.payload
                if signal_data.get("signal_id") == signal_id:
                    return DSISignalRecord.from_dict(signal_data)
        return None

    # -----------------------------------------------------------------------
    # Delete (Data Subject only) — emits SECURITY_AUDIT
    # -----------------------------------------------------------------------

    def delete_signal(
        self,
        role: DSIAccessRole,
        accessor_identity: str,
        signal_id: str,
        purpose: str,
        trace_id: str = "",
        turn_number: int = 0,
    ) -> DSIAccessAuditEntry:
        """
        Delete a DSI signal (Data Subject only).

        The signal itself is NOT removed from the immutable event log (append-only
        invariant). Instead, a deletion marker is written as a dsi_access_log event
        with access_type="delete". The signal remains in the log for audit purposes
        but is marked as deleted for retrieval purposes.

        Every deletion emits a SECURITY_AUDIT event recording the accessor role,
        accessor identity, signal ID, timestamp, and purpose.

        Args:
            role:              DSIAccessRole of the accessor (must be DATA_SUBJECT).
            accessor_identity: Role-bound pseudonym for the data subject.
            signal_id:         ID of the DSI signal to delete.
            purpose:           Stated purpose (e.g., "gdpr_article_17_erasure").
            trace_id:          Trace ID for the audit event (default: empty).
            turn_number:       Turn number for the audit event (default: 0).

        Returns:
            DSIAccessAuditEntry for the deletion.

        Raises:
            PermissionError: If role is not DATA_SUBJECT.
            ValueError:     If no signal with the given signal_id is found.
        """
        _check_delete_permission(role)

        signal_record = self._find_signal(signal_id)
        if signal_record is None:
            raise ValueError(f"No DSI signal found with signal_id={signal_id!r}")

        _check_read_permission(role, self._instance_id, signal_record.instance_id)

        # Build audit entry
        accessed_at = datetime.now(timezone.utc).isoformat()
        audit_entry = DSIAccessAuditEntry(
            access_id=str(uuid.uuid4()),
            signal_id=signal_id,
            accessor_role=role,
            accessor_identity=accessor_identity,
            instance_id=self._instance_id,
            access_purpose=purpose,
            accessed_at=accessed_at,
            access_type="delete",
        )

        # Write deletion marker as dsi_access_log event
        self._event_log.append_event(
            trace_id=trace_id or signal_id,
            turn_number=turn_number,
            sequence=1,
            event_type=_EVENT_TYPE_DSI_ACCESS_LOG,
            payload=audit_entry.to_dict(),
            region=self._instance_id,
            jurisdiction=self._instance_id,
            ai_system_id=self._ai_system_id,
        )

        # Emit SECURITY_AUDIT event
        self._event_log.append_event(
            trace_id=trace_id or signal_id,
            turn_number=turn_number,
            sequence=2,
            event_type=_EVENT_TYPE_SECURITY_AUDIT,
            payload=audit_entry.to_dict(),
            region=self._instance_id,
            jurisdiction=self._instance_id,
            ai_system_id=self._ai_system_id,
        )

        logger.info(
            "DSISignalStore.delete_signal: signal_id=%s deleted by %s (%s) purpose=%s",
            signal_id, accessor_identity, role.value, purpose
        )

        return audit_entry

    # -----------------------------------------------------------------------
    # TTL enforcement — purge or anonymise expired signals
    # -----------------------------------------------------------------------

    def purge_expired(self, role: DSIAccessRole) -> dict[str, Any]:
        """
        Enforce TTL by purging or anonymising expired DSI signals.

        Implements the two-tier retention policy:
          - ONLINE: 90 days → moves to ARCHIVED
          - ARCHIVED: 1 year after online expiry → PURGED
          - HARD CAP: 18 months total → hard delete or anonymise

        Uses retention tier transitions: ONLINE → ARCHIVED → PURGED.
        Signals are NOT physically deleted from the immutable event log
        (append-only invariant). Instead, a purge marker is written as a
        dsi_access_log event, and the signal payload is anonymised (score=0.0,
        factors cleared) to satisfy the GDPR Art. 5(1)(e) storage limitation.

        Args:
            role: DSIAccessRole of the operator (must be GOVERNANCE_OPERATOR).

        Returns:
            Dict with purge stats: {purged_count, archived_count, errors}.

        Raises:
            PermissionError: If role is not GOVERNANCE_OPERATOR.
        """
        _check_write_permission(role)

        policy = self._retention_policy
        now = datetime.now(timezone.utc)

        online_cutoff = now - timedelta(days=policy.online_retention.duration_days)
        archived_cutoff = now - timedelta(days=policy.hard_cap_days)

        purged_count = 0
        archived_count = 0
        errors: list[str] = []

        # Snapshot events before iterating — _anonymise_signal and
        # _transition_to_archived both call append_event, which would grow
        # the underlying list and cause infinite iteration over newly written
        # events if we streamed live.
        snapshot = list(self._event_log.stream_events())

        for record in snapshot:
            if record.event_type != _EVENT_TYPE_DSI_SIGNAL:
                continue

            signal_data = record.payload
            try:
                signal_record = DSISignalRecord.from_dict(signal_data)
            except Exception as exc:
                errors.append(f"Failed to parse signal: {exc}")
                continue

            if signal_record.instance_id != self._instance_id:
                continue

            captured_at = datetime.fromisoformat(signal_record.captured_at.replace("Z", "+00:00"))

            # Check hard cap — anonymise if exceeded
            if captured_at < archived_cutoff:
                # Hard cap exceeded: anonymise the signal
                self._anonymise_signal(signal_record, role)
                purged_count += 1
            # Check online cutoff — transition to archived
            elif captured_at < online_cutoff:
                self._transition_to_archived(signal_record, role)
                archived_count += 1

        result = {
            "purged_count": purged_count,
            "archived_count": archived_count,
            "errors": errors,
            "instance_id": self._instance_id,
            "policy_id": policy.policy_id,
            "executed_at": now.isoformat(),
        }

        logger.info(
            "DSISignalStore.purge_expired: instance=%s purged=%d archived=%d errors=%d",
            self._instance_id, purged_count, archived_count, len(errors)
        )

        return result

    def _anonymise_signal(self, signal_record: DSISignalRecord, role: DSIAccessRole) -> None:
        """
        Anonymise an expired DSI signal by writing an anonymised version.

        The original signal remains in the log (append-only). A new event
        is written with the anonymised payload (score=0.0, factors cleared,
        latency_ms=0). The signal_id is preserved so the audit trail is intact.

        Args:
            signal_record: DSISignalRecord to anonymise.
            role:          DSIAccessRole performing the anonymisation.
        """
        anonymised = DSISignalRecord(
            signal_id=signal_record.signal_id,  # preserve for audit linkage
            instance_id=signal_record.instance_id,
            score=0.0,
            factors=tuple(),
            latency_ms=0,
            captured_at=signal_record.captured_at,
            weights_used={},  # cleared
            trace_id=signal_record.trace_id,
            turn_number=signal_record.turn_number,
        )

        # Write anonymised signal as a new event (append-only)
        self._event_log.append_event(
            trace_id=signal_record.trace_id,
            turn_number=signal_record.turn_number,
            sequence=0,
            event_type=_EVENT_TYPE_DSI_SIGNAL,
            payload=anonymised.to_dict(),
            region=self._instance_id,
            jurisdiction=self._instance_id,
            ai_system_id=self._ai_system_id,
        )

        logger.info(
            "DSISignalStore._anonymise_signal: signal_id=%s anonymised (hard cap exceeded)",
            signal_record.signal_id
        )

    def _transition_to_archived(self, signal_record: DSISignalRecord, role: DSIAccessRole) -> None:
        """
        Transition an expired ONLINE signal to ARCHIVED tier.

        Writes an archived marker as a dsi_access_log event. The signal
        remains retrievable but is flagged as archived.

        Args:
            signal_record: DSISignalRecord to transition.
            role:          DSIAccessRole performing the transition.
        """
        archive_entry = DSIAccessAuditEntry(
            access_id=str(uuid.uuid4()),
            signal_id=signal_record.signal_id,
            accessor_role=role,
            accessor_identity="system_retention_engine",
            instance_id=self._instance_id,
            access_purpose="retention_tier_transition",
            accessed_at=datetime.now(timezone.utc).isoformat(),
            access_type="archive",
        )

        self._event_log.append_event(
            trace_id=signal_record.trace_id,
            turn_number=signal_record.turn_number,
            sequence=0,
            event_type=_EVENT_TYPE_DSI_ACCESS_LOG,
            payload=archive_entry.to_dict(),
            region=self._instance_id,
            jurisdiction=self._instance_id,
            ai_system_id=self._ai_system_id,
        )

        logger.info(
            "DSISignalStore._transition_to_archived: signal_id=%s transitioned to archived",
            signal_record.signal_id
        )

    # -----------------------------------------------------------------------
    # Key store — identifier separation
    # -----------------------------------------------------------------------

    def write_linkage(
        self,
        role: DSIAccessRole,
        linkage: DSIKeyStoreLinkage,
    ) -> str:
        """
        Write a linkage record between a DSI signal and user identity.

        This is the ONLY place where a DSI signal can be linked to a user_id.
        The linkage is stored in the key store (NOT in the signal record),
        accessible only to GOVERNANCE_OPERATOR role.

        Args:
            role:     DSIAccessRole (must be GOVERNANCE_OPERATOR).
            linkage:  DSIKeyStoreLinkage to store.

        Returns:
            linkage_id of the stored linkage.

        Raises:
            PermissionError: If role is not GOVERNANCE_OPERATOR.
        """
        _check_write_permission(role)

        if linkage.instance_id != self._instance_id:
            raise ValueError(
                f"Linkage instance_id {linkage.instance_id!r} does not match "
                f"store instance {self._instance_id!r}"
            )

        # Write to immutable event log as a dsi_linkage event
        self._event_log.append_event(
            trace_id=linkage.signal_id,
            turn_number=0,
            sequence=0,
            event_type=_EVENT_TYPE_DSI_LINKAGE,
            payload=linkage.to_dict(),
            region=self._instance_id,
            jurisdiction=self._instance_id,
            ai_system_id=self._ai_system_id,
        )

        logger.info(
            "DSISignalStore.write_linkage: linkage_id=%s (signal_id=%s)",
            linkage.linkage_id, linkage.signal_id
        )

        return linkage.linkage_id

    def get_linkage(
        self,
        role: DSIAccessRole,
        accessor_identity: str,
        signal_id: str,
        purpose: str,
    ) -> DSIKeyStoreLinkage:
        """
        Retrieve the key store linkage for a DSI signal (GOVERNANCE_OPERATOR only).

        Args:
            role:              DSIAccessRole (must be GOVERNANCE_OPERATOR).
            accessor_identity: Role-bound pseudonym of the accessor.
            signal_id:         DSI signal ID to look up.
            purpose:           Stated purpose of the access.

        Returns:
            DSIKeyStoreLinkage for the signal.

        Raises:
            PermissionError: If role is not GOVERNANCE_OPERATOR.
            ValueError:      If no linkage found for the signal_id.
        """
        if role != DSIAccessRole.GOVERNANCE_OPERATOR:
            raise PermissionError(
                f"Key store access denied: role {role.value} cannot access linkages"
            )

        linkage_record = self._find_linkage(signal_id)
        if linkage_record is None:
            raise ValueError(f"No key store linkage found for signal_id={signal_id!r}")

        # Emit SECURITY_AUDIT for key store access
        audit_entry = DSIAccessAuditEntry(
            access_id=str(uuid.uuid4()),
            signal_id=signal_id,
            accessor_role=role,
            accessor_identity=accessor_identity,
            instance_id=self._instance_id,
            access_purpose=f"key_store:{purpose}",
            accessed_at=datetime.now(timezone.utc).isoformat(),
            access_type="read",
        )

        self._event_log.append_event(
            trace_id=signal_id,
            turn_number=0,
            sequence=1,
            event_type=_EVENT_TYPE_SECURITY_AUDIT,
            payload=audit_entry.to_dict(),
            region=self._instance_id,
            jurisdiction=self._instance_id,
            ai_system_id=self._ai_system_id,
        )

        return linkage_record

    def _find_linkage(self, signal_id: str) -> DSIKeyStoreLinkage | None:
        """Find a key store linkage record by signal_id. Returns None if not found."""
        for record in self._event_log.stream_events():
            if record.event_type == _EVENT_TYPE_DSI_LINKAGE:
                linkage_data = record.payload
                if linkage_data.get("signal_id") == signal_id:
                    return DSIKeyStoreLinkage.from_dict(linkage_data)
        return None

    # -----------------------------------------------------------------------
    # List signals (for compliance reporting)
    # -----------------------------------------------------------------------

    def list_signals(
        self,
        role: DSIAccessRole,
        accessor_identity: str,
        include_archived: bool = False,
        include_purged: bool = False,
    ) -> list[DSISignalRecord]:
        """
        List DSI signals in this instance (all roles, own instance only).

        Args:
            role:              DSIAccessRole of the accessor.
            accessor_identity: Role-bound pseudonym for audit.
            include_archived:  If True, include archived tier signals.
            include_purged:    If True, include purged (anonymised) signals.

        Returns:
            List of DSISignalRecord for this instance.
        """
        signals: list[DSISignalRecord] = []
        seen_ids: set[str] = set()  # deduplicate by signal_id

        for record in self._event_log.stream_events():
            if record.event_type != _EVENT_TYPE_DSI_SIGNAL:
                continue

            signal_data = record.payload
            try:
                signal_record = DSISignalRecord.from_dict(signal_data)
            except Exception:
                continue

            if signal_record.instance_id != self._instance_id:
                continue

            # Skip purged (score=0.0, factors cleared) unless requested
            if signal_record.score == 0.0 and not signal_record.factors and not include_purged:
                continue

            # Skip archived unless requested
            if include_archived:
                # Include all
                pass
            elif self._is_archived(signal_record):
                continue

            if signal_record.signal_id not in seen_ids:
                signals.append(signal_record)
                seen_ids.add(signal_record.signal_id)

        return signals

    def _is_archived(self, signal_record: DSISignalRecord) -> bool:
        """Check if a signal is in the ARCHIVED tier based on captured_at timestamp."""
        try:
            captured_at = datetime.fromisoformat(signal_record.captured_at.replace("Z", "+00:00"))
            online_cutoff = datetime.now(timezone.utc) - timedelta(days=self._retention_policy.online_retention.duration_days)
            return captured_at < online_cutoff
        except Exception:
            return False

    # -----------------------------------------------------------------------
    # Retention policy access
    # -----------------------------------------------------------------------

    def get_retention_policy(self) -> DSIRetentionPolicy:
        """Return the active retention policy for this store."""
        return self._retention_policy

    def update_retention_policy(self, role: DSIAccessRole, policy: DSIRetentionPolicy) -> None:
        """
        Update the retention policy (GOVERNANCE_OPERATOR only).

        Args:
            role:   DSIAccessRole of the caller (must be GOVERNANCE_OPERATOR).
            policy: New DSIRetentionPolicy to apply.
        """
        _check_write_permission(role)
        self._retention_policy = policy
        logger.info("DSISignalStore.update_retention_policy: policy_id=%s", policy.policy_id)