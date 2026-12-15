"""
WQ-UNI-493 — OBEXGATE Referral Partner Certification Programme: Exceptions.

Custom exception hierarchy for the partner certification module.

Liability boundary (REQ-WQ-UNI-493-014):
    - OBEXGATE is liable for credential integrity and verification accuracy.
    - Niti Logic is liable for standard correctness and assessment accuracy.
    - These exceptions cover OBEXGATE-domain failures only.
"""


class PartnerCertificationError(Exception):
    """Base exception for all partner certification operations.

    Raised when a certification operation fails due to an invalid state,
    missing data, or internal error.
    """


class EligibilityError(PartnerCertificationError):
    """Raised when a partner does not meet certification eligibility requirements.

    This indicates one or more required competency domains lack a passing
    assessment, or a previously passing assessment has expired.
    """


class SigningError(PartnerCertificationError):
    """Raised when credential signing or key loading fails.

    Covers Ed25519 key loading failures, signing operation failures, and
    cryptographic errors during credential creation.
    """


class VerificationError(PartnerCertificationError):
    """Raised when credential verification encounters a structural issue.

    Not raised for invalid signatures (those return VerificationResult
    with valid=False). Raised for issues like missing credential data
    or malformed public keys.
    """


class NotFoundError(PartnerCertificationError):
    """Raised when a requested entity (partner, certification, credential)
    is not found in the store.
    """
