"""
WQ-UNI-493 — OBEXGATE Referral Partner Certification Programme: Store.

In-memory, thread-safe store for all partner certification entities.

Provides a pluggable interface (CertificationStore) that can be replaced
with a database-backed implementation in the future while keeping the
same method signatures.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone

from src.protocols.runtime.partner_certification.exceptions import NotFoundError
from src.protocols.runtime.partner_certification.schema import (
    AssessmentRecord,
    CertificationTierDefinition,
    Credential,
    Partner,
    PartnerCertification,
)


class CertificationStore:
    """In-memory, thread-safe store for partner certification entities.

    All operations are thread-safe using an RLock. The store is designed
    as a pluggable interface — a database-backed implementation would
    implement the same method signatures.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._partners: dict[str, Partner] = {}
        self._tier_definitions: dict[str, CertificationTierDefinition] = {}
        self._tier_index: dict[str, str] = {}  # tier_code -> latest version string
        self._assessments: dict[str, AssessmentRecord] = {}
        self._assessments_index: dict[tuple[str, str], list[str]] = {}  # (partner_id, domain_code) -> [assessment_id, ...]
        self._certifications: dict[str, PartnerCertification] = {}
        self._credentials: dict[str, Credential] = {}
        self._credentials_by_cert: dict[str, list[str]] = {}  # cert_id -> [credential_id, ...]

    # ------------------------------------------------------------------
    # Partner
    # ------------------------------------------------------------------

    def save_partner(self, partner: Partner) -> None:
        """Store a partner record."""
        with self._lock:
            self._partners[partner.partner_id] = partner

    def get_partner(self, partner_id: str) -> Partner:
        """Return a partner by ID.

        Raises:
            NotFoundError: If the partner is not found.
        """
        with self._lock:
            partner = self._partners.get(partner_id)
            if partner is None:
                raise NotFoundError(f"Partner not found: {partner_id}")
            return partner

    # ------------------------------------------------------------------
    # Tier Definition
    # ------------------------------------------------------------------

    def save_tier_definition(self, definition: CertificationTierDefinition) -> None:
        """Store a tier definition and update the tier version index."""
        with self._lock:
            key = f"{definition.tier_code}__{definition.version}"
            self._tier_definitions[key] = definition
            # Update the latest active version for this tier_code
            if definition.deprecated_at is None:
                latest_key = self._tier_index.get(definition.tier_code)
                if latest_key is None:
                    self._tier_index[definition.tier_code] = key
                else:
                    existing = self._tier_definitions[latest_key]
                    # Compare versions — higher version wins
                    if definition.version > existing.version:
                        self._tier_index[definition.tier_code] = key

    def get_tier_definition(self, tier_code: str, version: str | None = None) -> CertificationTierDefinition | None:
        """Return a tier definition by code and optional version.

        If version is None, return the latest active (non-deprecated) version.
        Returns None if not found.
        """
        with self._lock:
            if version is not None:
                key = f"{tier_code}__{version}"
                return self._tier_definitions.get(key)
            # Latest active version
            latest_key = self._tier_index.get(tier_code)
            if latest_key is None:
                return None
            definition = self._tier_definitions[latest_key]
            if definition.deprecated_at is not None:  # pragma: no cover — index only stores active
                return None
            return definition

    def get_active_tier_definitions(self) -> list[CertificationTierDefinition]:
        """Return all currently active (non-deprecated) tier definitions."""
        with self._lock:
            result: list[CertificationTierDefinition] = []
            for key in self._tier_index.values():
                definition = self._tier_definitions[key]
                if definition.deprecated_at is None:
                    result.append(definition)
            return result

    # ------------------------------------------------------------------
    # Assessment
    # ------------------------------------------------------------------

    def save_assessment(self, assessment: AssessmentRecord) -> None:
        """Store an assessment record and update the domain index."""
        with self._lock:
            self._assessments[assessment.assessment_id] = assessment
            idx_key = (assessment.partner_id, assessment.domain_code)
            if idx_key not in self._assessments_index:
                self._assessments_index[idx_key] = []
            self._assessments_index[idx_key].append(assessment.assessment_id)

    def get_assessments(self, partner_id: str, domain_code: str) -> list[AssessmentRecord]:
        """Return all assessment records for a partner in a domain.

        Returns newest first (by assessed_at).
        """
        with self._lock:
            idx_key = (partner_id, domain_code)
            ids = self._assessments_index.get(idx_key, [])
            records = [self._assessments[aid] for aid in ids]
            records.sort(key=lambda r: r.assessed_at, reverse=True)
            return records

    # ------------------------------------------------------------------
    # Certification
    # ------------------------------------------------------------------

    def save_certification(self, cert: PartnerCertification) -> None:
        """Store a certification record."""
        with self._lock:
            self._certifications[cert.cert_id] = cert

    def get_certification(self, cert_id: str) -> PartnerCertification:
        """Return a certification by ID.

        Raises:
            NotFoundError: If the certification is not found.
        """
        with self._lock:
            cert = self._certifications.get(cert_id)
            if cert is None:
                raise NotFoundError(f"Certification not found: {cert_id}")
            return cert

    # ------------------------------------------------------------------
    # Credential
    # ------------------------------------------------------------------

    def save_credential(self, credential: Credential) -> None:
        """Store a credential and update the cert index."""
        with self._lock:
            self._credentials[credential.credential_id] = credential
            if credential.cert_id not in self._credentials_by_cert:
                self._credentials_by_cert[credential.cert_id] = []
            self._credentials_by_cert[credential.cert_id].append(credential.credential_id)

    def get_credential(self, credential_id: str) -> Credential:
        """Return a credential by ID.

        Raises:
            NotFoundError: If the credential is not found.
        """
        with self._lock:
            credential = self._credentials.get(credential_id)
            if credential is None:
                raise NotFoundError(f"Credential not found: {credential_id}")
            return credential

    def get_credentials_for_cert(self, cert_id: str) -> list[Credential]:
        """Return all credentials for a certification, newest first."""
        with self._lock:
            ids = self._credentials_by_cert.get(cert_id, [])
            records = [self._credentials[cid] for cid in ids]
            records.sort(key=lambda r: r.issued_at, reverse=True)
            return records
