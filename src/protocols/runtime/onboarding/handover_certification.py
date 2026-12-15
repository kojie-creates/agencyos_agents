"""
WQ-UNI-145 — Handover Certification Engine.

Implements a handover certification interface for system ownership transitions.
Provides certification, revocation, and certificate retrieval for handover events
between roles.

Admissibility rules enforced:
  1. All dataclasses frozen for immutability.
  2. certified_at is ISO8601 UTC timestamp.
  3. Revoke sets valid=False, returns updated certificate.
  4. One active certificate per system_id (latest supersedes).

Integration:
  - Downstream: onboarding gate transitions (WQ-UNI-144).
  - Audit: certification events available for compliance review.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class HandoverCertificationError(ValueError):
    """
    Raised when a handover certification operation fails.

    This includes attempts to revoke non-existent certificates,
    certify with invalid conditions, or retrieve missing certificates.
    """
    pass


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HandoverCertificate:
    """
    Immutable certificate representing a handover event between roles.

    Fields:
        cert_id:      Unique identifier for this certificate (uuid4).
        system_id:    Identifier of the system being handed over.
        from_role:    Role transferring ownership/responsibility.
        to_role:      Role receiving ownership/responsibility.
        conditions:   List of conditions that must be satisfied for handover.
        certified_at: ISO8601 UTC timestamp of certification.
        valid:        True if certificate is active, False if revoked.
    """
    cert_id: str
    system_id: str
    from_role: str
    to_role: str
    conditions: List[str]
    certified_at: str
    valid: bool

    def to_dict(self) -> dict:
        """Return certificate as a dictionary."""
        return {
            "cert_id": self.cert_id,
            "system_id": self.system_id,
            "from_role": self.from_role,
            "to_role": self.to_role,
            "conditions": list(self.conditions),
            "certified_at": self.certified_at,
            "valid": self.valid,
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class HandoverCertificateStore:
    """
    In-memory, thread-safe store for HandoverCertificate records.

    Supports write and lookup by cert_id and system_id.
    Maintains one active certificate per system_id (latest supersedes).
    No persistence layer — in-memory only.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._certificates: Dict[str, HandoverCertificate] = {}
        self._system_index: Dict[str, str] = {}  # system_id -> latest cert_id

    def store_certificate(self, certificate: HandoverCertificate) -> None:
        """
        Store a certificate. If system_id already has an active certificate,
        the new one supersedes it.
        """
        with self._lock:
            self._certificates[certificate.cert_id] = certificate
            if certificate.valid:
                self._system_index[certificate.system_id] = certificate.cert_id

    def get_certificate(self, cert_id: str) -> Optional[HandoverCertificate]:
        """Return certificate by cert_id, or None if not found."""
        with self._lock:
            return self._certificates.get(cert_id)

    def get_active_certificate(self, system_id: str) -> Optional[HandoverCertificate]:
        """
        Return the active certificate for a system_id.
        Returns None if no active certificate exists.
        """
        with self._lock:
            cert_id = self._system_index.get(system_id)
            if cert_id is None:
                return None
            cert = self._certificates.get(cert_id)
            if cert is not None and cert.valid:
                return cert
            return None

    def revoke_certificate(self, cert_id: str) -> Optional[HandoverCertificate]:
        """
        Revoke a certificate by setting valid=False.
        Returns the updated certificate, or None if not found.
        """
        with self._lock:
            cert = self._certificates.get(cert_id)
            if cert is None:
                return None
            if not cert.valid:
                return cert  # Already revoked
            # Create new revoked version
            revoked = HandoverCertificate(
                cert_id=cert.cert_id,
                system_id=cert.system_id,
                from_role=cert.from_role,
                to_role=cert.to_role,
                conditions=list(cert.conditions),
                certified_at=cert.certified_at,
                valid=False,
            )
            self._certificates[cert_id] = revoked
            # Remove from active index if it was the active one
            if self._system_index.get(cert.system_id) == cert_id:
                del self._system_index[cert.system_id]
            return revoked

    def list_all_certificates(self) -> List[HandoverCertificate]:
        """Return all certificates."""
        with self._lock:
            return list(self._certificates.values())


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class HandoverCertificationEngine:
    """
    Orchestrates handover certification, revocation, and retrieval.

    Responsibilities:
      - certify(): Issue a new handover certificate for a system.
      - revoke(): Revoke an existing certificate.
      - get_certificate(): Retrieve the active certificate for a system.

    All operations write to the provided HandoverCertificateStore.
    One active certificate per system_id — latest supersedes previous.
    """

    def __init__(self, store: HandoverCertificateStore) -> None:
        self._store = store

    def certify(
        self,
        system_id: str,
        from_role: str,
        to_role: str,
        conditions: List[str],
    ) -> HandoverCertificate:
        """
        Issue a new handover certificate.

        Args:
            system_id:   Identifier of the system being handed over.
            from_role:   Role transferring ownership/responsibility.
            to_role:     Role receiving ownership/responsibility.
            conditions:  List of conditions for the handover.

        Returns:
            A new HandoverCertificate with valid=True.

        Note:
            If system_id already has an active certificate, the new one
            supersedes it (previous certificate remains in store but is
            no longer returned by get_certificate).
        """
        cert_id = str(uuid.uuid4())
        certified_at = datetime.now(timezone.utc).isoformat()
        certificate = HandoverCertificate(
            cert_id=cert_id,
            system_id=system_id,
            from_role=from_role,
            to_role=to_role,
            conditions=list(conditions),
            certified_at=certified_at,
            valid=True,
        )
        self._store.store_certificate(certificate)
        return certificate

    def revoke(self, cert_id: str) -> HandoverCertificate:
        """
        Revoke an existing certificate.

        Args:
            cert_id: The certificate identifier to revoke.

        Returns:
            The revoked HandoverCertificate (valid=False).

        Raises:
            HandoverCertificationError: If certificate not found.
        """
        revoked = self._store.revoke_certificate(cert_id)
        if revoked is None:
            raise HandoverCertificationError(
                f"Certificate not found: {cert_id}"
            )
        return revoked

    def get_certificate(self, system_id: str) -> Optional[HandoverCertificate]:
        """
        Retrieve the active certificate for a system.

        Args:
            system_id: The system identifier to look up.

        Returns:
            The active HandoverCertificate, or None if no active certificate.
        """
        return self._store.get_active_certificate(system_id)
