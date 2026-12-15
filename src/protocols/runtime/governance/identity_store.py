"""
WQ-UNI-081 — Digital Identity & Trust Binding Engine (eIDAS2): Store

Append-only store for identity binding records.

Design constraints:
  - Append-only: No modifications after recording
  - Complete: All identity bindings must be recorded
  - Queryable: Support lookup by identity_id, trust_level, verification_state
  - Deterministic: Same queries always return same results
  - Thread-safe: Concurrent append operations are safe
  - eIDAS2 aligned: Compliant with EU Digital Identity requirements
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .identity_schema import (
    IdentityBindingRecord,
    IdentityCoverageReport,
    IdentityType,
    TrustLevel,
    VerificationState,
    BINDING_TYPES,
    TRUST_LEVELS,
    VERIFICATION_STATES,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_IDENTITY_BINDINGS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "identity_bindings.jsonl"


# ---------------------------------------------------------------------------
# Identity Store
# ---------------------------------------------------------------------------

class IdentityStore:
    """
    Append-only store for identity binding records.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(self, storage_path: Path = _IDENTITY_BINDINGS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._bindings: List[IdentityBindingRecord] = []
        self._index_by_identity: Dict[str, List[int]] = {}
        self._index_by_trust: Dict[str, List[int]] = {}
        self._index_by_state: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._index_by_trace: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing binding records from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    record = IdentityBindingRecord.from_dict(raw)
                    self._bindings.append(record)
                    self._index_binding(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue  # skip malformed lines

    def _index_binding(self, idx: int) -> None:
        """Index a binding by identity_id, trust_level, verification_state, binding_type, and trace_id."""
        record = self._bindings[idx]

        # Index by identity
        if record.identity_id not in self._index_by_identity:
            self._index_by_identity[record.identity_id] = []
        self._index_by_identity[record.identity_id].append(idx)

        # Index by trust level
        trust_key = record.trust_level.value
        if trust_key not in self._index_by_trust:
            self._index_by_trust[trust_key] = []
        self._index_by_trust[trust_key].append(idx)

        # Index by verification state
        state_key = record.verification_state.value
        if state_key not in self._index_by_state:
            self._index_by_state[state_key] = []
        self._index_by_state[state_key].append(idx)

        # Index by identity type
        type_key = record.identity_type.value
        if type_key not in self._index_by_type:
            self._index_by_type[type_key] = []
        self._index_by_type[type_key].append(idx)

        # Index by trace_id
        if record.trace_id not in self._index_by_trace:
            self._index_by_trace[record.trace_id] = []
        self._index_by_trace[record.trace_id].append(idx)

    def append(self, record: IdentityBindingRecord) -> None:
        """
        Append a binding record to the store (append-only).

        Args:
            record: IdentityBindingRecord to append

        Raises:
            ValueError: If record is None
        """
        if record is None:
            raise ValueError("IdentityStore.append: record cannot be None")

        with self._lock:
            idx = len(self._bindings)
            self._bindings.append(record)
            self._index_binding(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record.to_dict()) + "\n")

    def get_by_identity_id(self, identity_id: str) -> List[IdentityBindingRecord]:
        """Return all binding records for a specific identity."""
        indices = self._index_by_identity.get(identity_id, [])
        return [self._bindings[i] for i in indices]

    def get_by_trust_level(self, level: TrustLevel) -> List[IdentityBindingRecord]:
        """Return all binding records with a specific trust level."""
        indices = self._index_by_trust.get(level.value, [])
        return [self._bindings[i] for i in indices]

    def get_by_verification_state(self, state: VerificationState) -> List[IdentityBindingRecord]:
        """Return all binding records with a specific verification state."""
        indices = self._index_by_state.get(state.value, [])
        return [self._bindings[i] for i in indices]

    def get_by_identity_type(self, identity_type: IdentityType) -> List[IdentityBindingRecord]:
        """Return all binding records with a specific identity type."""
        indices = self._index_by_type.get(identity_type.value, [])
        return [self._bindings[i] for i in indices]

    def get_by_trace_id(self, trace_id: str) -> List[IdentityBindingRecord]:
        """Return all binding records for a specific trace."""
        indices = self._index_by_trace.get(trace_id, [])
        return [self._bindings[i] for i in indices]

    def get_unverified_bindings(self) -> List[IdentityBindingRecord]:
        """Return all unverified binding records."""
        return self.get_by_verification_state(VerificationState.UNVERIFIED)

    def get_expired_bindings(self) -> List[IdentityBindingRecord]:
        """Return all expired binding records."""
        return self.get_by_verification_state(VerificationState.EXPIRED)

    def get_revoked_bindings(self) -> List[IdentityBindingRecord]:
        """Return all revoked binding records."""
        return self.get_by_verification_state(VerificationState.REVOKED)

    def get_verified_bindings(self) -> List[IdentityBindingRecord]:
        """Return all verified binding records."""
        return self.get_by_verification_state(VerificationState.VERIFIED)

    def get_all(self) -> List[IdentityBindingRecord]:
        """Return all binding records in chronological order."""
        return list(self._bindings)

    def generate_coverage_report(self) -> IdentityCoverageReport:
        """
        Generate an IdentityCoverageReport for all bindings.

        Returns:
            IdentityCoverageReport with coverage statistics
        """
        import uuid
        from datetime import datetime, timezone

        bindings = self._bindings
        generated_at = datetime.now(timezone.utc).isoformat()

        total_bindings = len(bindings)
        verified_bindings = len([b for b in bindings if b.verification_state == VerificationState.VERIFIED])
        unverified_bindings = len([b for b in bindings if b.verification_state == VerificationState.UNVERIFIED])
        expired_count = len([b for b in bindings if b.verification_state == VerificationState.EXPIRED])
        revoked_count = len([b for b in bindings if b.verification_state == VerificationState.REVOKED])

        # Count by identity type
        by_identity_type: Dict[str, int] = {}
        for binding in bindings:
            type_key = binding.identity_type.value
            by_identity_type[type_key] = by_identity_type.get(type_key, 0) + 1

        # Count by trust level
        by_trust_level: Dict[str, int] = {}
        for binding in bindings:
            trust_key = binding.trust_level.value
            by_trust_level[trust_key] = by_trust_level.get(trust_key, 0) + 1

        # Calculate compliance rate
        compliance_rate = verified_bindings / total_bindings if total_bindings > 0 else 0.0

        # Compute deterministic hash
        hash_input = json.dumps({
            "total_bindings": total_bindings,
            "verified_bindings": verified_bindings,
            "unverified_bindings": unverified_bindings,
            "compliance_rate": compliance_rate,
            "generated_at": generated_at,
        }, sort_keys=True)
        deterministic_hash = hashlib.sha256(hash_input.encode()).hexdigest()

        return IdentityCoverageReport(
            report_id=f"report_{uuid.uuid4().hex[:16]}",
            generated_at=generated_at,
            total_bindings=total_bindings,
            verified_bindings=verified_bindings,
            unverified_bindings=unverified_bindings,
            by_identity_type=by_identity_type,
            by_trust_level=by_trust_level,
            expired_count=expired_count,
            revoked_count=revoked_count,
            compliance_rate=round(compliance_rate, 4),
        )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_IDENTITY_STORE = IdentityStore()


def get_identity_store() -> IdentityStore:
    """Get the identity store singleton."""
    return _IDENTITY_STORE
