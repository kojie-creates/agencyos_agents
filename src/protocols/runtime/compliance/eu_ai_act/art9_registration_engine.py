# WQ-UNI-334
"""
runtime/compliance/eu_ai_act/art9_registration_engine.py -- WQ-UNI-334

EU AI Act Article 9 Registration Lifecycle Engine.

Implements the Art 9 high-risk AI system registration lifecycle:
    create  → PENDING  (initial registration created)
    activate → ACTIVE  (PENDING → ACTIVE, requires art9_package_ref + conformity_pack_ref)
    update  → UPDATED  (ACTIVE/UPDATED → UPDATED)
    withdraw → WITHDRAWN (ACTIVE/UPDATED → WITHDRAWN)

All state transitions emit ImmutableEventLog events for audit trail.
Reuses EUDatabaseRegistrationPayload from art16_29_conformity_pack_schema.py.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - All timestamps ISO8601 UTC
    - ImmutableEventLog is the system of record for all registration events
    - WQ-UNI-191 cryptographic integrity fields on all event emissions
    - WQ-UNI-204 region/jurisdiction binding on all event emissions
    - All dataclasses frozen (immutable once constructed)

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 9, Article 20, Article 23
"""

from __future__ import annotations

import threading
import uuid
from datetime import date, datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_schema import (
    EUDatabaseRegistrationPayload,
)
from src.protocols.runtime.compliance.eu_ai_act.art9_registration_schema import (
    Art9Registration,
    Art9RegistrationError,
    ActivationPrerequisitesNotMetError,
    InvalidStateTransitionError,
    RegistrationLifecycleEvent,
    RegistrationNotFoundError,
    RegistrationState,
)
from src.protocols.runtime.compliance.eu_ai_act.art9_registration_store import (
    Art9RegistrationStore,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# ImmutableEventLog event types for Art 9 Registration
# ---------------------------------------------------------------------------

ART9_REGISTRATION_CREATED = "art9_registration_created"
ART9_REGISTRATION_ACTIVATED = "art9_registration_activated"
ART9_REGISTRATION_UPDATED = "art9_registration_updated"
ART9_REGISTRATION_WITHDRAWN = "art9_registration_withdrawn"


class Art9RegistrationEngine:
    """
    EU AI Act Article 9 Registration Lifecycle Engine.

    Manages the complete Art 9 high-risk AI system registration lifecycle
    at the EU database level. This engine operates independently of the
    conformity pack assembly (WQ-UNI-245); it consumes the
    EUDatabaseRegistrationPayload from WQ-UNI-245 and adds lifecycle
    management on top.

    Responsibilities:
        - create_registration():  Create a new PENDING registration
        - activate():              Transition PENDING → ACTIVE (requires valid refs)
        - update():                Transition ACTIVE/UPDATED → UPDATED
        - withdraw():              Transition ACTIVE/UPDATED → WITHDRAWN
        - get_registration():      Retrieve registration by ID
        - get_registrations_by_system(): Query registrations by system

    Thread-safe: internal state is protected by a reentrant lock.
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        store: Optional[Art9RegistrationStore] = None,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
    ) -> None:
        """
        Initialize the Art 9 Registration Engine.

        Args:
            event_log:  ImmutableEventLog instance for UCL event emission.
            store:      Optional Art9RegistrationStore instance. If not provided,
                        a new store is created.
            region:     WQ-UNI-204 region binding for event emission (default "EU").
            jurisdiction: WQ-UNI-204 jurisdiction binding for event emission
                         (default "EU").
        """
        self._event_log = event_log
        self._store = store if store is not None else Art9RegistrationStore()
        self._region = region
        self._jurisdiction = jurisdiction
        self._lock = threading.RLock()

    # -------------------------------------------------------------------------
    # Public API -- Registration Lifecycle
    # -------------------------------------------------------------------------

    def create_registration(
        self,
        system_id: str,
        annex_iii_category: str,
        triggered_by: str,
        art9_package_ref: str = "",
        conformity_pack_ref: str = "",
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> Art9Registration:
        """
        Create a new Article 9 registration in PENDING state.

        Creates a new Art9Registration record in PENDING state and emits
        an ImmutableEventLog event.

        Args:
            system_id:           AI system identifier for this registration.
            annex_iii_category:  Annex III category applicable to the system.
            triggered_by:        Actor/system that initiated this registration.
            art9_package_ref:    Art 9 risk management package reference.
            conformity_pack_ref:  Art 16-29 conformity pack reference.
            trace_id:           Causal trace ID for UCL event emission.
            turn_number:        Turn number for UCL event emission.
            sequence:           Sequence number for UCL event emission.

        Returns:
            The newly created Art9Registration in PENDING state.
        """
        registration_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        registration = Art9Registration(
            registration_id=registration_id,
            system_id=system_id,
            annex_iii_category=annex_iii_category,
            state=RegistrationState.PENDING,
            created_at=now,
            updated_at=now,
            withdrawn_at=None,
            submitted_at=None,
            art9_package_ref=art9_package_ref,
            conformity_pack_ref=conformity_pack_ref,
        )

        with self._lock:
            self._store.append(registration)

        self._emit_registration_event(
            event_type=ART9_REGISTRATION_CREATED,
            registration=registration,
            from_state=None,
            triggered_by=triggered_by,
            trace_id=trace_id or f"art9-reg-{registration_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return registration

    def activate(
        self,
        registration_id: str,
        art9_package_ref: str,
        conformity_pack_ref: str,
        triggered_by: str,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> Art9Registration:
        """
        Activate a PENDING registration → ACTIVE.

        Transitions a PENDING registration to ACTIVE state. Requires valid
        art9_package_ref and conformity_pack_ref. These may be provided at
        creation time or at activation time; the engine accepts them either way.

        Args:
            registration_id:     ID of the registration to activate.
            art9_package_ref:    Art 9 risk management package reference.
            conformity_pack_ref: Art 16-29 conformity pack reference.
            triggered_by:        Actor/system that initiated the activation.
            trace_id:           Causal trace ID for UCL event emission.
            turn_number:        Turn number for UCL event emission.
            sequence:           Sequence number for UCL event emission.

        Returns:
            The updated Art9Registration in ACTIVE state.

        Raises:
            RegistrationNotFoundError: If registration_id is not found.
            InvalidStateTransitionError: If registration is not in PENDING state.
            ActivationPrerequisitesNotMetError: If art9_package_ref or
                conformity_pack_ref is empty.
        """
        with self._lock:
            current = self._store.get(registration_id)
            if current is None:
                raise RegistrationNotFoundError(registration_id)

            if current.state != RegistrationState.PENDING:
                raise InvalidStateTransitionError(
                    registration_id=registration_id,
                    from_state=current.state,
                    to_state=RegistrationState.ACTIVE,
                )

            # Resolve art9_package_ref and conformity_pack_ref
            resolved_art9_ref = art9_package_ref or current.art9_package_ref
            resolved_conformity_ref = conformity_pack_ref or current.conformity_pack_ref

            if not resolved_art9_ref:
                raise ActivationPrerequisitesNotMetError(
                    registration_id, "art9_package_ref"
                )
            if not resolved_conformity_ref:
                raise ActivationPrerequisitesNotMetError(
                    registration_id, "conformity_pack_ref"
                )

            now = datetime.now(timezone.utc).isoformat()

            activated = Art9Registration(
                registration_id=registration_id,
                system_id=current.system_id,
                annex_iii_category=current.annex_iii_category,
                state=RegistrationState.ACTIVE,
                created_at=current.created_at,
                updated_at=now,
                withdrawn_at=None,
                submitted_at=now,  # Mark as submitted at activation
                art9_package_ref=resolved_art9_ref,
                conformity_pack_ref=resolved_conformity_ref,
            )

            self._store.append(activated)

        self._emit_registration_event(
            event_type=ART9_REGISTRATION_ACTIVATED,
            registration=activated,
            from_state=RegistrationState.PENDING,
            triggered_by=triggered_by,
            trace_id=trace_id or f"art9-reg-{registration_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return activated

    def update(
        self,
        registration_id: str,
        triggered_by: str,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> Art9Registration:
        """
        Update an ACTIVE or UPDATED registration → UPDATED.

        Creates a new UPDATED registration record. The system_id and
        annex_iii_category remain unchanged from the current record.

        Args:
            registration_id:     ID of the registration to update.
            triggered_by:        Actor/system that initiated the update.
            trace_id:           Causal trace ID for UCL event emission.
            turn_number:        Turn number for UCL event emission.
            sequence:           Sequence number for UCL event emission.

        Returns:
            The updated Art9Registration in UPDATED state.

        Raises:
            RegistrationNotFoundError: If registration_id is not found.
            InvalidStateTransitionError: If registration is not in ACTIVE or
                UPDATED state.
        """
        with self._lock:
            current = self._store.get(registration_id)
            if current is None:
                raise RegistrationNotFoundError(registration_id)

            if current.state not in (RegistrationState.ACTIVE, RegistrationState.UPDATED):
                raise InvalidStateTransitionError(
                    registration_id=registration_id,
                    from_state=current.state,
                    to_state=RegistrationState.UPDATED,
                )

            now = datetime.now(timezone.utc).isoformat()

            updated = Art9Registration(
                registration_id=registration_id,
                system_id=current.system_id,
                annex_iii_category=current.annex_iii_category,
                state=RegistrationState.UPDATED,
                created_at=current.created_at,
                updated_at=now,
                withdrawn_at=current.withdrawn_at,
                submitted_at=current.submitted_at,
                art9_package_ref=current.art9_package_ref,
                conformity_pack_ref=current.conformity_pack_ref,
            )

            self._store.append(updated)

        self._emit_registration_event(
            event_type=ART9_REGISTRATION_UPDATED,
            registration=updated,
            from_state=current.state,
            triggered_by=triggered_by,
            trace_id=trace_id or f"art9-reg-{registration_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return updated

    def withdraw(
        self,
        registration_id: str,
        triggered_by: str,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> Art9Registration:
        """
        Withdraw an ACTIVE or UPDATED registration → WITHDRAWN.

        Args:
            registration_id:     ID of the registration to withdraw.
            triggered_by:        Actor/system that initiated the withdrawal.
            trace_id:           Causal trace ID for UCL event emission.
            turn_number:        Turn number for UCL event emission.
            sequence:           Sequence number for UCL event emission.

        Returns:
            The updated Art9Registration in WITHDRAWN state.

        Raises:
            RegistrationNotFoundError: If registration_id is not found.
            InvalidStateTransitionError: If registration is not in ACTIVE or
                UPDATED state (cannot withdraw from PENDING or already WITHDRAWN).
        """
        with self._lock:
            current = self._store.get(registration_id)
            if current is None:
                raise RegistrationNotFoundError(registration_id)

            if current.state not in (RegistrationState.ACTIVE, RegistrationState.UPDATED):
                raise InvalidStateTransitionError(
                    registration_id=registration_id,
                    from_state=current.state,
                    to_state=RegistrationState.WITHDRAWN,
                )

            now = datetime.now(timezone.utc).isoformat()

            withdrawn = Art9Registration(
                registration_id=registration_id,
                system_id=current.system_id,
                annex_iii_category=current.annex_iii_category,
                state=RegistrationState.WITHDRAWN,
                created_at=current.created_at,
                updated_at=now,
                withdrawn_at=now,
                submitted_at=current.submitted_at,
                art9_package_ref=current.art9_package_ref,
                conformity_pack_ref=current.conformity_pack_ref,
            )

            self._store.append(withdrawn)

        self._emit_registration_event(
            event_type=ART9_REGISTRATION_WITHDRAWN,
            registration=withdrawn,
            from_state=current.state,
            triggered_by=triggered_by,
            trace_id=trace_id or f"art9-reg-{registration_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return withdrawn

    # -------------------------------------------------------------------------
    # Query API
    # -------------------------------------------------------------------------

    def get_registration(self, registration_id: str) -> Optional[Art9Registration]:
        """
        Retrieve the most recent registration record by ID.

        Returns the latest record (may be PENDING/ACTIVE/UPDATED/WITHDRAWN).

        Args:
            registration_id: The unique registration identifier.

        Returns:
            The most recent Art9Registration, or None if not found.
        """
        with self._lock:
            return self._store.get(registration_id)

    def get_registrations_by_system(self, system_id: str) -> list[Art9Registration]:
        """
        Retrieve all registration records for a given system.

        Returns all records including superseded ones, sorted oldest first.
        Use get_current_registration() to get only the current record.

        Args:
            system_id: The AI system identifier.

        Returns:
            List of all Art9Registration records for the system.
        """
        with self._lock:
            return self._store.get_by_system(system_id)

    def get_active_registration(self, system_id: str) -> Optional[Art9Registration]:
        """
        Get the current active registration for a system, if any.

        Returns the most recent ACTIVE or UPDATED registration.

        Args:
            system_id: The AI system identifier.

        Returns:
            The most recent active Art9Registration, or None.
        """
        with self._lock:
            active_regs = self._store.get_active_by_system(system_id)
            if not active_regs:
                return None
            return active_regs[-1]  # most recent (sorted by created_at)

    # -------------------------------------------------------------------------
    # EU Database Payload Construction
    # -------------------------------------------------------------------------

    def build_eu_database_payload(
        self,
        registration: Art9Registration,
        provider_name: str,
        provider_country: str,
        system_name: str,
        system_serial: str,
        *,
        provider_domicile: str = "",
        output_jurisdictions: tuple[str, ...] = (),
        eu_aia_deferral_date: Optional[date] = None,
    ) -> EUDatabaseRegistrationPayload:
        """
        Build an EUDatabaseRegistrationPayload from a registration record.

        Uses the current registration state to set the payload status field:
            PENDING   → "pending"
            ACTIVE    → "active"
            UPDATED   → "updated"
            WITHDRAWN → "withdrawn"

        Args:
            registration: The Art9Registration to build the payload from.
            provider_name: Legal name of the provider.
            provider_country: 2-letter EU member state code (e.g. "DE").
            system_name: Commercial name of the AI system.
            system_serial: Serial/hardware ID.
            provider_domicile: Optional 2-letter code of provider's legal domicile.
            output_jurisdictions: Optional tuple of 2-letter output jurisdiction codes.
            eu_aia_deferral_date: Optional Art 113 transitional deferral date.

        Returns:
            EUDatabaseRegistrationPayload suitable for EU database submission.
        """
        state_to_status = {
            RegistrationState.PENDING: "pending",
            RegistrationState.ACTIVE: "active",
            RegistrationState.UPDATED: "updated",
            RegistrationState.WITHDRAWN: "withdrawn",
        }

        from datetime import datetime, timezone, timedelta

        now = datetime.now(timezone.utc)
        expiry = (now + timedelta(days=365)).strftime("%Y-%m-%d")

        # Build ProviderJurisdiction when domicile is provided
        pj = None
        if provider_domicile:
            from src.protocols.runtime.compliance.eu_ai_act.provider_jurisdiction import (
                ProviderJurisdiction,
            )
            pj = ProviderJurisdiction(
                provider_domicile=provider_domicile,
                output_jurisdictions=output_jurisdictions,
                eu_aia_deferral_date=eu_aia_deferral_date,
            )

        return EUDatabaseRegistrationPayload(
            registration_id=registration.registration_id,
            system_id=registration.system_id,
            provider_name=provider_name,
            provider_country=provider_country,
            system_name=system_name,
            system_serial=system_serial,
            annex_iii_category=registration.annex_iii_category,
            conformity_pack_ref=registration.conformity_pack_ref,
            art9_package_ref=registration.art9_package_ref,
            art11_package_ref="",  # Filled by caller or WQ-UNI-245 pack
            art14_surface_ref=None,
            registration_date=registration.created_at[:10],  # YYYY-MM-DD date
            expiry_date=expiry,
            status=state_to_status[registration.state],
            provider_jurisdiction=pj,
        )

    # -------------------------------------------------------------------------
    # Internal helpers
    # -------------------------------------------------------------------------

    def _emit_registration_event(
        self,
        event_type: str,
        registration: Art9Registration,
        from_state: Optional[RegistrationState],
        triggered_by: str,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> None:
        """
        Write a registration lifecycle event to ImmutableEventLog.

        Args:
            event_type:     Type label for the event.
            registration:   The Art9Registration that triggered this event.
            from_state:     Previous state, or None for creation events.
            triggered_by:   Actor/system that triggered the transition.
            trace_id:       Causal trace ID.
            turn_number:    Turn number within the trace.
            sequence:       Sequence number within the turn.
        """
        payload: dict = {
            "event_family": "art9_registration",
            "registration_id": registration.registration_id,
            "system_id": registration.system_id,
            "annex_iii_category": registration.annex_iii_category,
            "from_state": from_state.value if from_state else None,
            "to_state": registration.state.value,
            "triggered_by": triggered_by,
            "art9_package_ref": registration.art9_package_ref,
            "conformity_pack_ref": registration.conformity_pack_ref,
        }

        self._event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id=registration.system_id,
        )
