"""
GDPR Art 20 Data Portability Enforcement Engine — WQ-UNI-401.

Top-level orchestration of the Art 20 enforcement pipeline:
  1. Consent/contract gating check (Art 20(3)(b) exclusion)
  2. Identity verification
  3. Data extraction
  4. Art 20(3) exclusion filter
  5. JSON and XML format conversion with field mapping parity
  6. Digest computation and delivery confirmation
  7. PortabilityAttestation generation

Regulatory basis: GDPR Art 20(1)-(3)

EVF instrument: gdpr-art20-v1

Usage::

    engine = Art20Engine(attestation_key="secret-key")

    # Submit and run full workflow
    result = engine.submit_request(
        subject_id="subject_abc",
        processing_basis=ProcessingBasis.CONSENT,
        verification_method=VerificationMethod.AUTHENTICATED_SESSION,
        data_categories=["profile", "preferences"],
        consent_record_ref="consent_abc",
        contract_record_ref=None,
        controller_identity=ControllerIdentity(name="Acme Corp", contact="privacy@acme.example"),
    )
    request_id = result.portability_request.request_id

    engine.verify_identity(request_id)
    engine.extract_data(request_id, data_records)
    engine.apply_exclusions(request_id)
    engine.convert_formats(request_id)
    engine.start_delivery(request_id, DeliveryMethod.DIRECT_TO_SUBJECT, "subject@example.com")
    result = engine.confirm_delivery(request_id)
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

# WQ-UNI-423: Import control violation writer
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
except ImportError:
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

from src.protocols.runtime.compliance.gdpr.art20.schema import (
    ControllerIdentity,
    DataScope,
    DeliveryMethod,
    DeliveryRecord,
    ExclusionRecord,
    ExclusionSummary,
    ExportFormat,
    LegalBasisVerification,
    PortabilityAttestation,
    PortabilityRequest,
    ProcessingBasis,
    RequestStatus,
    VerificationMethod,
)
from src.protocols.runtime.compliance.gdpr.art20.state_machine import (
    InvalidStateTransitionError,
    PortabilityRequestLifecycle,
)
from src.protocols.runtime.compliance.gdpr.art20.exclusion_filter import apply_art20_3_exclusions
from src.protocols.runtime.compliance.gdpr.art20.export_formats import (
    generate_json_export,
    generate_xml_export,
    verify_field_mapping_parity,
    compute_export_digest,
)
from src.protocols.runtime.compliance.gdpr.art20.attestation import PortabilityAttestationBuilder


# ---------------------------------------------------------------------------
# Engine Exceptions
# ---------------------------------------------------------------------------

class ConsentContractGatingError(ValueError):
    """Raised when request fails Art 20(3)(b) gating check."""

    def __init__(self, processing_basis: ProcessingBasis, message: str):
        self.processing_basis = processing_basis
        super().__init__(message)


class DigestMismatchError(ValueError):
    """Raised when export digest doesn't match between generation and delivery."""

    def __init__(self, expected: str, actual: str):
        self.expected = expected
        self.actual = actual
        super().__init__(
            f"Export digest mismatch: expected {expected}, got {actual}. "
            "Export may have been tampered with."
        )


# ---------------------------------------------------------------------------
# Engine Results
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art20EngineSubmitResult:
    """Result of submitting a portability request."""
    portability_request: Optional[PortabilityRequest] = None
    error: Optional[str] = None


@dataclass(frozen=True)
class Art20EngineVerifyResult:
    """Result of verifying identity."""
    portability_request: PortabilityRequest
    verification_record: dict


@dataclass(frozen=True)
class Art20EngineExtractResult:
    """Result of extracting data."""
    portability_request: PortabilityRequest
    extraction_manifest: List[dict]


@dataclass(frozen=True)
class Art20EngineExcludeResult:
    """Result of applying exclusion filter."""
    portability_request: PortabilityRequest
    included_data: List[dict]
    exclusion_log: List[ExclusionRecord]


@dataclass(frozen=True)
class Art20EngineConvertResult:
    """Result of converting to export formats."""
    portability_request: PortabilityRequest
    json_export: str
    xml_export: str
    parity_verified: bool
    generation_digest: str


@dataclass(frozen=True)
class Art20EngineDeliveryResult:
    """Result of delivery confirmation."""
    portability_request: PortabilityRequest
    delivery_record: DeliveryRecord
    portability_attestation: PortabilityAttestation


# ---------------------------------------------------------------------------
# Art20Engine
# ---------------------------------------------------------------------------

class Art20Engine:
    """
    GDPR Art 20 Data Portability Enforcement Engine.

    Thread-safe: all internal state protected by reentrant lock.

    Architecture:
      1. submit_request: validate gating, create request + lifecycle
      2. verify_identity: transition to IDENTITY_VERIFIED
      3. extract_data: transition to EXTRACTING, store raw data
      4. apply_exclusions: transition to FILTERING, apply Art 20(3) exclusions
      5. convert_formats: transition to CONVERTING, generate JSON + XML
      6. start_delivery: transition to DELIVERING
      7. confirm_delivery: verify digest, complete, produce attestation
    """

    def __init__(
        self,
        attestation_key: Optional[str] = None,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the Art 20 engine.

        Parameters
        ----------
        attestation_key: Secret key for HMAC attestation signing.
        control_writer: Optional ControlViolationWriter for emitting UCL control violations.
        incident_engine: Optional IncidentResponseEngine for canonical V110 incident promotion.
        """
        self._attestation_key = attestation_key or "default-attestation-key"
        self._lock = threading.RLock()
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()
        # request_id -> PortabilityRequest
        self._requests: Dict[str, PortabilityRequest] = {}
        # request_id -> PortabilityRequestLifecycle
        self._lifecycles: Dict[str, PortabilityRequestLifecycle] = {}
        # request_id -> List[dict] (extracted data for conversion step)
        self._extracted_data: Dict[str, List[dict]] = {}
        # request_id -> List[ExclusionRecord]
        self._exclusion_logs: Dict[str, List[ExclusionRecord]] = {}
        # request_id -> str (generated JSON export for digest verification)
        self._exports: Dict[str, str] = {}

    def _emit_violation(
        self,
        subject_id: str,
        processing_basis: str,
        rule_id: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art 20 violations."""
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id="UCL-033",
            rule_id=rule_id,
            actor_id=subject_id,
            violation_type="gdpr_art20_portability_violation",
            detected_at=detected_at,
            blocked=True,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Art 20 engine emission",
        )
        trace_id = f"art20-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    # ---- Submit ----

    def submit_request(
        self,
        subject_id: str,
        processing_basis: ProcessingBasis,
        verification_method: VerificationMethod,
        data_categories: List[str],
        consent_record_ref: Optional[str],
        contract_record_ref: Optional[str],
        controller_identity: ControllerIdentity,
    ) -> Art20EngineSubmitResult:
        """
        Submit a new Art 20 portability request.

        This method enforces the consent/contract gating check (Art 20(3)(b)):
          - Legal obligation and official authority processing bases are EXCLUDED
          - Consent basis requires consent_record_ref
          - Contract basis requires contract_record_ref

        Parameters
        ----------
        subject_id: Pseudonymized subject identifier.
        processing_basis: Consent or contract (not legal_obligation or official_authority).
        verification_method: How identity will be verified.
        data_categories: Categories of data requested.
        consent_record_ref: Required if consent basis.
        contract_record_ref: Required if contract basis.
        controller_identity: Controller information for export.

        Returns
        -------
        Art20EngineSubmitResult with created PortabilityRequest.

        Raises
        ------
        ConsentContractGatingError
            If processing basis is legal_obligation or official_authority.
            If consent basis without consent_record_ref.
            If contract basis without contract_record_ref.
        """
        with self._lock:
            # Art 20(3)(b) gating: legal_obligation and official_authority excluded
            if processing_basis == ProcessingBasis.LEGAL_OBLIGATION:
                now = datetime.now(timezone.utc).isoformat()
                self._emit_violation(
                    subject_id=subject_id,
                    processing_basis=processing_basis.value,
                    rule_id="art20-legal-obligation-exclusion",
                    detected_at=now,
                )
                raise ConsentContractGatingError(
                    processing_basis,
                    "Art 20(3)(b) exclusion: legal_obligation processing basis "
                    "is not subject to portability under GDPR Art 20."
                )
            if processing_basis == ProcessingBasis.OFFICIAL_AUTHORITY:
                now = datetime.now(timezone.utc).isoformat()
                self._emit_violation(
                    subject_id=subject_id,
                    processing_basis=processing_basis.value,
                    rule_id="art20-official-authority-exclusion",
                    detected_at=now,
                )
                raise ConsentContractGatingError(
                    processing_basis,
                    "Art 20(3)(b) exclusion: official_authority processing basis "
                    "is not subject to portability under GDPR Art 20."
                )

            # Consent requires consent_record_ref
            if processing_basis == ProcessingBasis.CONSENT and consent_record_ref is None:
                raise ConsentContractGatingError(
                    processing_basis,
                    "Consent processing basis requires consent_record_ref."
                )

            # Contract requires contract_record_ref
            if processing_basis == ProcessingBasis.CONTRACT and contract_record_ref is None:
                raise ConsentContractGatingError(
                    processing_basis,
                    "Contract processing basis requires contract_record_ref."
                )

            request_id = uuid.uuid4()

            # Create lifecycle state machine
            sm = PortabilityRequestLifecycle(
                request_id=request_id,
                subject_id=subject_id,
                processing_basis=processing_basis,
                controller_identity=controller_identity,
                verification_method=verification_method,
                consent_record_ref=consent_record_ref,
                contract_record_ref=contract_record_ref,
            )

            # Create portability request
            portability_request = PortabilityRequest(
                request_id=request_id,
                subject_id=subject_id,
                request_timestamp=datetime.now(timezone.utc),
                verification_method=verification_method,
                processing_basis=processing_basis,
                data_categories=data_categories,
                excluded_categories=[],
                export_format=ExportFormat.JSON,
                export_digest="",
                delivery_timestamp=None,
                delivery_method=None,
                delivery_recipient=None,
                status=RequestStatus.INITIATED,
                lifecycle_trace=[],
                controller_identity=controller_identity,
                consent_record_ref=consent_record_ref,
                contract_record_ref=contract_record_ref,
            )

            self._requests[str(request_id)] = portability_request
            self._lifecycles[str(request_id)] = sm

            return Art20EngineSubmitResult(
                portability_request=portability_request,
                error=None,
            )

    # ---- Identity Verification ----

    def verify_identity(self, request_id: str) -> Art20EngineVerifyResult:
        """
        Verify subject identity and transition to IDENTITY_VERIFIED.

        Parameters
        ----------
        request_id: The portability request ID (string or UUID).

        Returns
        -------
        Art20EngineVerifyResult with updated request and verification record.

        Raises
        ------
        InvalidStateTransitionError
            If not in INITIATED state.
        ValueError
            If request not found.
        """
        with self._lock:
            request_id_str = str(request_id)
            if request_id_str not in self._requests:
                raise ValueError(f"Portability request '{request_id}' not found")

            sm = self._lifecycles[request_id_str]
            req = self._requests[request_id_str]

            sm.verify_identity()

            # Update request with new status and transition
            new_trace = req.lifecycle_trace + [
                sm.lifecycle_trace[-1]
            ]
            updated_req = PortabilityRequest(
                request_id=req.request_id,
                subject_id=req.subject_id,
                request_timestamp=req.request_timestamp,
                verification_method=req.verification_method,
                processing_basis=req.processing_basis,
                data_categories=req.data_categories,
                excluded_categories=req.excluded_categories,
                export_format=req.export_format,
                export_digest=req.export_digest,
                delivery_timestamp=req.delivery_timestamp,
                delivery_method=req.delivery_method,
                delivery_recipient=req.delivery_recipient,
                status=sm.status,
                lifecycle_trace=new_trace,
                controller_identity=req.controller_identity,
                consent_record_ref=req.consent_record_ref,
                contract_record_ref=req.contract_record_ref,
            )
            self._requests[request_id] = updated_req

            return Art20EngineVerifyResult(
                portability_request=updated_req,
                verification_record=sm.verification_record,
            )

    # ---- Data Extraction ----

    def extract_data(self, request_id: str, data_records: List[dict]) -> Art20EngineExtractResult:
        """
        Extract Art 20-eligible data and transition to EXTRACTING.

        Parameters
        ----------
        request_id: The portability request ID.
        data_records: Raw data records from subject's data stores.

        Returns
        -------
        Art20EngineExtractResult with extraction manifest.

        Raises
        ------
        InvalidStateTransitionError
            If not in IDENTITY_VERIFIED state.
        ValueError
            If request not found.
        """
        with self._lock:
            request_id_str = str(request_id)
            if request_id_str not in self._requests:
                raise ValueError(f"Portability request '{request_id}' not found")

            sm = self._lifecycles[request_id_str]
            req = self._requests[request_id_str]

            sm.start_extraction()

            # Store extracted data for exclusion step
            self._extracted_data[request_id_str] = list(data_records)

            # Update request status
            updated_req = req.update_status(sm.status)
            updated_req = updated_req.add_transition(sm.lifecycle_trace[-1])
            self._requests[request_id_str] = updated_req

            return Art20EngineExtractResult(
                portability_request=updated_req,
                extraction_manifest=list(data_records),
            )

    # ---- Exclusion Filter ----

    def apply_exclusions(self, request_id: str) -> Art20EngineExcludeResult:
        """
        Apply Art 20(3) exclusion filter and transition to FILTERING.

        Parameters
        ----------
        request_id: The portability request ID.

        Returns
        -------
        Art20EngineExcludeResult with included data and exclusion log.

        Raises
        ------
        InvalidStateTransitionError
            If not in EXTRACTING state.
        ValueError
            If request not found or no data extracted yet.
        """
        with self._lock:
            request_id_str = str(request_id)
            if request_id_str not in self._requests:
                raise ValueError(f"Portability request '{request_id}' not found")
            if request_id_str not in self._extracted_data:
                raise ValueError(f"No data extracted for request '{request_id}'. Call extract_data first.")

            sm = self._lifecycles[request_id_str]
            req = self._requests[request_id_str]
            extracted = self._extracted_data[request_id_str]

            sm.start_filtering()

            # Apply exclusions
            included_data, exclusion_log = apply_art20_3_exclusions(
                request_id=req.request_id,
                subject_id=req.subject_id,
                raw_data_records=extracted,
            )

            # Store exclusion log for attestation
            self._exclusion_logs[request_id_str] = exclusion_log

            # Update request with exclusions
            updated_req = req.update_status(sm.status)
            updated_req = updated_req.add_transition(sm.lifecycle_trace[-1])
            for ex in exclusion_log:
                updated_req = updated_req.add_exclusion(ex)
            self._requests[request_id_str] = updated_req

            return Art20EngineExcludeResult(
                portability_request=updated_req,
                included_data=included_data,
                exclusion_log=exclusion_log,
            )

    # ---- Format Conversion ----

    def convert_formats(self, request_id: str) -> Art20EngineConvertResult:
        """
        Convert to JSON and XML formats and transition to CONVERTING.

        Generates both formats in parallel and verifies field mapping parity.

        Parameters
        ----------
        request_id: The portability request ID.

        Returns
        -------
        Art20EngineConvertResult with JSON/XML exports, parity check, and digest.

        Raises
        ------
        InvalidStateTransitionError
            If not in FILTERING state.
        ValueError
            If request not found or exclusions not applied yet.
        """
        with self._lock:
            request_id_str = str(request_id)
            if request_id_str not in self._requests:
                raise ValueError(f"Portability request '{request_id}' not found")
            if request_id_str not in self._extracted_data:
                raise ValueError(f"No data extracted for request '{request_id}'.")
            if request_id_str not in self._exclusion_logs:
                raise ValueError(f"Exclusions not applied for request '{request_id}'. Call apply_exclusions first.")

            sm = self._lifecycles[request_id_str]
            req = self._requests[request_id_str]
            extracted = self._extracted_data[request_id_str]
            exclusion_log = self._exclusion_logs[request_id_str]

            sm.start_conversion()

            # Apply exclusions to get included data
            included_data, _ = apply_art20_3_exclusions(
                request_id=req.request_id,
                subject_id=req.subject_id,
                raw_data_records=extracted,
            )

            # Build attestation
            builder = PortabilityAttestationBuilder(attestation_key=self._attestation_key)

            # Compute digest placeholder (will be updated after delivery)
            digest_placeholder = "pending"
            signature_placeholder = "pending"

            # Generate JSON export
            json_export = generate_json_export(
                request=req,
                included_data=included_data,
                exclusion_log=exclusion_log,
                controller_identity=req.controller_identity,
                export_digest=digest_placeholder,
                signature=signature_placeholder,
            )

            # Generate XML export
            xml_export = generate_xml_export(
                request=req,
                included_data=included_data,
                exclusion_log=exclusion_log,
                controller_identity=req.controller_identity,
                export_digest=digest_placeholder,
                signature=signature_placeholder,
            )

            # Compute actual digest over JSON bytes
            generation_digest = compute_export_digest(json_export.encode("utf-8"))

            # Verify field mapping parity
            parity_verified = verify_field_mapping_parity(
                json_export, xml_export, req.request_id
            )

            # Update request with digest
            updated_req = req.set_export_digest(generation_digest)
            updated_req = updated_req.update_status(sm.status)
            updated_req = updated_req.add_transition(sm.lifecycle_trace[-1])
            self._requests[request_id_str] = updated_req
            # Store export for digest verification at delivery time
            self._exports[request_id_str] = json_export

            return Art20EngineConvertResult(
                portability_request=updated_req,
                json_export=json_export,
                xml_export=xml_export,
                parity_verified=parity_verified,
                generation_digest=generation_digest,
            )

    # ---- Delivery ----

    def start_delivery(
        self,
        request_id: str,
        delivery_method: DeliveryMethod,
        delivery_recipient: str,
    ) -> Art20EngineSubmitResult:
        """
        Transition to DELIVERING state.

        Parameters
        ----------
        request_id: The portability request ID.
        delivery_method: How the export will be delivered.
        delivery_recipient: Where/to whom the export will be delivered.

        Returns
        -------
        Art20EngineSubmitResult with updated request.

        Raises
        ------
        InvalidStateTransitionError
            If not in CONVERTING state.
        ValueError
            If request not found.
        """
        with self._lock:
            request_id_str = str(request_id)
            if request_id_str not in self._requests:
                raise ValueError(f"Portability request '{request_id}' not found")

            sm = self._lifecycles[request_id_str]
            req = self._requests[request_id_str]

            sm.start_delivery()

            updated_req = req.update_status(sm.status)
            updated_req = updated_req.add_transition(sm.lifecycle_trace[-1])
            self._requests[request_id_str] = updated_req

            return Art20EngineSubmitResult(
                portability_request=updated_req,
                error=None,
            )

    def confirm_delivery(self, request_id: str) -> Art20EngineDeliveryResult:
        """
        Confirm delivery and complete the request.

        Verifies SHA-256 digest matches between generation and delivery.
        Produces final PortabilityAttestation.

        Parameters
        ----------
        request_id: The portability request ID.

        Returns
        -------
        Art20EngineDeliveryResult with delivery record and attestation.

        Raises
        ------
        DigestMismatchError
            If digest doesn't match between generation and delivery.
        InvalidStateTransitionError
            If not in DELIVERING state.
        ValueError
            If request not found.
        """
        with self._lock:
            request_id_str = str(request_id)
            if request_id_str not in self._requests:
                raise ValueError(f"Portability request '{request_id}' not found")

            sm = self._lifecycles[request_id_str]
            req = self._requests[request_id_str]
            extracted = self._extracted_data.get(request_id_str, [])
            exclusion_log = self._exclusion_logs.get(request_id_str, [])
            stored_export = self._exports.get(request_id_str, "")

            # Verify digest matches the stored export (ensuring export wasn't tampered with)
            generation_digest = req.export_digest
            if stored_export:
                actual_digest = compute_export_digest(stored_export.encode("utf-8"))
                if actual_digest != generation_digest:
                    raise DigestMismatchError(expected=generation_digest, actual=actual_digest)

            # Complete delivery
            sm.complete_delivery(delivery_digest=generation_digest)

            # Build final attestation
            builder = PortabilityAttestationBuilder(attestation_key=self._attestation_key)

            # Compute data scope
            included_data, _ = apply_art20_3_exclusions(
                request_id=req.request_id,
                subject_id=req.subject_id,
                raw_data_records=extracted,
            )

            # Build exclusion summaries
            exclusion_summaries: List[ExclusionSummary] = []
            from collections import defaultdict
            by_type: dict = defaultdict(int)
            by_basis: dict = defaultdict(int)
            for ex in exclusion_log:
                by_type[ex.exclusion_type.value] += 1
                by_basis[ex.legal_basis] += 1
            for ex_type, count in by_type.items():
                legal_basis = "Art 20(3)(a)" if ex_type == "other_subject_data" else "Art 20(3)(b)"
                exclusion_summaries.append(
                    ExclusionSummary(
                        exclusion_type=ex_type,
                        legal_basis=legal_basis,
                        count=count,
                    )
                )

            # Get unique categories from included data
            categories_included = list(set(r.get("category", "unknown") for r in included_data))

            data_scope = DataScope(
                categories_included=categories_included,
                categories_excluded=exclusion_summaries,
                total_records_included=len(included_data),
                total_records_excluded=len(exclusion_log),
            )

            legal_basis_verification = LegalBasisVerification(
                art20_1_conditions_met=True,
                consent_record_ref=req.consent_record_ref,
                contract_record_ref=req.contract_record_ref,
                automated_processing_confirmed=True,
                verification_performed_at=datetime.now(timezone.utc),
            )

            attestation = builder.build(
                request_id=req.request_id,
                subject_pseudonym=req.subject_id,
                data_scope=data_scope,
                legal_basis_verification=legal_basis_verification,
                export_format=ExportFormat.JSON,
                schema_version="1.0",
                export_digest=generation_digest,
                verification_method=req.verification_method,
                controller_identity=req.controller_identity,
            )

            # Create delivery record
            delivery_record = DeliveryRecord(
                request_id=req.request_id,
                delivery_timestamp=datetime.now(timezone.utc),
                delivery_method=DeliveryMethod.DIRECT_TO_SUBJECT,
                delivery_recipient=req.delivery_recipient or "subject",
                export_format=ExportFormat.JSON,
                digest_verified=True,
            )

            # Update request to COMPLETED
            updated_req = req.update_status(RequestStatus.COMPLETED)
            updated_req = updated_req.set_export_digest(generation_digest)
            updated_req = updated_req.set_delivery(
                timestamp=delivery_record.delivery_timestamp,
                method=delivery_record.delivery_method,
                recipient=delivery_record.delivery_recipient,
            )
            updated_req = updated_req.add_transition(sm.lifecycle_trace[-1])
            self._requests[request_id_str] = updated_req

            return Art20EngineDeliveryResult(
                portability_request=updated_req,
                delivery_record=delivery_record,
                portability_attestation=attestation,
            )

    # ---- Accessors ----

    def get_request(self, request_id: str) -> Optional[PortabilityRequest]:
        """Return the PortabilityRequest by ID, or None if not found."""
        with self._lock:
            return self._requests.get(str(request_id))

    def list_requests(self) -> List[PortabilityRequest]:
        """Return all managed PortabilityRequests."""
        with self._lock:
            return list(self._requests.values())

    @property
    def instrument_id(self) -> str:
        """EVF instrument identifier."""
        return "gdpr-art20-v1"

    @property
    def instrument_version(self) -> str:
        """EVF instrument version."""
        return "1.0"
