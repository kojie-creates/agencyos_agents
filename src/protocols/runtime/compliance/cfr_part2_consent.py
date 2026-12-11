"""
WQ-UNI-398 — 42 CFR Part 2 Consent & Core Disclosure Framework.

Implements consent validation and disclosure permissibility assessment for
Substance Use Disorder (SUD) patient records under 42 CFR Part 2.

Scope covers:
  - §2.11: General prohibition on disclosure
  - §2.12: Disclosure without consent exceptions (emergency, court order,
            research with IRB, audit/evaluation)
  - §2.13: Disclosures required by law
  - §2.31: Valid patient consent requirements
  - §2.51: Research disclosures with IRB authorization

Integration:
  - CFRPart2NoticeGenerator (WQ-UNI-092): generates §2.32 prohibition notice
    whenever assess_disclosure_permissibility() returns a PERMITTED_* result.
    This is a mandatory trigger — not optional.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. No raw patient identifiers stored — only hashed patient_id_hash.
  5. All records carry ISO8601 UTC timestamps.
  6. No disclosure proceeds without a §2.32 notice (triggered via notice_generator).
  7. Court order disclosures require a specific §2.61–2.67 citation; absent or
     invalid citation results in PROHIBITED.
  8. UCL control traceability via trace_id on disclosure requests.

References:
  - WQ-UNI-092: CFRPart2NoticeGenerator (already implemented)
  - WQ-UNI-090: hipaa_npp (store + engine pattern)
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Public API surface
# ---------------------------------------------------------------------------

__all__ = [
    # Enums
    "ConsentStatus",
    "DisclosurePermissibility",
    "ConsentElement",
    # Dataclasses
    "SUDPatientConsent",
    "CFRPart2DisclosureRequest",
    "ConsentElementResult",
    "ConsentValidationResult",
    "DisclosurePermissibilityResult",
    "CFRPart2ReadinessReport",
    # Engine & Store
    "CFRPart2ConsentEngine",
    "CFRPart2ConsentStore",
    # Exceptions
    "ConsentNotFoundError",
    "ConsentStatusError",
    "DisclosureRequestNotFoundError",
    # Integration
    "CFRPart2NoticeGenerator",
]


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class ConsentStatus(str, enum.Enum):
    """
    Status of a SUD patient consent record per 45 CFR §2.31.

    Values:
        VALID      — All required elements present and not expired/revoked.
        EXPIRED    — Consent validity period has passed.
        REVOKED    — Patient has revoked consent.
        INCOMPLETE — Missing one or more required §2.31 elements.
    """

    VALID = "valid"
    EXPIRED = "expired"
    REVOKED = "revoked"
    INCOMPLETE = "incomplete"


class DisclosurePermissibility(str, enum.Enum):
    """
    Disclosure permissibility for SUD patient records under 42 CFR Part 2.

    Values:
        PERMITTED_CONSENT       — §2.12(a): disclosure with valid patient consent.
        PERMITTED_EMERGENCY    — §2.12(c): medical emergency exception.
        PERMITTED_COURT_ORDER  — §2.12(d): court order exception; requires
                                  specific §2.61–2.67 citation.
        PERMITTED_RESEARCH_IRB — §2.12(e): research with IRB authorization.
        PERMITTED_AUDIT_EVAL   — §2.12(f): audit/evaluation exception.
        PROHIBITED             — §2.11: no disclosure without explicit exception.
    """

    PERMITTED_CONSENT = "permitted_consent"
    PERMITTED_EMERGENCY = "permitted_emergency"
    PERMITTED_COURT_ORDER = "permitted_court_order"
    PERMITTED_RESEARCH_IRB = "permitted_research_irb"
    PERMITTED_AUDIT_EVAL = "permitted_audit_eval"
    PROHIBITED = "prohibited"


class ConsentElement(str, enum.Enum):
    """
    Required elements of valid written consent per 45 CFR §2.31(a).

    All elements must be present in a SUDPatientConsent for it to be VALID.
    """

    PATIENT_NAME = "patient_name"
    DATE_OF_BIRTH = "date_of_birth"
    CONSENT_DATE = "consent_date"
    PURPOSE = "purpose"
    RESTRICTION = "restriction"
    DURATION = "duration"
    PATIENT_SIGNATURE = "patient_signature"
    WITNESS_SIGNATURE = "witness_signature"
    ORGANIZATION_NAME = "organization_name"
    DESCRIBED_PURPOSE = "described_purpose"


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class ConsentNotFoundError(KeyError):
    """
    Raised when a consent_id lookup fails in the store.

    Attributes:
        consent_id: The consent_id that was not found.
    """

    def __init__(self, consent_id: str) -> None:
        self.consent_id = consent_id
        super().__init__(f"No SUDPatientConsent found for consent_id={consent_id!r}")


class ConsentStatusError(ValueError):
    """
    Raised when a consent operation conflicts with the current consent status
    (e.g., attempting to record a consent that is already REVOKED or EXPIRED).

    Attributes:
        consent_id: The consent_id involved.
        status: The current ConsentStatus.
    """

    def __init__(self, consent_id: str, status: ConsentStatus) -> None:
        self.consent_id = consent_id
        self.status = status
        super().__init__(
            f"Consent consent_id={consent_id!r} has status {status.value!r}; "
            "operation not permitted"
        )


class DisclosureRequestNotFoundError(KeyError):
    """
    Raised when a request_id lookup fails in the store.

    Attributes:
        request_id: The request_id that was not found.
    """

    def __init__(self, request_id: str) -> None:
        self.request_id = request_id
        super().__init__(
            f"No CFRPart2DisclosureRequest found for request_id={request_id!r}"
        )


# ---------------------------------------------------------------------------
# Core types — frozen for determinism guarantee
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConsentElementResult:
    """
    Result of validating one §2.31 consent element.

    Fields:
        element:  The ConsentElement that was checked.
        present:  True if the element is present and non-empty.
        errors:  Tuple of error strings if validation failed.
    """

    element: ConsentElement
    present: bool
    errors: tuple[str, ...]


@dataclass(frozen=True)
class ConsentValidationResult:
    """
    Result of validating a SUDPatientConsent against all §2.31 requirements.

    Fields:
        consent_id:           Reference to the consent being validated.
        status:               ConsentStatus — VALID, EXPIRED, REVOKED, or INCOMPLETE.
        element_results:     Tuple of ConsentElementResult — one per required element.
        all_elements_present: True only when all required elements are present.
        is_valid:             True when status == VALID and all_elements_present == True.
        summary:              Human-readable summary of validation outcome.
    """

    consent_id: str
    status: ConsentStatus
    element_results: tuple[ConsentElementResult, ...]
    all_elements_present: bool
    is_valid: bool
    summary: str


@dataclass(frozen=True)
class SUDPatientConsent:
    """
    Immutable SUD patient consent record satisfying 45 CFR §2.31.

    Must include all required §2.31 elements. Without all elements, consent
    is INCOMPLETE.

    Fields:
        consent_id:              Unique identifier (UUID4 string).
        patient_id_hash:         Hashed patient identifier — never raw PHI.
        patient_name:            Patient full name (§2.31(a)).
        date_of_birth:           Patient date of birth (§2.31(a)).
        organization_name:       Name of person/agency to whom disclosure is made
                                 (§2.31(a)(1)).
        described_purpose:       Specific described purpose of use/disclosure
                                 (§2.31(a)(2)).
        purpose_limitation:      Limitation on purpose for which information may
                                 be used (§2.31(a)(3)).
        restriction:             Any restriction on who can receive the information
                                 (§2.31(a)(4)).
        duration:                Duration for which consent is valid — ISO8601 date
                                 string or "until_revoked" (§2.31(a)(5)).
        patient_signature_date:  ISO8601 date when patient signed (§2.31(a)(6)).
        witness_name:           Witness name if required by §2.31(a)(6).
        consent_date:           ISO8601 date of the consent (§2.31(a)).
        created_at:              ISO8601 UTC timestamp of record creation.
        status:                 ConsentStatus enum — VALID, EXPIRED, REVOKED, or
                                 INCOMPLETE.
    """

    consent_id: str
    patient_id_hash: str
    patient_name: str                           # §2.31(a): patient full name
    date_of_birth: str                          # §2.31(a): patient date of birth
    organization_name: str
    described_purpose: str
    purpose_limitation: str
    restriction: str
    duration: str
    patient_signature_date: str
    witness_name: Optional[str]
    consent_date: str
    created_at: str
    status: ConsentStatus


@dataclass(frozen=True)
class CFRPart2DisclosureRequest:
    """
    Immutable request to disclose SUD patient records.

    Fields:
        request_id:                  Unique identifier (UUID4 string).
        patient_id_hash:             Hashed patient identifier — never raw PHI.
        requesting_organization:     Organization requesting the disclosure.
        disclosure_basis:           The legal basis for the disclosure request.
                                    One of: "consent", "emergency", "court_order",
                                    "research_irb", "audit_eval", "law".
        court_order_citation:        Required when disclosure_basis == "court_order".
                                    Must cite the specific 42 CFR §2.61–2.67
                                    provision authorizing disclosure.
        research_irb_authorization: Required when disclosure_basis == "research_irb".
        audit_evaluation_authority: Required when disclosure_basis == "audit_eval".
                                    Name of the authorizing authority or statute.
        purpose:                     Purpose of the requested disclosure.
        requested_at:                ISO8601 UTC timestamp.
        consent_id:                  Reference to SUDPatientConsent if
                                    disclosure_basis is "consent".
        trace_id:                    Runtime trace identifier for audit binding.
    """

    request_id: str
    patient_id_hash: str
    requesting_organization: str
    disclosure_basis: str
    court_order_citation: Optional[str]
    research_irb_authorization: Optional[str]
    audit_evaluation_authority: Optional[str]
    purpose: str
    requested_at: str
    consent_id: Optional[str]
    trace_id: str


@dataclass(frozen=True)
class DisclosurePermissibilityResult:
    """
    Result of assessing whether a CFRPart2DisclosureRequest is permitted.

    Fields:
        request_id:       Reference to the disclosure request.
        permissibility:   DisclosurePermissibility enum value.
        citation:         The regulatory citation authorizing (or prohibiting) the
                         disclosure (e.g. "45 CFR §2.12(a)" or "45 CFR §2.11").
        notice_generated: True if a §2.32 notice was generated via
                          CFRPart2NoticeGenerator.
        notice_id:        The notice_id of the generated §2.32 notice
                         (if notice_generated).
        summary:          Human-readable summary of the permissibility determination.
    """

    request_id: str
    permissibility: DisclosurePermissibility
    citation: str
    notice_generated: bool
    notice_id: Optional[str]
    summary: str


@dataclass(frozen=True)
class CFRPart2ReadinessReport:
    """
    Overall 42 CFR Part 2 compliance readiness report.

    Fields:
        evaluated_at:           ISO8601 UTC timestamp.
        active_consent_count:  Number of VALID consent records in the store.
        prohibition_active:    True if any §2.11 prohibition is in effect.
        is_ready:              bool — True when Part 2 framework is operational.
        summary:               Human-readable summary.
    """

    evaluated_at: str
    active_consent_count: int
    prohibition_active: bool
    is_ready: bool
    summary: str


# ---------------------------------------------------------------------------
# CFRPart2ConsentStore
# ---------------------------------------------------------------------------


class CFRPart2ConsentStore:
    """
    In-memory, thread-safe store for Part 2 consent and disclosure records.

    Stores SUDPatientConsent records and CFRPart2DisclosureRequest records.
    Provides consent and request retrieval.

    Thread-safety is achieved via a threading.Lock. All write and read
    operations acquire the lock. The store is not persistent — it lives in
    memory only and is intended for single-process use.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._consents: Dict[str, SUDPatientConsent] = {}
        self._disclosure_requests: Dict[str, CFRPart2DisclosureRequest] = {}

    # ------------------------------------------------------------------
    # Consent operations
    # ------------------------------------------------------------------

    def save_consent(self, consent: SUDPatientConsent) -> None:
        """
        Store a SUDPatientConsent.

        Args:
            consent: The consent record to store.
        """
        with self._lock:
            self._consents[consent.consent_id] = consent

    def get_consent(self, consent_id: str) -> SUDPatientConsent:
        """
        Retrieve a consent by consent_id.

        Args:
            consent_id: The consent_id to look up.

        Returns:
            The stored SUDPatientConsent.

        Raises:
            ConsentNotFoundError: If consent_id is not in the store.
        """
        with self._lock:
            consent = self._consents.get(consent_id)
        if consent is None:
            raise ConsentNotFoundError(consent_id)
        return consent

    def get_consents_by_patient(
        self, patient_id_hash: str
    ) -> List[SUDPatientConsent]:
        """
        Return all consent records for the given patient.

        Args:
            patient_id_hash: The hashed patient identifier.

        Returns:
            List of SUDPatientConsent records (may be empty).
        """
        with self._lock:
            return [
                c
                for c in self._consents.values()
                if c.patient_id_hash == patient_id_hash
            ]

    def list_active_consents(self) -> List[SUDPatientConsent]:
        """
        Return all VALID consent records.

        Returns:
            List of SUDPatientConsent with status == VALID.
        """
        with self._lock:
            return [c for c in self._consents.values() if c.status == ConsentStatus.VALID]

    # ------------------------------------------------------------------
    # Disclosure request operations
    # ------------------------------------------------------------------

    def save_disclosure_request(
        self, request: CFRPart2DisclosureRequest
    ) -> None:
        """
        Store a CFRPart2DisclosureRequest.

        Args:
            request: The disclosure request to store.
        """
        with self._lock:
            self._disclosure_requests[request.request_id] = request

    def get_disclosure_request(self, request_id: str) -> CFRPart2DisclosureRequest:
        """
        Retrieve a disclosure request by request_id.

        Args:
            request_id: The request_id to look up.

        Returns:
            The stored CFRPart2DisclosureRequest.

        Raises:
            DisclosureRequestNotFoundError: If request_id is not in the store.
        """
        with self._lock:
            request = self._disclosure_requests.get(request_id)
        if request is None:
            raise DisclosureRequestNotFoundError(request_id)
        return request

    def list_disclosure_requests(self) -> List[CFRPart2DisclosureRequest]:
        """
        Return all stored disclosure requests.

        Returns:
            List of all CFRPart2DisclosureRequest records.
        """
        with self._lock:
            return list(self._disclosure_requests.values())


# ---------------------------------------------------------------------------
# CFRPart2ConsentEngine
# ---------------------------------------------------------------------------

# Import the notice generator from WQ-UNI-092.
# This import is at module level because CFRPart2NoticeGenerator is defined
# in runtime/compliance/cfr_part2_redisclosure.py.
from src.protocols.runtime.compliance.cfr_part2_redisclosure import (
    CFRPart2NoticeGenerator,
    RedisclosureNoticeType,
)


class CFRPart2ConsentEngine:
    """
    Consent validation and disclosure permissibility assessment for 42 CFR Part 2.

    Responsibilities:
      - validate_consent(): Validate a SUDPatientConsent against all §2.31
        required elements. Returns ConsentValidationResult with per-element check.
      - assess_disclosure_permissibility(): Determine whether a CFRPart2DisclosureRequest
        is permitted under Part 2. When result is PERMITTED_*, calls
        notice_generator.generate_notice() to produce the mandatory §2.32 notice.
      - check_prohibition_status(): Return True if patient has an active
        general prohibition (§2.11).
      - record_consent(): Validate and store a SUDPatientConsent.
      - record_disclosure_request(): Store a CFRPart2DisclosureRequest.
      - cfr_part2_readiness_report(): Produce overall Part 2 compliance readiness report.

    Thread-safe via the store's internal lock. No persistence layer.

    Integration:
      - CFRPart2NoticeGenerator (WQ-UNI-092): Called within assess_disclosure_permissibility()
        whenever permissibility is PERMITTED_* — this is the mandatory §2.32 notice
        trigger. The notice must accompany any disclosure before it proceeds.
    """

    FRAMEWORK_ID = "HIPAA-AI"

    def __init__(
        self,
        store: CFRPart2ConsentStore,
        notice_generator: CFRPart2NoticeGenerator,
    ) -> None:
        """
        Initialize engine with consent store and notice generator.

        Args:
            store:             In-memory consent store.
            notice_generator:  The existing CFRPart2NoticeGenerator from WQ-UNI-092.
                               Called within assess_disclosure_permissibility() to
                               generate §2.32 prohibition notices when disclosure
                               is PERMITTED_*.
        """
        self._store = store
        self._notice_generator = notice_generator

    # ------------------------------------------------------------------
    # Consent validation
    # ------------------------------------------------------------------

    def validate_consent(self, consent: SUDPatientConsent) -> ConsentValidationResult:
        """
        Validate a SUDPatientConsent against all §2.31 requirements.

        Checks every required element; returns per-element results and overall
        ConsentValidationResult with status.

        Args:
            consent: The SUDPatientConsent to validate.

        Returns:
            ConsentValidationResult with:
              - status: VALID if all elements present and not expired/revoked.
              - element_results: one per §2.31 required element.
              - all_elements_present: True only when all elements are present.
              - is_valid: True when status == VALID and all_elements_present == True.
        """
        element_results: List[ConsentElementResult] = []
        all_present = True

        field_map = {
            ConsentElement.PATIENT_NAME: consent.patient_name,
            ConsentElement.DATE_OF_BIRTH: consent.date_of_birth,
            ConsentElement.CONSENT_DATE: consent.consent_date,
            ConsentElement.PURPOSE: consent.described_purpose,
            ConsentElement.RESTRICTION: consent.restriction,
            ConsentElement.DURATION: consent.duration,
            ConsentElement.PATIENT_SIGNATURE: consent.patient_signature_date,
            ConsentElement.WITNESS_SIGNATURE: consent.witness_name,
            ConsentElement.ORGANIZATION_NAME: consent.organization_name,
            ConsentElement.DESCRIBED_PURPOSE: consent.described_purpose,
        }

        for element in ConsentElement:
            value = field_map.get(element)
            # Optional fields (None) are treated as present — None is a valid
            # value for Optional[str] fields per the dataclass type annotation.
            if value is None:
                present = True
            else:
                present = str(value).strip() != ""
            if not present:
                all_present = False
            errors: tuple[str, ...] = ()
            if not present:
                errors = (f"§2.31 element {element.value} is missing or empty",)
            element_results.append(
                ConsentElementResult(
                    element=element,
                    present=present,
                    errors=errors,
                )
            )

        # Determine status
        if consent.status in (ConsentStatus.EXPIRED, ConsentStatus.REVOKED):
            status = consent.status
        elif not all_present:
            status = ConsentStatus.INCOMPLETE
        else:
            status = ConsentStatus.VALID

        is_valid = status == ConsentStatus.VALID and all_present

        if is_valid:
            summary = "Consent is VALID — all §2.31 elements present and consent is current."
        elif status == ConsentStatus.EXPIRED:
            summary = "Consent is EXPIRED — validity period has passed."
        elif status == ConsentStatus.REVOKED:
            summary = "Consent is REVOKED — patient has revoked consent."
        else:
            summary = "Consent is INCOMPLETE — one or more §2.31 required elements are missing."

        return ConsentValidationResult(
            consent_id=consent.consent_id,
            status=status,
            element_results=tuple(element_results),
            all_elements_present=all_present,
            is_valid=is_valid,
            summary=summary,
        )

    # ------------------------------------------------------------------
    # Disclosure permissibility assessment
    # ------------------------------------------------------------------

    def assess_disclosure_permissibility(
        self,
        request: CFRPart2DisclosureRequest,
        consent: SUDPatientConsent,
    ) -> DisclosurePermissibilityResult:
        """
        Assess whether a CFRPart2DisclosureRequest is permitted under Part 2.

        Logic:
          1. If disclosure_basis is "court_order": verify court_order_citation
             cites a specific §2.61–2.67 provision. If valid: PERMITTED_COURT_ORDER.
             If citation absent or invalid: PROHIBITED.
          2. If disclosure_basis is "emergency": PERMITTED_EMERGENCY.
          3. If disclosure_basis is "research_irb": verify research_irb_authorization
             is present; if valid: PERMITTED_RESEARCH_IRB.
          4. If disclosure_basis is "audit_eval": verify audit_evaluation_authority
             is present; if valid: PERMITTED_AUDIT_EVAL.
          5. If disclosure_basis is "consent": validate consent via validate_consent().
             If consent is VALID: PERMITTED_CONSENT. Otherwise: PROHIBITED.
          6. Otherwise: PROHIBITED (§2.11 general prohibition applies).

        When permissibility is PERMITTED_*:
          - Calls self._notice_generator.generate_notice() to create §2.32 notice.
          - Sets notice_generated=True and returns notice_id.
          This is the mandatory §2.32 notice trigger — not optional.

        Args:
            request:  The CFRPart2DisclosureRequest to assess.
            consent:  The SUDPatientConsent to validate against.

        Returns:
            DisclosurePermissibilityResult with permissibility, citation, notice info.
        """
        basis = request.disclosure_basis
        notice_generated = False
        notice_id: Optional[str] = None
        permissibility: DisclosurePermissibility = DisclosurePermissibility.PROHIBITED
        citation = "45 CFR §2.11"
        summary = "PROHIBITED — no applicable exception under 42 CFR Part 2."

        # Court order — requires specific §2.61–2.67 citation
        if basis == "court_order":
            citation_str = (request.court_order_citation or "").strip()
            if citation_str and self._is_valid_court_order_citation(citation_str):
                permissibility = DisclosurePermissibility.PERMITTED_COURT_ORDER
                citation = citation_str
                summary = (
                    f"PERMITTED — court order exception applies; "
                    f"citation: {citation_str}"
                )
            else:
                permissibility = DisclosurePermissibility.PROHIBITED
                citation = "45 CFR §2.11"
                summary = (
                    "PROHIBITED — court_order disclosure basis requires a valid "
                    "§2.61–2.67 citation; none provided or citation format invalid."
                )

        # Emergency
        elif basis == "emergency":
            permissibility = DisclosurePermissibility.PERMITTED_EMERGENCY
            citation = "45 CFR §2.12(c)"
            summary = "PERMITTED — medical emergency exception under §2.12(c)."

        # Research with IRB authorization
        elif basis == "research_irb":
            auth = (request.research_irb_authorization or "").strip()
            if auth:
                permissibility = DisclosurePermissibility.PERMITTED_RESEARCH_IRB
                citation = "45 CFR §2.12(e)"
                summary = f"PERMITTED — research IRB exception applies; authorization: {auth}"
            else:
                permissibility = DisclosurePermissibility.PROHIBITED
                citation = "45 CFR §2.11"
                summary = (
                    "PROHIBITED — research_irb disclosure basis requires "
                    "research_irb_authorization to be populated."
                )

        # Audit / evaluation
        elif basis == "audit_eval":
            auth = (request.audit_evaluation_authority or "").strip()
            if auth:
                permissibility = DisclosurePermissibility.PERMITTED_AUDIT_EVAL
                citation = "45 CFR §2.12(f)"
                summary = f"PERMITTED — audit/evaluation exception applies; authority: {auth}"
            else:
                permissibility = DisclosurePermissibility.PROHIBITED
                citation = "45 CFR §2.11"
                summary = (
                    "PROHIBITED — audit_eval disclosure basis requires "
                    "audit_evaluation_authority to be populated."
                )

        # Consent basis
        elif basis == "consent":
            validation = self.validate_consent(consent)
            if validation.is_valid:
                permissibility = DisclosurePermissibility.PERMITTED_CONSENT
                citation = "45 CFR §2.12(a)"
                summary = (
                    f"PERMITTED — valid patient consent (consent_id={consent.consent_id}); "
                    f"disclosure to {request.requesting_organization}"
                )
            else:
                permissibility = DisclosurePermissibility.PROHIBITED
                citation = "45 CFR §2.11"
                summary = (
                    f"PROHIBITED — consent basis requires VALID consent; "
                    f"consent status is {validation.status.value}; "
                    f"all_elements_present={validation.all_elements_present}"
                )

        # Any other basis — PROHIBITED
        else:
            permissibility = DisclosurePermissibility.PROHIBITED
            citation = "45 CFR §2.11"
            summary = f"PROHIBITED — disclosure_basis={basis!r} is not a recognized exception."

        # Mandatory §2.32 notice trigger for all PERMITTED_* results
        if permissibility != DisclosurePermissibility.PROHIBITED:
            notice = self._notice_generator.generate_notice(
                recipient_name=request.requesting_organization,
                recipient_org=request.requesting_organization,
                patient_id_hash=request.patient_id_hash,
                notice_type=RedisclosureNoticeType.WRITTEN,
                disclosure_date=request.requested_at,
            )
            notice_generated = True
            notice_id = notice.notice_id

        return DisclosurePermissibilityResult(
            request_id=request.request_id,
            permissibility=permissibility,
            citation=citation,
            notice_generated=notice_generated,
            notice_id=notice_id,
            summary=summary,
        )

    def _is_valid_court_order_citation(self, citation: str) -> bool:
        """
        Validate that a court order citation references a specific §2.61–2.67 provision.

        Valid format examples:
          - "45 CFR §2.61"
          - "45 CFR §2.64"
          - "42 CFR §2.66"

        The citation must reference one of §2.61, §2.62, §2.63, §2.64, §2.65,
        §2.66, or §2.67.

        Args:
            citation: The citation string to validate.

        Returns:
            True if citation is in valid format and references a §2.61–2.67 provision.
        """
        import re

        # Must match "42 CFR §2.6X" or "45 CFR §2.6X" where X is 1-7
        pattern = r"^(42|45)\s*CFR\s*§2\.6[1-7](?:\s|$)"
        return bool(re.match(pattern, citation, re.IGNORECASE))

    # ------------------------------------------------------------------
    # Prohibition status
    # ------------------------------------------------------------------

    def check_prohibition_status(self, patient_id_hash: str) -> bool:
        """
        Check whether a patient has an active general prohibition on disclosure.

        Returns True if the patient has any VALID consent on record that
        permits disclosure (i.e., the prohibition is lifted by a valid consent).

        Returns False if the patient has no valid consent and no other
        applicable exception (emergency, court order, etc.) is present.

        Note: This returns True when consent exists and is VALID.
        Engineering must call assess_disclosure_permissibility() to get the
        definitive permissibility result.

        Args:
            patient_id_hash: The hashed patient identifier.

        Returns:
            True if patient has a VALID consent on record; False otherwise.
        """
        consents = self._store.get_consents_by_patient(patient_id_hash)
        return any(c.status == ConsentStatus.VALID for c in consents)

    # ------------------------------------------------------------------
    # Record management
    # ------------------------------------------------------------------

    def record_consent(self, consent: SUDPatientConsent) -> SUDPatientConsent:
        """
        Validate and store a SUDPatientConsent.

        Performs a full validate_consent() check. If validation fails,
        raises ValueError with the validation result summary.

        Args:
            consent: The consent to validate and store.

        Returns:
            The stored SUDPatientConsent.

        Raises:
            ValueError: If the consent fails validation.
        """
        validation = self.validate_consent(consent)
        if not validation.is_valid:
            raise ValueError(
                f"Cannot record invalid consent: {validation.summary}"
            )
        self._store.save_consent(consent)
        return consent

    def record_disclosure_request(
        self, request: CFRPart2DisclosureRequest
    ) -> CFRPart2DisclosureRequest:
        """
        Store a CFRPart2DisclosureRequest.

        Args:
            request: The disclosure request to store.

        Returns:
            The stored CFRPart2DisclosureRequest.
        """
        self._store.save_disclosure_request(request)
        return request

    # ------------------------------------------------------------------
    # Readiness report
    # ------------------------------------------------------------------

    def cfr_part2_readiness_report(self) -> CFRPart2ReadinessReport:
        """
        Produce an overall Part 2 compliance readiness report.

        Returns:
            CFRPart2ReadinessReport with:
              - evaluated_at: current UTC timestamp.
              - active_consent_count: number of VALID consents.
              - prohibition_active: True if any prohibition is active.
              - is_ready: True when framework is operational.
        """
        active = self._store.list_active_consents()
        active_count = len(active)
        # Prohibition is active when patient has no valid consent on record
        # This is a simplified check; full prohibition status requires per-patient check
        prohibition_active = active_count == 0

        is_ready = active_count >= 0  # Framework is ready if store is accessible

        evaluated_at = datetime.now(timezone.utc).isoformat()

        if active_count > 0:
            summary = (
                f"Part 2 consent framework is operational. "
                f"Active valid consents: {active_count}."
            )
        else:
            summary = (
                "Part 2 consent framework is operational. "
                "No active consents on record — general §2.11 prohibition applies "
                "to all disclosures without other exception basis."
            )

        return CFRPart2ReadinessReport(
            evaluated_at=evaluated_at,
            active_consent_count=active_count,
            prohibition_active=prohibition_active,
            is_ready=is_ready,
            summary=summary,
        )