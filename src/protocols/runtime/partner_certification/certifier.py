"""
WQ-UNI-493 — OBEXGATE Referral Partner Certification Programme: Certification Engine.

Orchestrates the credential issuance lifecycle: eligibility check, issue,
renew, and revoke.

Authority boundary:
    - NitiLogicStandardProvider provides standards (read-only).
    - OBEXGATE issues PartnerCertification records (REQ-WQ-UNI-493-007).
    - OBEXGATE signs credentials (REQ-WQ-UNI-493-008).
    - Niti Logic does NOT self-issue credentials (REQ-WQ-UNI-493-017).

Liability boundary (REQ-WQ-UNI-493-014):
    - OBEXGATE is liable for credential integrity.
    - Niti Logic is liable for standard correctness and assessment accuracy.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.partner_certification.exceptions import (
    EligibilityError,
    NotFoundError,
    PartnerCertificationError,
)
from src.protocols.runtime.partner_certification.provider import NitiLogicStandardProvider
from src.protocols.runtime.partner_certification.schema import (
    AssessmentRecord,
    CertificationTierDefinition,
    CompetencyRequirement,
    Credential,
    EligibilityResult,
    Partner,
    PartnerCertification,
)
from src.protocols.runtime.partner_certification.signing import PartnerCredentialSigner
from src.protocols.runtime.partner_certification.store import CertificationStore


class CertificationEngine:
    """Orchestrates partner certification lifecycle.

    Eligibility check -> issue -> sign -> store -> verify.

    Takes a CertificationStore, NitiLogicStandardProvider, and
    PartnerCredentialSigner via dependency injection.
    """

    VALID_TIER_CODES = ("ASSOC", "PRACT", "SR_PRACT")

    def __init__(
        self,
        store: CertificationStore,
        provider: NitiLogicStandardProvider,
        signer: PartnerCredentialSigner,
        signing_key_pem: str = "",
    ) -> None:
        self._store = store
        self._provider = provider
        self._signer = signer
        self._signing_key_pem = signing_key_pem

    # ------------------------------------------------------------------
    # Eligibility
    # ------------------------------------------------------------------

    def check_eligibility(self, partner_id: str, tier_code: str) -> EligibilityResult:
        """Check whether a partner meets all requirements for a tier.

        For each CompetencyRequirement in the tier definition, finds the
        latest passing AssessmentRecord for (partner_id, domain_code).
        If any requirement is not satisfied (missing assessment, not passed,
        or expired), eligibility fails (REQ-WQ-UNI-493-010).

        Args:
            partner_id: The partner to check.
            tier_code: The tier to check against.

        Returns:
            EligibilityResult with eligible=True/False and details.
        """
        tier_def = self._provider.get_tier_definition(tier_code)
        if tier_def is None:
            return EligibilityResult(
                eligible=False,
                missing_requirements=[],
                reason=f"Tier definition not found: {tier_code}",
            )

        try:
            partner = self._store.get_partner(partner_id)  # noqa: F841 — used implicitly
        except NotFoundError:
            return EligibilityResult(
                eligible=False,
                missing_requirements=[],
                reason=f"Partner not found: {partner_id}",
            )

        missing: list[CompetencyRequirement] = []
        now = datetime.now(timezone.utc).isoformat()

        for req in tier_def.competency_requirements:
            assessments = self._store.get_assessments(partner_id, req.domain_code)
            # Filter assessments for the requested tier_code
            tier_assessments = [a for a in assessments if a.tier_code == tier_code]

            passing = [
                a
                for a in tier_assessments
                if a.result == "passed"
            ]

            if not passing:
                missing.append(req)
                continue

            # Use the latest passing assessment
            latest = passing[0]

            # Check expiration
            if latest.expires_at is not None and latest.expires_at < now:
                missing.append(req)
                continue

        if missing:
            return EligibilityResult(
                eligible=False,
                missing_requirements=missing,
                reason=f"Missing {len(missing)} required competency/competencies for tier {tier_code}",
            )

        return EligibilityResult(
            eligible=True,
            missing_requirements=[],
            reason=f"Partner meets all requirements for tier {tier_code}",
        )

    # ------------------------------------------------------------------
    # Issue
    # ------------------------------------------------------------------

    def issue_certification(
        self, partner_id: str, tier_code: str
    ) -> tuple[PartnerCertification, Credential]:
        """Issue a new certification and signed credential for a partner.

        Steps:
            1. Check eligibility (raises EligibilityError if not eligible).
            2. Create PartnerCertification record (REQ-WQ-UNI-493-007).
            3. Sign Credential (REQ-WQ-UNI-493-008).
            4. Store both.
            5. Return (PartnerCertification, Credential).

        Args:
            partner_id: The partner to certify.
            tier_code: The certification tier.

        Returns:
            Tuple of (PartnerCertification, Credential).

        Raises:
            EligibilityError: If the partner does not meet requirements.
            NotFoundError: If partner or tier definition not found.
            PartnerCertificationError: On internal errors.
        """
        # Validate tier code
        if tier_code not in self.VALID_TIER_CODES:
            raise PartnerCertificationError(
                f"Invalid tier code: {tier_code}. Must be one of {self.VALID_TIER_CODES}"
            )

        # Check eligibility
        eligibility = self.check_eligibility(partner_id, tier_code)
        if not eligibility.eligible:
            raise EligibilityError(
                f"Partner {partner_id} is not eligible for tier {tier_code}: "
                f"{eligibility.reason}"
            )

        partner = self._store.get_partner(partner_id)
        tier_def = self._provider.get_tier_definition(tier_code)
        if tier_def is None:
            raise NotFoundError(f"Tier definition not found: {tier_code}")

        now = datetime.now(timezone.utc).isoformat()

        from datetime import timedelta

        # Calculate expiration from validity_period_days
        issued_dt = datetime.now(timezone.utc)
        expires_dt = issued_dt + timedelta(days=tier_def.validity_period_days)
        expires_at = expires_dt.isoformat()

        cert = PartnerCertification(
            cert_id=str(uuid.uuid4()),
            partner_id=partner_id,
            tier_code=tier_code,
            tier_definition_version=tier_def.version,
            issued_at=now,
            expires_at=expires_at,
            valid=True,
        )
        self._store.save_certification(cert)

        # Sign credential
        credential = self._signer.sign_credential(cert, partner, self._signing_key_pem)
        self._store.save_credential(credential)

        return (cert, credential)

    # ------------------------------------------------------------------
    # Renew
    # ------------------------------------------------------------------

    def renew_certification(self, cert_id: str) -> tuple[PartnerCertification, Credential]:
        """Renew an existing certification.

        Checks that assessments are still valid, then issues a new
        PartnerCertification with updated expiration and renewed_at set.

        Args:
            cert_id: The certification to renew.

        Returns:
            Tuple of (new PartnerCertification, new Credential).

        Raises:
            NotFoundError: If the certification is not found.
            EligibilityError: If assessments have expired.
        """
        existing = self._store.get_certification(cert_id)

        # Re-check eligibility
        eligibility = self.check_eligibility(existing.partner_id, existing.tier_code)
        if not eligibility.eligible:
            raise EligibilityError(
                f"Cannot renew certification {cert_id}: {eligibility.reason}"
            )

        tier_def = self._provider.get_tier_definition(existing.tier_code)
        if tier_def is None:
            raise NotFoundError(f"Tier definition not found: {existing.tier_code}")

        partner = self._store.get_partner(existing.partner_id)
        now = datetime.now(timezone.utc)

        from datetime import timedelta

        expires_at = (now + timedelta(days=tier_def.validity_period_days)).isoformat()

        new_cert = PartnerCertification(
            cert_id=str(uuid.uuid4()),
            partner_id=existing.partner_id,
            tier_code=existing.tier_code,
            tier_definition_version=existing.tier_definition_version,
            issued_at=now.isoformat(),
            expires_at=expires_at,
            renewed_at=now.isoformat(),
            valid=True,
        )
        self._store.save_certification(new_cert)

        credential = self._signer.sign_credential(new_cert, partner, self._signing_key_pem)
        self._store.save_credential(credential)

        return (new_cert, credential)

    # ------------------------------------------------------------------
    # Revoke
    # ------------------------------------------------------------------

    def revoke_certification(self, cert_id: str, reason: str) -> tuple[PartnerCertification, Credential]:
        """Revoke a certification and issue an updated credential.

        Per ADR-005, revocation creates a NEW frozen PartnerCertification
        with valid=False and a new Credential. The old records remain in
        the store for audit trail purposes (REQ-WQ-UNI-493-012).

        Args:
            cert_id: The certification to revoke.
            reason: Human-readable reason for revocation.

        Returns:
            Tuple of (revoked PartnerCertification, updated Credential).

        Raises:
            NotFoundError: If the certification is not found.
        """
        existing = self._store.get_certification(cert_id)

        now = datetime.now(timezone.utc).isoformat()

        revoked_cert = PartnerCertification(
            cert_id=cert_id,
            partner_id=existing.partner_id,
            tier_code=existing.tier_code,
            tier_definition_version=existing.tier_definition_version,
            issued_at=existing.issued_at,
            expires_at=existing.expires_at,
            renewed_at=existing.renewed_at,
            valid=False,
            revoked_at=now,
            revocation_reason=reason,
        )
        self._store.save_certification(revoked_cert)

        partner = self._store.get_partner(existing.partner_id)

        # Sign a new credential with valid=False to propagate revocation
        credential = self._signer.sign_credential(revoked_cert, partner, self._signing_key_pem)
        self._store.save_credential(credential)

        return (revoked_cert, credential)
