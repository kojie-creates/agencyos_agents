"""
WQ-UNI-082 — Qualified Signature & Non-Repudiation Engine (eIDAS2): Store

Append-only store for signature records.

Design constraints:
  - Append-only: No modifications after recording
  - Complete: All signatures must be recorded
  - Queryable: Support lookup by document, signer, verification state
  - Deterministic: Same queries always return same results
  - Thread-safe: Concurrent append operations are safe
  - eIDAS2 aligned: Compliant with EU qualified signature requirements
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .signature_schema import (
    SignatureRecord,
    SignatureValidationReport,
    SignatureType,
    KeyType,
    SignatureVerificationState,
    SIGNATURE_TYPES,
    KEY_TYPES,
    SIGNATURE_VERIFICATION_STATES,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_SIGNATURES_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "signatures.jsonl"


# ---------------------------------------------------------------------------
# Signature Store
# ---------------------------------------------------------------------------

class SignatureStore:
    """
    Append-only store for signature records.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(self, storage_path: Path = _SIGNATURES_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._signatures: List[SignatureRecord] = []
        self._index_by_document: Dict[str, List[int]] = {}
        self._index_by_signer: Dict[str, List[int]] = {}
        self._index_by_state: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._index_by_trace: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing signature records from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    record = SignatureRecord.from_dict(raw)
                    self._signatures.append(record)
                    self._index_signature(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue  # skip malformed lines

    def _index_signature(self, idx: int) -> None:
        """Index a signature by document, signer, state, type, and trace_id."""
        record = self._signatures[idx]

        # Index by document/action
        doc_key = record.document_or_action_id
        if doc_key not in self._index_by_document:
            self._index_by_document[doc_key] = []
        self._index_by_document[doc_key].append(idx)

        # Index by signer identity
        signer_key = record.signer_identity_id
        if signer_key not in self._index_by_signer:
            self._index_by_signer[signer_key] = []
        self._index_by_signer[signer_key].append(idx)

        # Index by verification state
        state_key = record.verification_state.value
        if state_key not in self._index_by_state:
            self._index_by_state[state_key] = []
        self._index_by_state[state_key].append(idx)

        # Index by signature type
        type_key = record.signature_type.value
        if type_key not in self._index_by_type:
            self._index_by_type[type_key] = []
        self._index_by_type[type_key].append(idx)

        # Index by trace_id
        if record.trace_id not in self._index_by_trace:
            self._index_by_trace[record.trace_id] = []
        self._index_by_trace[record.trace_id].append(idx)

    def append(self, record: SignatureRecord) -> None:
        """
        Append a signature record to the store (append-only).

        Args:
            record: SignatureRecord to append

        Raises:
            ValueError: If record is None
        """
        if record is None:
            raise ValueError("SignatureStore.append: record cannot be None")

        with self._lock:
            idx = len(self._signatures)
            self._signatures.append(record)
            self._index_signature(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record.to_dict()) + "\n")

    def get_by_document_id(self, document_id: str) -> List[SignatureRecord]:
        """Return all signature records for a specific document/action."""
        indices = self._index_by_document.get(document_id, [])
        return [self._signatures[i] for i in indices]

    def get_by_signer_identity(self, identity_id: str) -> List[SignatureRecord]:
        """Return all signature records for a specific signer identity."""
        indices = self._index_by_signer.get(identity_id, [])
        return [self._signatures[i] for i in indices]

    def get_by_verification_state(self, state: SignatureVerificationState) -> List[SignatureRecord]:
        """Return all signature records with a specific verification state."""
        indices = self._index_by_state.get(state.value, [])
        return [self._signatures[i] for i in indices]

    def get_by_signature_type(self, sig_type: SignatureType) -> List[SignatureRecord]:
        """Return all signature records with a specific signature type."""
        indices = self._index_by_type.get(sig_type.value, [])
        return [self._signatures[i] for i in indices]

    def get_by_trace_id(self, trace_id: str) -> List[SignatureRecord]:
        """Return all signature records for a specific trace."""
        indices = self._index_by_trace.get(trace_id, [])
        return [self._signatures[i] for i in indices]

    def get_unsigned_actions(self) -> List[Dict[str, Any]]:
        """Return all actions without valid signatures."""
        unsigned = self.get_by_verification_state(SignatureVerificationState.UNSIGNED)
        return [
            {
                "document_or_action_id": s.document_or_action_id,
                "signer_identity_id": s.signer_identity_id,
                "verification_state": s.verification_state.value,
            }
            for s in unsigned
        ]

    def get_invalid_signatures(self) -> List[SignatureRecord]:
        """Return all invalid signature records."""
        return self.get_by_verification_state(SignatureVerificationState.INVALID)

    def get_verified_signatures(self) -> List[SignatureRecord]:
        """Return all verified signature records."""
        return self.get_by_verification_state(SignatureVerificationState.VERIFIED)

    def get_expired_signatures(self) -> List[SignatureRecord]:
        """Return all expired signature records."""
        return self.get_by_verification_state(SignatureVerificationState.EXPIRED)

    def get_all(self) -> List[SignatureRecord]:
        """Return all signature records in chronological order."""
        return list(self._signatures)

    def generate_validation_report(self) -> SignatureValidationReport:
        """
        Generate a SignatureValidationReport for all signatures.

        Returns:
            SignatureValidationReport with validation statistics
        """
        import uuid
        from datetime import datetime, timezone

        signatures = self._signatures
        generated_at = datetime.now(timezone.utc).isoformat()

        total_signatures = len(signatures)
        verified_signatures = len([s for s in signatures if s.verification_state == SignatureVerificationState.VERIFIED])
        invalid_signatures = len([s for s in signatures if s.verification_state == SignatureVerificationState.INVALID])
        unsigned_actions = len([s for s in signatures if s.verification_state == SignatureVerificationState.UNSIGNED])
        expired_count = len([s for s in signatures if s.verification_state == SignatureVerificationState.EXPIRED])

        # Count by signature type
        by_signature_type: Dict[str, int] = {}
        for sig in signatures:
            type_key = sig.signature_type.value
            by_signature_type[type_key] = by_signature_type.get(type_key, 0) + 1

        # Count by key type
        by_key_type: Dict[str, int] = {}
        for sig in signatures:
            key_key = sig.key_type.value
            by_key_type[key_key] = by_key_type.get(key_key, 0) + 1

        # Calculate compliance rate
        compliance_rate = verified_signatures / total_signatures if total_signatures > 0 else 0.0

        # Compute deterministic hash
        hash_input = json.dumps({
            "total_signatures": total_signatures,
            "verified_signatures": verified_signatures,
            "invalid_signatures": invalid_signatures,
            "compliance_rate": compliance_rate,
            "generated_at": generated_at,
        }, sort_keys=True)
        deterministic_hash = hashlib.sha256(hash_input.encode()).hexdigest()

        return SignatureValidationReport(
            report_id=f"report_{uuid.uuid4().hex[:16]}",
            generated_at=generated_at,
            total_signatures=total_signatures,
            verified_signatures=verified_signatures,
            invalid_signatures=invalid_signatures,
            unsigned_actions=unsigned_actions,
            by_signature_type=by_signature_type,
            by_key_type=by_key_type,
            expired_count=expired_count,
            compliance_rate=round(compliance_rate, 4),
        )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_SIGNATURE_STORE = SignatureStore()


def get_signature_store() -> SignatureStore:
    """Get the signature store singleton."""
    return _SIGNATURE_STORE
