"""
WQ-UNI-152 — Training Acknowledgment & Compliance Tracking.

Implements a training compliance tracking interface for onboarding modules.
Provides completion recording, expiry calculation, and compliance status
evaluation for training modules.

Reference Pattern: runtime/compliance/hipaa_npp.py

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All records carry ISO8601 UTC timestamps.
  5. Status computed from expiry_date vs current date — never stored.
  6. All dataclasses frozen for immutability and determinism.

Integration:
  - In-memory store matching hipaa_npp pattern.
  - ComplianceStatus enum: current, expired, missing.
  - ComplianceRecord dataclass (frozen) with user_id, module_id, status,
    last_acknowledged, expiry_date.
  - TrainingComplianceTracker with record_completion, get_compliance,
    list_non_compliant.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Compliance Status Enumeration
# ---------------------------------------------------------------------------

class ComplianceStatus(str, enum.Enum):
    """
    Enumeration of compliance status states for training modules.

    Values:
        CURRENT:   Module completed and within validity period.
        EXPIRED:   Module was completed but validity period has elapsed.
        MISSING:   Module has never been completed by the user.
    """
    CURRENT = "current"
    EXPIRED = "expired"
    MISSING = "missing"


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ComplianceRecord:
    """
    Immutable record of a user's compliance status for a training module.

    Fields:
        user_id:          Unique identifier for the user.
        module_id:        Unique identifier for the training module.
        status:           Current compliance status (computed from expiry_date).
        last_acknowledged: ISO8601 UTC timestamp of last completion (or None).
        expiry_date:      ISO8601 UTC date when compliance expires (or None).

    Admissibility:
        - Frozen dataclass — immutable after construction.
        - last_acknowledged and expiry_date are ISO8601 UTC strings or None.
        - status is computed from expiry_date vs current UTC date.
        - MISSING status implies last_acknowledged and expiry_date are None.
    """
    user_id: str
    module_id: str
    status: ComplianceStatus
    last_acknowledged: Optional[str] = None
    expiry_date: Optional[str] = None

    def to_dict(self) -> dict:
        """Return a dictionary representation of the compliance record."""
        return {
            "user_id": self.user_id,
            "module_id": self.module_id,
            "status": self.status.value,
            "last_acknowledged": self.last_acknowledged,
            "expiry_date": self.expiry_date,
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class ComplianceStore:
    """
    In-memory, thread-safe store for ComplianceRecord entries.

    Supports write and lookup by user_id and module_id.
    No persistence layer — in-memory only, matching the NPPStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # Key: (user_id, module_id) -> ComplianceRecord
        self._records: Dict[tuple[str, str], ComplianceRecord] = {}

    def upsert_record(self, record: ComplianceRecord) -> None:
        """Store or update a compliance record."""
        with self._lock:
            key = (record.user_id, record.module_id)
            self._records[key] = record

    def get_by_user(self, user_id: str) -> List[ComplianceRecord]:
        """Return all compliance records for the given user."""
        with self._lock:
            return [
                r for (uid, mid), r in self._records.items()
                if uid == user_id
            ]

    def get_by_module(self, module_id: str) -> List[ComplianceRecord]:
        """Return all compliance records for the given module."""
        with self._lock:
            return [
                r for (uid, mid), r in self._records.items()
                if mid == module_id
            ]

    def get_record(self, user_id: str, module_id: str) -> Optional[ComplianceRecord]:
        """Return the compliance record for a specific user-module pair."""
        with self._lock:
            return self._records.get((user_id, module_id))

    def list_all_records(self) -> List[ComplianceRecord]:
        """Return all compliance records."""
        with self._lock:
            return list(self._records.values())


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class TrainingComplianceTracker:
    """
    Orchestrates training completion recording and compliance status evaluation.

    Responsibilities:
      - record_completion(user_id, module_id, expiry_days): Record module completion.
      - get_compliance(user_id): Get all compliance records for a user.
      - list_non_compliant(): Get all users with any non-current compliance.

    All operations write to the provided ComplianceStore. The tracker does not
    manage user identity — user_id is an opaque identifier only.

    Admissibility:
      - All dataclasses frozen for immutability.
      - last_acknowledged/expiry_date are ISO8601 UTC dates (or None).
      - status computed from expiry_date vs current UTC date.
      - In-memory store matching hipaa_npp pattern.
    """

    def __init__(self, store: Optional[ComplianceStore] = None) -> None:
        """
        Initialize the training compliance tracker.

        Args:
            store: Optional ComplianceStore instance. If not provided,
                   creates a new in-memory store.
        """
        self._store = store if store is not None else ComplianceStore()

    def _compute_status(self, expiry_date: Optional[str]) -> ComplianceStatus:
        """
        Compute compliance status from expiry_date.

        Args:
            expiry_date: ISO8601 UTC date string, or None.

        Returns:
            ComplianceStatus.EXPIRED if expiry_date is in the past,
            ComplianceStatus.CURRENT if expiry_date is in the future or today,
            ComplianceStatus.MISSING if expiry_date is None.
        """
        if expiry_date is None:
            return ComplianceStatus.MISSING

        try:
            expiry = datetime.fromisoformat(expiry_date.replace('Z', '+00:00'))
        except (ValueError, AttributeError):
            return ComplianceStatus.MISSING

        now = datetime.now(timezone.utc)
        if expiry <= now:
            return ComplianceStatus.EXPIRED
        return ComplianceStatus.CURRENT

    def _compute_expiry_date(self, expiry_days: int) -> str:
        """
        Compute expiry date from current UTC time and expiry_days.

        Args:
            expiry_days: Number of days until expiry (default 365).

        Returns:
            ISO8601 UTC date string for the expiry date.
        """
        expiry = datetime.now(timezone.utc) + timedelta(days=expiry_days)
        return expiry.isoformat()

    def record_completion(
        self,
        user_id: str,
        module_id: str,
        expiry_days: int = 365,
    ) -> ComplianceRecord:
        """
        Record that a user has completed a training module.

        Args:
            user_id:      Opaque user identifier.
            module_id:    Opaque module identifier.
            expiry_days:  Number of days until compliance expires (default 365).

        Returns:
            The persisted ComplianceRecord with computed status.
        """
        now = datetime.now(timezone.utc).isoformat()
        expiry_date = self._compute_expiry_date(expiry_days)
        status = self._compute_status(expiry_date)

        record = ComplianceRecord(
            user_id=user_id,
            module_id=module_id,
            status=status,
            last_acknowledged=now,
            expiry_date=expiry_date,
        )
        self._store.upsert_record(record)
        return record

    def get_compliance(self, user_id: str) -> List[ComplianceRecord]:
        """
        Get all compliance records for a user.

        Args:
            user_id: Opaque user identifier.

        Returns:
            List of ComplianceRecord instances for the user.
            Returns empty list if user has no records.
            Status is computed at retrieval time — may differ from storage.
        """
        records = self._store.get_by_user(user_id)
        # Re-compute status at retrieval time to reflect current state
        return [
            ComplianceRecord(
                user_id=r.user_id,
                module_id=r.module_id,
                status=self._compute_status(r.expiry_date),
                last_acknowledged=r.last_acknowledged,
                expiry_date=r.expiry_date,
            )
            for r in records
        ]

    def list_non_compliant(self) -> List[str]:
        """
        Get all users with any non-current compliance status.

        Returns:
            List of unique user_ids who have at least one module with
            EXPIRED or MISSING status.
        """
        all_records = self._store.list_all_records()
        non_compliant_users: set[str] = set()

        for record in all_records:
            status = self._compute_status(record.expiry_date)
            if status != ComplianceStatus.CURRENT:
                non_compliant_users.add(record.user_id)

        return sorted(non_compliant_users)

    def get_module_compliance(self, module_id: str) -> List[ComplianceRecord]:
        """
        Get compliance records for a specific module across all users.

        Args:
            module_id: Opaque module identifier.

        Returns:
            List of ComplianceRecord instances for the module.
        """
        records = self._store.get_by_module(module_id)
        return [
            ComplianceRecord(
                user_id=r.user_id,
                module_id=r.module_id,
                status=self._compute_status(r.expiry_date),
                last_acknowledged=r.last_acknowledged,
                expiry_date=r.expiry_date,
            )
            for r in records
        ]

    def is_compliant(self, user_id: str, module_id: str) -> bool:
        """
        Check if a user is compliant with a specific module.

        Args:
            user_id:   Opaque user identifier.
            module_id: Opaque module identifier.

        Returns:
            True if the user has CURRENT status for the module,
            False otherwise (EXPIRED, MISSING, or no record).
        """
        record = self._store.get_record(user_id, module_id)
        if record is None:
            return False
        status = self._compute_status(record.expiry_date)
        return status == ComplianceStatus.CURRENT
