"""
runtime/secrets/pqc_key_lifecycle.py -- WQ-UNI-114

PQC Key Material Lifecycle Schema.

Extends the governance key management schema to cover post-quantum cryptography
(PQC) key material lifecycle, aligned with FIPS 204 (ML-DSA) and FIPS 205
(SLH-DSA) key management requirements.

Design constraints (from ticket admissibility criteria):
  - All outputs strictly derived from validated inputs and execution paths.
  - Outputs are deterministic and reproducible under identical conditions.
  - No implicit assumptions or inferred states.
  - Every system state is explicitly validated before accepted.
  - Missing/unknown/unverifiable data produces a failure state, not a pass.
  - Every result carries temporal validity context.
  - Conforms to upstream schema contracts (AlgorithmRegistry, SecretKey).
  - No downstream dependency may rely on inferred or missing data.

Public API
----------
  PQCKeyState          -- enum: ACTIVE, PENDING_ROTATION, DEPRECATED, RETIRED
  PQCKeyMaterial       -- frozen dataclass: key_id, algorithm, state,
                          generated_at, expires_at, rotation_due_at, cbom_ref
  PQCKeyLifecycleSchema -- register_key, get_key, mark_rotation_due,
                           deprecate, retire, list_by_state
  PQCKeyLifecycleError -- raised on unrecoverable lifecycle errors
"""

from __future__ import annotations

# WQ-UNI-114

from dataclasses import dataclass
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Error sentinel
# ---------------------------------------------------------------------------

class PQCKeyLifecycleError(Exception):
    """Raised when a PQC key lifecycle operation is invalid or not permitted."""


# ---------------------------------------------------------------------------
# Key state enum
# ---------------------------------------------------------------------------

class PQCKeyState(str, Enum):
    """
    Lifecycle state of a PQC key material record.

    ACTIVE           -- Key is in active production use.  May be used for
                        both new signing/encapsulation and verification.
    PENDING_ROTATION -- Key is scheduled for rotation.  Still valid for
                        verification; new signing/encapsulation should use the
                        replacement key once available.
    DEPRECATED       -- Key has passed its sunset date.  Retained only for
                        verification of existing signatures during the grace
                        period.  New use is forbidden.
    RETIRED          -- Key has been permanently decommissioned.  No further
                        cryptographic use is permitted.  Retained in the
                        registry for audit trail purposes only.
    """

    ACTIVE = "active"
    PENDING_ROTATION = "pending_rotation"
    DEPRECATED = "deprecated"
    RETIRED = "retired"


# ---------------------------------------------------------------------------
# PQC key material record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PQCKeyMaterial:
    """
    Immutable record representing a single PQC key material entry.

    Fields
    ------
    key_id          : Globally unique key identifier.  Must not be empty.
    algorithm       : Algorithm identifier (e.g. "ML-DSA-65", "SLH-DSA-SHA2-128s").
                      Must align with FIPS 204 or FIPS 205 algorithm identifiers.
                      Must not be empty.
    state           : Current PQCKeyState of this key.
    generated_at    : ISO 8601 UTC timestamp when this key was generated.
                      Must not be empty.
    expires_at      : ISO 8601 UTC timestamp when this key expires, or None
                      if the key has no hard expiry (e.g. long-retention audit
                      keys under SLH-DSA).
    rotation_due_at : ISO 8601 UTC timestamp when rotation is due, or None if
                      rotation has not yet been scheduled.
    cbom_ref        : Cryptographic Bill of Materials reference identifier
                      linking this key record to its CBOM entry.  Must not be
                      empty.
    """

    key_id: str
    algorithm: str
    state: PQCKeyState
    generated_at: str
    expires_at: Optional[str]
    rotation_due_at: Optional[str]
    cbom_ref: str

    def __post_init__(self) -> None:
        if not self.key_id or not self.key_id.strip():
            raise PQCKeyLifecycleError(
                "PQCKeyMaterial: key_id must not be empty"
            )
        if not self.algorithm or not self.algorithm.strip():
            raise PQCKeyLifecycleError(
                "PQCKeyMaterial: algorithm must not be empty"
            )
        if not isinstance(self.state, PQCKeyState):
            raise PQCKeyLifecycleError(
                "PQCKeyMaterial: state must be a PQCKeyState instance"
            )
        if not self.generated_at or not self.generated_at.strip():
            raise PQCKeyLifecycleError(
                "PQCKeyMaterial: generated_at must not be empty"
            )
        if not self.cbom_ref or not self.cbom_ref.strip():
            raise PQCKeyLifecycleError(
                "PQCKeyMaterial: cbom_ref must not be empty"
            )


# ---------------------------------------------------------------------------
# Valid state transitions
# ---------------------------------------------------------------------------

# Maps each state to the set of states it may transition into.
_VALID_TRANSITIONS: dict[PQCKeyState, frozenset[PQCKeyState]] = {
    PQCKeyState.ACTIVE:           frozenset({PQCKeyState.PENDING_ROTATION, PQCKeyState.DEPRECATED}),
    PQCKeyState.PENDING_ROTATION: frozenset({PQCKeyState.DEPRECATED}),
    PQCKeyState.DEPRECATED:       frozenset({PQCKeyState.RETIRED}),
    PQCKeyState.RETIRED:          frozenset(),  # terminal state
}


# ---------------------------------------------------------------------------
# PQC key lifecycle schema
# ---------------------------------------------------------------------------

class PQCKeyLifecycleSchema:
    """
    Registry and lifecycle manager for PQC key material records.

    Enforces valid state transitions and provides lookup by state.

    All operations are in-memory and deterministic.  Persistence is the
    responsibility of the caller.

    Usage::

        schema = PQCKeyLifecycleSchema()
        key_id = schema.register_key(material)
        schema.mark_rotation_due(key_id)
        schema.deprecate(key_id)
        schema.retire(key_id)
        retired_keys = schema.list_by_state(PQCKeyState.RETIRED)
    """

    def __init__(self) -> None:
        self._keys: dict[str, PQCKeyMaterial] = {}

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register_key(self, material: PQCKeyMaterial) -> str:
        """
        Register a new PQC key material record.

        The key must be in ACTIVE state on registration.

        Args:
            material: PQCKeyMaterial to register.

        Returns:
            The key_id of the registered key.

        Raises:
            PQCKeyLifecycleError: if a key with the same key_id is already
                                   registered, or if the initial state is not
                                   ACTIVE.
        """
        if material.key_id in self._keys:
            raise PQCKeyLifecycleError(
                f"PQCKeyLifecycleSchema: key_id '{material.key_id}' is already registered"
            )
        if material.state != PQCKeyState.ACTIVE:
            raise PQCKeyLifecycleError(
                f"PQCKeyLifecycleSchema: keys must be registered in ACTIVE state; "
                f"got '{material.state.value}' for key_id '{material.key_id}'"
            )
        self._keys[material.key_id] = material
        return material.key_id

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    def get_key(self, key_id: str) -> PQCKeyMaterial:
        """
        Retrieve a registered key by key_id.

        Args:
            key_id: Identifier of the key to retrieve.

        Returns:
            PQCKeyMaterial for the given key_id.

        Raises:
            PQCKeyLifecycleError: if key_id is not registered.
        """
        key = self._keys.get(key_id)
        if key is None:
            raise PQCKeyLifecycleError(
                f"PQCKeyLifecycleSchema: key_id '{key_id}' is not registered"
            )
        return key

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------

    def mark_rotation_due(self, key_id: str) -> PQCKeyMaterial:
        """
        Transition an ACTIVE key to PENDING_ROTATION.

        Signals that the key should be rotated at the next available
        opportunity.  The key remains valid for signing/verification
        until it is deprecated.

        Args:
            key_id: Identifier of the key to mark.

        Returns:
            Updated PQCKeyMaterial in PENDING_ROTATION state.

        Raises:
            PQCKeyLifecycleError: if the key is not found, or if the
                                   transition is not valid from its current state.
        """
        return self._transition(key_id, PQCKeyState.PENDING_ROTATION)

    def deprecate(self, key_id: str) -> PQCKeyMaterial:
        """
        Transition a key to DEPRECATED state.

        Permitted from ACTIVE or PENDING_ROTATION.  A deprecated key may
        no longer be used for new signing/encapsulation operations; it
        may remain available for verification during the grace period.

        Args:
            key_id: Identifier of the key to deprecate.

        Returns:
            Updated PQCKeyMaterial in DEPRECATED state.

        Raises:
            PQCKeyLifecycleError: if the key is not found, or if the
                                   transition is not valid from its current state.
        """
        return self._transition(key_id, PQCKeyState.DEPRECATED)

    def retire(self, key_id: str) -> PQCKeyMaterial:
        """
        Transition a DEPRECATED key to RETIRED state.

        A retired key is permanently decommissioned.  No cryptographic
        use is permitted.  The record is retained for audit trail purposes.

        Args:
            key_id: Identifier of the key to retire.

        Returns:
            Updated PQCKeyMaterial in RETIRED state.

        Raises:
            PQCKeyLifecycleError: if the key is not found, or if the
                                   transition is not valid from its current state.
        """
        return self._transition(key_id, PQCKeyState.RETIRED)

    # ------------------------------------------------------------------
    # Bulk lookup
    # ------------------------------------------------------------------

    def list_by_state(self, state: PQCKeyState) -> list[PQCKeyMaterial]:
        """
        Return all registered keys in the given state.

        Results are sorted by key_id for determinism.

        Args:
            state: PQCKeyState to filter by.

        Returns:
            List of PQCKeyMaterial records in the given state, sorted by key_id.

        Raises:
            PQCKeyLifecycleError: if state is not a PQCKeyState instance.
        """
        if not isinstance(state, PQCKeyState):
            raise PQCKeyLifecycleError(
                f"PQCKeyLifecycleSchema.list_by_state: expected PQCKeyState, "
                f"got {type(state)!r}"
            )
        return sorted(
            (k for k in self._keys.values() if k.state == state),
            key=lambda k: k.key_id,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _transition(self, key_id: str, target_state: PQCKeyState) -> PQCKeyMaterial:
        """
        Apply a validated state transition.

        Replaces the stored PQCKeyMaterial with an updated frozen copy
        reflecting the new state.  PQCKeyMaterial is a frozen dataclass,
        so replacement is the only mutation path.

        Args:
            key_id:       Key to transition.
            target_state: Desired new state.

        Returns:
            Updated PQCKeyMaterial.

        Raises:
            PQCKeyLifecycleError: if the key is not found, or if the
                                   transition from current state to target_state
                                   is not permitted.
        """
        current = self.get_key(key_id)
        allowed = _VALID_TRANSITIONS.get(current.state, frozenset())

        if target_state not in allowed:
            raise PQCKeyLifecycleError(
                f"PQCKeyLifecycleSchema: cannot transition key '{key_id}' "
                f"from '{current.state.value}' to '{target_state.value}'; "
                f"permitted transitions from '{current.state.value}': "
                f"{sorted(s.value for s in allowed) if allowed else '(none — terminal state)'}"
            )

        # Reconstruct the frozen dataclass with the new state.
        updated = PQCKeyMaterial(
            key_id=current.key_id,
            algorithm=current.algorithm,
            state=target_state,
            generated_at=current.generated_at,
            expires_at=current.expires_at,
            rotation_due_at=current.rotation_due_at,
            cbom_ref=current.cbom_ref,
        )
        self._keys[key_id] = updated
        return updated
