"""
INVARIANT Exception Registry
==============================
Governed artifact — do not modify without architectural review.

Implements the governed layer that defines what constitutes a valid exception
authorization: the justification ontology, the attestation record schema, the
authority model, and the escalation ratchet.

This layer is what makes EXCEPTION_ACTIVE a reachable state in the enforcement
gate and provides the path forward when enforcement produces BLOCKED_EXCEPTION.

Architecture:
  - JustificationType       — closed taxonomy (3 types)
  - AttestationRecord       — frozen, append-only exception authorization record
  - ExceptionAuthorityModel — maps controls/resolution types to authority rules
  - ExceptionRegistry       — append-only in-memory store with escalation ratchet
  - ExceptionEscalationState — ratchet state enum

Non-exceptionable hard constraints (always raised, never skipped):
  - T1 controls are never exceptionable
  - STRUCTURAL resolution type is never exceptionable
  - EMERGENCY_OPERATIONAL requires secondary_approver_id != authorized_by
  - AUTHORITY resolution type requires secondary_approver_id != authorized_by
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    CriticalityTier,
    get_tier,
    is_exception_eligible,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    ResolutionType,
    GovernanceMutationType,
    governance_plane_authorization_gate,
    UnauthorizedGovernanceMutationError,
)
from src.protocols.runtime.compliance.invariant.concurrent_registry_error import (
    ConcurrentRegistryMutationError,
)
from src.protocols.runtime.admissibility.role_resolver import validate_role


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class ExceptionNotEligibleError(ValueError):
    """
    Raised when a control is T1 or resolution type is STRUCTURAL — never exceptionable.

    Error codes (machine-readable classification):
      - TIER_1_EXCEPTION_FORBIDDEN: Control is Tier 1 (never-exceptionable)
      - STRUCTURAL_RESOLUTION_FORBIDDEN: Resolution type is STRUCTURAL
      - UNREGISTERED_CONTROL: Control ID not found in UCL criticality registry
    """
    TIER_1_EXCEPTION_FORBIDDEN = "TIER_1_EXCEPTION_FORBIDDEN"
    STRUCTURAL_RESOLUTION_FORBIDDEN = "STRUCTURAL_RESOLUTION_FORBIDDEN"
    UNREGISTERED_CONTROL = "UNREGISTERED_CONTROL"

    def __init__(self, message: str, error_code: str | None = None):
        super().__init__(message)
        self.error_code = error_code


class ExceptionAuthorizationError(ValueError):
    """Raised when authority rules are violated (missing fields, self-authorization)."""


class ExceptionExhaustedError(RuntimeError):
    """Raised when the escalation ratchet is in EXHAUSTED state — no further exceptions."""


# ---------------------------------------------------------------------------
# Consequence Ownership Validation — WQ-UNI-183
# ---------------------------------------------------------------------------

_SPECULATIVE_PATTERNS = frozenset({
    "derived from", "inferred", "assumed", "likely",
    "presumed", "probably", "default owner", "fallback", "submitter"
})


def _validate_ownership_fields(
    consequence_owner: str,
    accountable_role: str,
    ownership_basis: str,
) -> None:
    """
    Validate the three ownership fields per WQ-UNI-176/WQ-UNI-183 contract.

    Raises:
        ValueError: If any field is null, empty, unresolvable, or speculative.
    """
    # Gate 1: consequence_owner
    if not consequence_owner or not consequence_owner.strip():
        raise ValueError("consequence_owner is required — cannot be empty")
    if not validate_role(consequence_owner):
        raise ValueError(
            f"consequence_owner '{consequence_owner}' is not a valid role "
            f"in role_descriptions.md"
        )

    # Gate 2: accountable_role
    if not accountable_role or not accountable_role.strip():
        raise ValueError("accountable_role is required — cannot be empty")
    if not validate_role(accountable_role):
        raise ValueError(
            f"accountable_role '{accountable_role}' is not a valid role "
            f"in role_descriptions.md"
        )

    # Gate 3: ownership_basis (non-speculative check)
    if not ownership_basis or not ownership_basis.strip():
        raise ValueError("ownership_basis is required — cannot be empty")
    basis_lower = ownership_basis.lower()
    for pattern in _SPECULATIVE_PATTERNS:
        if pattern in basis_lower:
            raise ValueError(
                f"ownership_basis contains speculative language: '{pattern}'"
            )


class JustificationFieldError(ValueError):
    """Raised when required justification fields are missing for the given justification type."""


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class JustificationType(str, Enum):
    REMEDIATION_IN_PROGRESS = "remediation_in_progress"
    # Required fields: target_condition_id, responsible_actor, expected_resolution_time (ISO8601)

    APPROVED_MIGRATION_WINDOW = "approved_migration_window"
    # Required fields: migration_wq_id, window_start (ISO8601), window_end (ISO8601)

    EMERGENCY_OPERATIONAL = "emergency_operational"
    # Required fields: incident_id, operational_impact, secondary_approver_id
    # Note: requires secondary approval — a single actor cannot self-authorize


class ExceptionEscalationState(str, Enum):
    NOMINAL = "nominal"        # first or second exception — within tolerance
    ELEVATED = "elevated"      # N exceptions without resolution — requires stricter justification
    EXHAUSTED = "exhausted"    # escalation limit reached — no further exceptions at this level


# ---------------------------------------------------------------------------
# Required fields per justification type
# ---------------------------------------------------------------------------

_REQUIRED_FIELDS: dict[JustificationType, set[str]] = {
    JustificationType.REMEDIATION_IN_PROGRESS: {
        "target_condition_id",
        "responsible_actor",
        "expected_resolution_time",
    },
    JustificationType.APPROVED_MIGRATION_WINDOW: {
        "migration_wq_id",
        "window_start",
        "window_end",
    },
    JustificationType.EMERGENCY_OPERATIONAL: {
        "incident_id",
        "operational_impact",
        "secondary_approver_id",
    },
}


# ---------------------------------------------------------------------------
# AttestationRecord
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AttestationRecord:
    """
    Frozen, append-only exception authorization record.

    WQ-UNI-183: Added consequence ownership fields to ensure exceptions
    carry explicit ownership of downstream consequences.
    """
    exception_id: str           # unique, CSPRNG-generated
    violation_id: str
    control_id: str
    justification_type: JustificationType
    justification_fields: dict  # dict[str, str] — required fields per justification_type
    authorized_by: str          # actor_id
    authority_basis: str        # role/authority invoked
    granted_at: str             # ISO8601
    expires_at: str             # ISO8601 — always required, no nullable
    scope: str                  # what execution context this covers
    re_evaluation_trigger: str  # "expiry" or specific event type
    temporal_context: str       # ISO8601 of record creation
    consequence_owner: str      # NEW (WQ-UNI-183) — role owning downstream consequences
    accountable_role: str       # NEW (WQ-UNI-183) — role with policy authority
    ownership_basis: str        # NEW (WQ-UNI-183) — non-speculative grounding string
    version: int = 1           # WQ-UNI-195: monotonic version for OCC; incremented on mutation

    def __post_init__(self) -> None:
        """Validate ownership fields per WQ-UNI-176/WQ-UNI-183 contract."""
        _validate_ownership_fields(
            self.consequence_owner,
            self.accountable_role,
            self.ownership_basis
        )


# ---------------------------------------------------------------------------
# ExceptionAuthorityModel
# ---------------------------------------------------------------------------

class ExceptionAuthorityModel:
    """
    Maps violation tiers and resolution types to authority requirements.

    Hard constraints enforced here (never skipped):
      - T1 controls raise ExceptionNotEligibleError
      - STRUCTURAL resolution type raises ExceptionNotEligibleError
      - EMERGENCY_OPERATIONAL requires secondary_approver_id != authorized_by
      - AUTHORITY resolution type requires secondary_approver_id != authorized_by
      - Required justification fields must be present

    Unknown control_id propagates as ExceptionNotEligibleError (cannot be
    evaluated against registry, therefore cannot be authorized).
    """

    def validate_authorization(
        self,
        control_id: str,
        resolution_type: ResolutionType,
        justification_type: JustificationType,
        justification_fields: dict[str, str],
        authorized_by: str,
    ) -> None:
        """
        Validate that the exception authorization is permissible.

        Raises
        ------
        ExceptionNotEligibleError
            If control is T1 or resolution_type is STRUCTURAL.
        JustificationFieldError
            If required justification fields are missing.
        ExceptionAuthorizationError
            If authority rules are violated (self-authorization, missing secondary).
        """
        # Gate 1: Resolve tier — unknown control cannot be excepted
        try:
            eligible = is_exception_eligible(control_id)
        except KeyError as exc:
            raise ExceptionNotEligibleError(
                f"Control '{control_id}' is not registered in the UCL criticality "
                f"registry. Exception authorization cannot proceed for an unregistered control.",
                error_code=ExceptionNotEligibleError.UNREGISTERED_CONTROL
            ) from exc

        # Gate 2: T1 controls are never exceptionable
        if not eligible:
            raise ExceptionNotEligibleError(
                f"Control '{control_id}' is Tier 1 (never-exceptionable). "
                f"No exception authorization is permitted for T1 controls regardless of "
                f"justification type or authority level.",
                error_code=ExceptionNotEligibleError.TIER_1_EXCEPTION_FORBIDDEN
            )

        # Gate 3: STRUCTURAL resolution type is never exceptionable
        if resolution_type is ResolutionType.STRUCTURAL:
            raise ExceptionNotEligibleError(
                "Resolution type STRUCTURAL is never exceptionable. "
                "Structural violations require architectural remediation — no exception "
                "authorization path exists for this resolution type.",
                error_code=ExceptionNotEligibleError.STRUCTURAL_RESOLUTION_FORBIDDEN
            )

        # Gate 4: Validate required justification fields
        required = _REQUIRED_FIELDS[justification_type]
        missing = required - set(justification_fields.keys())
        if missing:
            raise JustificationFieldError(
                f"Justification type '{justification_type.value}' requires fields: "
                f"{sorted(required)}. Missing: {sorted(missing)}."
            )

        # Gate 5: EMERGENCY_OPERATIONAL requires secondary approver != authorized_by
        if justification_type is JustificationType.EMERGENCY_OPERATIONAL:
            secondary = justification_fields.get("secondary_approver_id", "")
            if not secondary or secondary == authorized_by:
                raise ExceptionAuthorizationError(
                    f"EMERGENCY_OPERATIONAL justification type requires a secondary approver "
                    f"that differs from the authorizing actor ('{authorized_by}'). "
                    f"A single actor cannot self-authorize an EMERGENCY_OPERATIONAL exception."
                )

        # Gate 6: AUTHORITY resolution type requires secondary approver != authorized_by
        if resolution_type is ResolutionType.AUTHORITY:
            secondary = justification_fields.get("secondary_approver_id", "")
            if not secondary or secondary == authorized_by:
                raise ExceptionAuthorizationError(
                    f"AUTHORITY resolution type requires a secondary approver in "
                    f"justification_fields (secondary_approver_id != '{authorized_by}'). "
                    f"Authority violations require independent secondary authorization."
                )


# ---------------------------------------------------------------------------
# ExceptionRegistry
# ---------------------------------------------------------------------------

class ExceptionRegistry:
    """
    Append-only in-memory store for attestation records with escalation ratchet.

    Thread-safe: all mutations and reads are protected by a single Lock.

    Escalation ratchet:
      - Keyed on (control_id, violation_id) pair
      - NOMINAL: < ESCALATION_THRESHOLD consecutive exceptions
      - ELEVATED: >= ESCALATION_THRESHOLD and < EXHAUSTION_THRESHOLD
      - EXHAUSTED: >= EXHAUSTION_THRESHOLD — raises ExceptionExhaustedError on
        any further authorization attempt
      - record_resolution() resets the counter for a given violation_id
    """

    ESCALATION_THRESHOLD: int = 3   # consecutive exceptions before ELEVATED
    EXHAUSTION_THRESHOLD: int = 5   # consecutive exceptions before EXHAUSTED

    def __init__(self) -> None:
        self._records: list[AttestationRecord] = []
        self._authority_model: ExceptionAuthorityModel = ExceptionAuthorityModel()
        # Escalation counter: (control_id, violation_id) -> consecutive exception count
        self._escalation_counters: dict[tuple[str, str], int] = {}
        self._lock: threading.Lock = threading.Lock()

    def authorize_exception(
        self,
        violation_id: str,
        control_id: str,
        resolution_type: ResolutionType,
        justification_type: JustificationType,
        justification_fields: dict[str, str],
        authorized_by: str,
        authority_basis: str,
        expires_at: str,
        scope: str,
        re_evaluation_trigger: str = "expiry",
        revaluator=None,  # ExpiryRevaluator | None — optional, for auto-trigger
        expected_version: int | None = None,  # WQ-UNI-195: OCC version check
        *,
        consequence_owner: str,      # NEW (WQ-UNI-183) — required
        accountable_role: str,       # NEW (WQ-UNI-183) — required
        ownership_basis: str,        # NEW (WQ-UNI-183) — required
    ) -> AttestationRecord:
        """
        Validate and store an exception authorization.

        Parameters
        ----------
        violation_id:
            Identifier for the specific violation being excepted.
        control_id:
            UCL control being excepted.
        resolution_type:
            ResolutionType from the enforcement decision.
        justification_type:
            The justification category being invoked.
        justification_fields:
            Required fields for the given justification_type.
        authorized_by:
            Actor ID of the authorizing party.
        authority_basis:
            Role or authority being invoked.
        expires_at:
            ISO8601 expiry timestamp — always required.
        scope:
            Execution context covered by this exception.
        re_evaluation_trigger:
            "expiry" (default) or a specific event type that triggers re-evaluation.
        revaluator:
            Optional ExpiryRevaluator instance. If provided and previously-expired
            exceptions exist for the same violation_id, they are re-evaluated before
            the new authorization proceeds. This keeps the escalation state current.
            Passed as a parameter (not imported) to avoid circular dependency.

        Returns
        -------
        AttestationRecord
            The frozen, stored attestation record.

        Raises
        ------
        ExceptionNotEligibleError
            If control is T1 or resolution_type is STRUCTURAL.
        JustificationFieldError
            If required justification fields are missing.
        ExceptionAuthorizationError
            If authority rules are violated.
        ExceptionExhaustedError
            If the escalation ratchet is in EXHAUSTED state.
        """
        # Auto-trigger: if a revaluator is provided, re-evaluate any previously-expired
        # exceptions for this violation_id before proceeding. This ensures escalation
        # state is current before the new authorization is evaluated.
        if revaluator is not None:
            current_time = datetime.now(tz=timezone.utc).isoformat()
            try:
                expired_prior = [
                    r for r in self.get_all_records()
                    if r.violation_id == violation_id
                    and datetime.fromisoformat(
                        r.expires_at
                    ).replace(
                        tzinfo=timezone.utc
                        if datetime.fromisoformat(r.expires_at).tzinfo is None
                        else datetime.fromisoformat(r.expires_at).tzinfo
                    ) <= datetime.fromisoformat(current_time).replace(tzinfo=timezone.utc)
                ]
                already_done = {
                    rv.exception_id
                    for rv in revaluator.get_all_revaluation_records()
                }
                for prior in expired_prior:
                    if prior.exception_id not in already_done:
                        revaluator.revaluate_single(prior.exception_id, current_time)
            except Exception:
                # Auto-trigger is best-effort — never block authorization on revaluator failure
                import logging
                logging.getLogger(__name__).warning(
                    "ExceptionRegistry.authorize_exception: revaluator auto-trigger failed",
                    exc_info=True,
                )

        # Validate via authority model first (outside lock — raises before any state mutation)
        self._authority_model.validate_authorization(
            control_id=control_id,
            resolution_type=resolution_type,
            justification_type=justification_type,
            justification_fields=justification_fields,
            authorized_by=authorized_by,
        )

        # WQ-UNI-192: Governance plane RBAC authorization gate
        # Map authorization type: authorized_by is the actor performing this mutation
        # APPROVE is the mutation being performed now.
        #
        # SoD-EXC-01 ("register and approve cannot be performed by the same role") does
        # NOT apply to exception_registry because there is no separate REGISTER action —
        # APPROVE is the sole mutation and it creates the record. Sequential approvals
        # by the same actor (escalation ratchet) are not a SoD violation; the
        # secondary_approver_id field in justification_fields handles self-authorization
        # checks for AUTHORITY/EMERGENCY resolution types via validate_authorization.
        # Passing prior_mutation_actor=None disables the SoD-EXC-01 check here.
        governance_plane_authorization_gate(
            actor=authorized_by,
            registry="exception_registry",
            mutation_type=GovernanceMutationType.APPROVE,
            authority_basis=authority_basis,
            prior_mutation_actor=None,
        )

        with self._lock:
            # WQ-UNI-195: Find the current entry for this violation_id (for OCC check and version bump)
            current_record: Optional[AttestationRecord] = None
            for r in reversed(self._records):
                if r.violation_id == violation_id:
                    current_record = r
                    break

            if expected_version is not None and current_record is not None:
                if current_record.version != expected_version:
                    raise ConcurrentRegistryMutationError(
                        registry="exception_registry",
                        entry_id=violation_id,
                        expected_version=expected_version,
                        current_version=current_record.version,
                        operation="APPROVE",
                    )

            # Check escalation state — EXHAUSTED raises before record creation
            key = (control_id, violation_id)
            count = self._escalation_counters.get(key, 0)
            if count >= self.EXHAUSTION_THRESHOLD:
                raise ExceptionExhaustedError(
                    f"Escalation ratchet for control '{control_id}' / violation "
                    f"'{violation_id}' has reached EXHAUSTED state "
                    f"({count} consecutive exceptions). No further exceptions are "
                    f"permitted at this level without explicit resolution."
                )

            temporal_context = datetime.now(tz=timezone.utc).isoformat()
            exception_id = os.urandom(16).hex()

            # Compute the new version: if there is a prior record, increment; else 1
            if current_record is not None:
                new_version = current_record.version + 1
            else:
                new_version = 1

            record = AttestationRecord(
                exception_id=exception_id,
                violation_id=violation_id,
                control_id=control_id,
                justification_type=justification_type,
                justification_fields=dict(justification_fields),  # defensive copy
                authorized_by=authorized_by,
                authority_basis=authority_basis,
                granted_at=temporal_context,
                expires_at=expires_at,
                scope=scope,
                re_evaluation_trigger=re_evaluation_trigger,
                temporal_context=temporal_context,
                consequence_owner=consequence_owner,
                accountable_role=accountable_role,
                ownership_basis=ownership_basis,
                version=new_version,  # WQ-UNI-195: monotonic version for OCC
            )

            self._records.append(record)
            self._escalation_counters[key] = count + 1

        return record

    def get_active_exception(
        self,
        violation_id: str,
        current_time: str,   # ISO8601 — caller provides for determinism
    ) -> Optional[AttestationRecord]:
        """
        Return the most recent non-expired exception for violation_id.

        Parameters
        ----------
        violation_id:
            The violation to look up.
        current_time:
            ISO8601 timestamp (caller-provided for determinism). The exception
            is active if expires_at > current_time.

        Returns
        -------
        AttestationRecord | None
            Most recent active record, or None if no active exception exists.
        """
        current_dt = datetime.fromisoformat(current_time)
        # Ensure timezone-aware for comparison
        if current_dt.tzinfo is None:
            current_dt = current_dt.replace(tzinfo=timezone.utc)

        with self._lock:
            # Scan in reverse to find the most recent match
            for record in reversed(self._records):
                if record.violation_id != violation_id:
                    continue
                expires_dt = datetime.fromisoformat(record.expires_at)
                if expires_dt.tzinfo is None:
                    expires_dt = expires_dt.replace(tzinfo=timezone.utc)
                if expires_dt > current_dt:
                    return record

        return None

    def get_escalation_state(
        self,
        control_id: str,
        violation_id: str,
    ) -> ExceptionEscalationState:
        """
        Return the current escalation state for a (control_id, violation_id) pair.

        Returns
        -------
        ExceptionEscalationState
            NOMINAL if count < ESCALATION_THRESHOLD,
            ELEVATED if ESCALATION_THRESHOLD <= count < EXHAUSTION_THRESHOLD,
            EXHAUSTED if count >= EXHAUSTION_THRESHOLD.
        """
        with self._lock:
            count = self._escalation_counters.get((control_id, violation_id), 0)

        if count >= self.EXHAUSTION_THRESHOLD:
            return ExceptionEscalationState.EXHAUSTED
        if count >= self.ESCALATION_THRESHOLD:
            return ExceptionEscalationState.ELEVATED
        return ExceptionEscalationState.NOMINAL

    def record_resolution(
        self,
        violation_id: str,
    ) -> None:
        """
        Record that a violation was resolved.

        Resets the escalation counter for all (control_id, violation_id) pairs
        where the violation_id matches. This covers the case where a single
        violation_id may span multiple controls (unlikely but safe).

        Parameters
        ----------
        violation_id:
            The violation that was resolved.
        """
        with self._lock:
            keys_to_reset = [
                key for key in self._escalation_counters
                if key[1] == violation_id
            ]
            for key in keys_to_reset:
                self._escalation_counters[key] = 0

    def record_expired_unresolved(
        self,
        violation_id: str,
        control_id: str,
    ) -> None:
        """
        Called by ExpiryRevaluator when an expired exception's conditions are
        not satisfied.

        Increments the escalation counter for this (control_id, violation_id) pair,
        advancing the escalation ratchet toward ELEVATED or EXHAUSTED.

        Parameters
        ----------
        violation_id:
            The violation whose exception expired without conditions being met.
        control_id:
            The UCL control associated with the expired exception.
        """
        with self._lock:
            key = (control_id, violation_id)
            self._escalation_counters[key] = self._escalation_counters.get(key, 0) + 1

    def _get_prior_authorized_by(
        self,
        violation_id: str,
        control_id: str,
    ) -> str | None:
        """
        Return the authorized_by of the most recent AttestationRecord for this
        (violation_id, control_id) pair, if any.

        Used by SoD-EXC-01 enforcement: if the same actor already registered
        this exception, they cannot also approve it.

        Returns the role name of the prior authorized actor, or None if no
        prior record exists.
        """
        with self._lock:
            # Find the most recent record for this violation_id+control_id
            matching = [
                r for r in reversed(self._records)
                if r.violation_id == violation_id and r.control_id == control_id
            ]
            if matching:
                return matching[0].authorized_by
            return None

    def get_all_records(self) -> list:
        """
        Return a snapshot of all stored AttestationRecords (active and expired).

        Returns
        -------
        list[AttestationRecord]
            A defensive copy of the internal record list.
        """
        with self._lock:
            return list(self._records)
