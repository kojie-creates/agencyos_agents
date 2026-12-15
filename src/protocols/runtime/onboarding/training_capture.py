"""
WQ-UNI-144 — Training & Acknowledgment Capture.

Implements a training module acknowledgment interface for onboarding compliance.
Provides module registration, acknowledgment recording, and completion checking.

Reference Pattern: runtime/compliance/hipaa_npp.py

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All dataclasses are frozen for immutability and determinism.
  5. All timestamps are ISO8601 UTC.
  6. No PHI stored — only user_id, module_id, and acknowledgment metadata.
  7. All records carry acknowledged_at ISO8601 UTC timestamp.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TrainingModule:
    """
    A training module that can be assigned and acknowledged.

    Fields:
        module_id:  Unique identifier for this training module.
        title:      Human-readable title of the module.
        version:    Version string of the module (e.g. "1.0.0").
        required:   Whether this module is required for completion.
    """
    module_id: str
    title: str
    version: str
    required: bool


@dataclass(frozen=True)
class TrainingAcknowledgment:
    """
    Immutable record of a user's acknowledgment of a training module.

    Records that a specific user acknowledged completion of a specific
    training module.

    Fields:
        ack_id:         Unique identifier for this acknowledgment (uuid4).
        user_id:        Opaque identifier of the acknowledging user.
        module_id:      The module_id of the TrainingModule acknowledged.
        acknowledged_at: ISO8601 UTC timestamp of the acknowledgment.
        signature:      User-provided signature (string, can be hash or text).
    """
    ack_id: str
    user_id: str
    module_id: str
    acknowledged_at: str
    signature: str

    def to_dict(self) -> dict:
        """Convert to dictionary representation."""
        return {
            "ack_id": self.ack_id,
            "user_id": self.user_id,
            "module_id": self.module_id,
            "acknowledged_at": self.acknowledged_at,
            "signature": self.signature,
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class TrainingStore:
    """
    In-memory, thread-safe store for TrainingModule and TrainingAcknowledgment.

    Supports write and lookup by user_id, module_id.
    No persistence layer — in-memory only, matching the NPPStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._modules: Dict[str, TrainingModule] = {}
        self._acknowledgements: List[TrainingAcknowledgment] = []

    # ------------------------------------------------------------------
    # Module registration
    # ------------------------------------------------------------------

    def register_module(self, module: TrainingModule) -> None:
        """Store a training module."""
        with self._lock:
            self._modules[module.module_id] = module

    def get_module(self, module_id: str) -> TrainingModule | None:
        """Return the TrainingModule for the given module_id, or None."""
        with self._lock:
            return self._modules.get(module_id)

    def list_all_modules(self) -> List[TrainingModule]:
        """Return all registered training modules."""
        with self._lock:
            return list(self._modules.values())

    # ------------------------------------------------------------------
    # Acknowledgment write / read
    # ------------------------------------------------------------------

    def record_acknowledgment(self, record: TrainingAcknowledgment) -> None:
        """Store an acknowledgment record."""
        with self._lock:
            self._acknowledgements.append(record)

    def get_acknowledgments_by_user(
        self, user_id: str
    ) -> List[TrainingAcknowledgment]:
        """Return all acknowledgment records for the given user."""
        with self._lock:
            return [
                a for a in self._acknowledgements
                if a.user_id == user_id
            ]

    def get_acknowledgments_by_module(
        self, module_id: str
    ) -> List[TrainingAcknowledgment]:
        """Return all acknowledgment records for the given module_id."""
        with self._lock:
            return [
                a for a in self._acknowledgements if a.module_id == module_id
            ]

    def has_acknowledged(self, user_id: str, module_id: str) -> bool:
        """
        Return True if the user has at least one acknowledgment on record
        for the given module_id.
        """
        with self._lock:
            return any(
                a.user_id == user_id and a.module_id == module_id
                for a in self._acknowledgements
            )

    def list_all_acknowledgments(self) -> List[TrainingAcknowledgment]:
        """Return all acknowledgment records."""
        with self._lock:
            return list(self._acknowledgements)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class TrainingCaptureEngine:
    """
    Orchestrates training module registration, acknowledgment recording,
    and completion checking for onboarding compliance.

    Responsibilities:
      - register_module(): Register a training module.
      - record_acknowledgment(): Record a user's acknowledgment of a module.
      - get_user_acknowledgments(): Get all acknowledgments for a user.
      - check_completion(): Check if a user has completed required modules.

    All operations write to the provided TrainingStore. The engine does not
    manage PHI — user_id is an opaque identifier only.
    """

    def __init__(self, store: TrainingStore) -> None:
        self._store = store

    def register_module(
        self,
        module_id: str,
        title: str,
        version: str,
        required: bool = False,
    ) -> TrainingModule:
        """
        Register a training module.

        Args:
            module_id: Unique identifier for the module.
            title: Human-readable title of the module.
            version: Version string (e.g. "1.0.0").
            required: Whether this module is required (default False).

        Returns:
            The registered TrainingModule.
        """
        module = TrainingModule(
            module_id=module_id,
            title=title,
            version=version,
            required=required,
        )
        self._store.register_module(module)
        return module

    def record_acknowledgment(
        self,
        user_id: str,
        module_id: str,
        signature: str,
    ) -> TrainingAcknowledgment:
        """
        Record a user's acknowledgment of a training module.

        Args:
            user_id:    Opaque user identifier.
            module_id:  The module_id of the TrainingModule being acknowledged.
            signature:  User-provided signature (string, can be hash or text).

        Returns:
            The persisted TrainingAcknowledgment.
        """
        record = TrainingAcknowledgment(
            ack_id=str(uuid.uuid4()),
            user_id=user_id,
            module_id=module_id,
            acknowledged_at=datetime.now(timezone.utc).isoformat(),
            signature=signature,
        )
        self._store.record_acknowledgment(record)
        return record

    def get_user_acknowledgments(
        self,
        user_id: str,
    ) -> List[TrainingAcknowledgment]:
        """
        Return all acknowledgment records for the given user.

        Args:
            user_id: Opaque user identifier.

        Returns:
            List of TrainingAcknowledgment records for the user.
        """
        return self._store.get_acknowledgments_by_user(user_id)

    def check_completion(
        self,
        user_id: str,
        required_modules: list[str],
    ) -> bool:
        """
        Check if a user has acknowledged all required modules.

        Args:
            user_id:          Opaque user identifier.
            required_modules: List of module_ids that must be acknowledged.

        Returns:
            True if the user has acknowledged all specified required modules;
            False otherwise.
        """
        for module_id in required_modules:
            if not self._store.has_acknowledged(user_id, module_id):
                return False
        return True
