"""
Supabase-backed persistence adapter for Aku/Oku governance decisions.

Persists classification results, split-handling directives, authority
decisions, and PRISM-compatible trace records to the dedicated Aku/Oku
tables in Supabase.

Uses Supabase REST API directly (no supabase-py dependency).
Pattern follows runtime/evf/intake/supabase_persistence.py.

All write operations are non-blocking: failures are logged and swallowed.
This adapter is a persistence side-effect, not an enforcement gate.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuClassificationResult,
    AuthorityValidationResult,
    AkuOkuTraceRecord,
    SplitHandlingDirective,
)
from src.protocols.runtime.compliance.aku_oku.escalation import (
    AuthorityAttestation,
    AuthorityHoldRecord,
    BlackProhibitionRecord,
    EscalationResult,
)
from src.protocols.runtime.persistence.backend import Backend, Filter
from src.protocols.runtime.persistence.drivers.supabase_rest import SupabaseRESTBackend

logger = logging.getLogger(__name__)

# Suppress low-level requests logging in test output
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("requests").setLevel(logging.WARNING)


class AkuOkuSupabasePersistence:
    """Persists Aku/Oku governance records to Supabase.

    All write methods are non-blocking: exceptions are caught, logged,
    and swallowed. This adapter is a persistence side-effect, not an
    enforcement gate — a DB write failure must never block a governance
    decision.

    Args:
        url: Supabase project URL (e.g. https://project.supabase.co).
        service_key: Supabase service_role key for REST API auth.
    """

    def __init__(self, url: str, service_key: str, backend: Backend | None = None) -> None:
        self._url = url.rstrip("/")
        self._key = service_key
        self._backend = backend or SupabaseRESTBackend(url, service_key)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _headers(self) -> dict[str, str]:
        return {
            "apikey": self._key,
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        }

    def _post(self, table: str, payload: dict[str, Any]) -> None:
        """Insert a row. Non-blocking."""
        try:
            self._backend.insert(table, [payload])
        except Exception as exc:
            logger.warning(
                "Aku/Oku Supabase write failed (table=%s): %s", table, exc
            )

    # ------------------------------------------------------------------
    # Public write API — all non-blocking
    # ------------------------------------------------------------------

    def write_classification(
        self,
        result: AkuOkuClassificationResult,
        element_type: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Persist a classification result to aku_oku_classifications."""
        payload: dict[str, Any] = {
            "data_element_id": result.data_element_id,
            "element_type": element_type,
            "primary_category": result.primary_category.value,
            "secondary_categories": [c.value for c in result.secondary_categories],
            "confidence": result.confidence,
            "classification_basis": result.classification_basis,
            "requires_split_handling": result.requires_split_handling,
            "requires_collective_authority": result.requires_collective_authority,
            "classified_at": result.classified_at,
            "metadata": metadata or {},
        }
        self._post("aku_oku_classifications", payload)

    def write_split_directive(
        self,
        directive: SplitHandlingDirective,
        classification_id: Optional[int] = None,
    ) -> None:
        """Persist a split-handling directive to aku_oku_split_directives.

        Args:
            directive: The split-handling directive to persist.
            classification_id: Optional FK to aku_oku_classifications.id.
        """
        payload: dict[str, Any] = {
            "data_element_id": directive.data_element_id,
            "a_content_description": directive.a_content_description,
            "o_content_description": directive.o_content_description,
            "o_restrictions": list(directive.o_restrictions),
            "directive_issued_at": directive.directive_issued_at,
        }
        if classification_id is not None:
            payload["classification_id"] = classification_id
        self._post("aku_oku_split_directives", payload)

    def write_authority_decision(
        self,
        decision: AuthorityValidationResult,
        classification_id: Optional[int] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Persist an authority decision to aku_oku_authority_decisions.

        Args:
            decision: The authority validation result to persist.
            classification_id: Optional FK to aku_oku_classifications.id.
            metadata: Optional extra context (tenant_id, session_id, etc.).
        """
        payload: dict[str, Any] = {
            "data_element_id": decision.data_element_id,
            "category": decision.category.value,
            "individual_consent_granted": decision.individual_consent_granted,
            "collective_authority_granted": decision.collective_authority_granted,
            "collective_authority_body": decision.collective_authority_body,
            "authority_basis": decision.authority_basis,
            "passed": decision.passed,
            "validated_at": decision.validated_at,
            "metadata": metadata or {},
        }
        if classification_id is not None:
            payload["classification_id"] = classification_id
        self._post("aku_oku_authority_decisions", payload)

    def write_trace_record(
        self,
        trace: AkuOkuTraceRecord,
        classification_id: Optional[int] = None,
        authority_id: Optional[int] = None,
    ) -> None:
        """Persist a trace record to aku_oku_trace_records.

        Args:
            trace: The trace record to persist.
            classification_id: Optional FK to aku_oku_classifications.id.
            authority_id: Optional FK to aku_oku_authority_decisions.id.
        """
        payload: dict[str, Any] = {
            "trace_id": trace.trace_id,
            "data_element_id": trace.data_element_id,
            "framework_name": trace.framework_name,
            "framework_origin": trace.framework_origin,
            "classification_snapshot": trace.classification,
            "authority_snapshot": trace.authority_result,
            "authority_body": trace.authority_body,
            "traced_at": trace.traced_at,
        }
        if classification_id is not None:
            payload["classification_id"] = classification_id
        if authority_id is not None:
            payload["authority_id"] = authority_id
        self._post("aku_oku_trace_records", payload)

    # ------------------------------------------------------------------
    # Escalation persistence — all non-blocking
    # ------------------------------------------------------------------

    def write_escalation_decision(
        self,
        escalation: EscalationResult,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Persist an escalation decision to aku_oku_escalation_decisions."""
        payload: dict[str, Any] = {
            "element_id": escalation.element_id,
            "level": escalation.level.value,
            "rationale": escalation.rationale,
            "operation_type": escalation.operation.operation_type,
            "operation_scope": escalation.operation.scope,
            "requires_hold": escalation.requires_hold,
            "requires_crypto_proof": escalation.requires_crypto_proof,
            "is_hard_stop": escalation.is_hard_stop,
            "allow_admin_override": escalation.allow_admin_override,
            "determined_at": escalation.determined_at,
            "metadata": metadata or {},
        }
        self._post("aku_oku_escalation_decisions", payload)

    def write_authority_hold(
        self,
        hold: AuthorityHoldRecord,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Persist an Amber authority hold to aku_oku_authority_holds."""
        payload: dict[str, Any] = {
            "hold_id": hold.hold_id,
            "element_id": hold.element_id,
            "authority_body": hold.authority_body,
            "status": hold.status,
            "notification_sent_at": hold.notification_sent_at,
            "expires_at": hold.expires_at,
            "resolved_at": hold.resolved_at,
            "resolution": hold.resolution,
            "metadata": metadata or {},
        }
        self._post("aku_oku_authority_holds", payload)

    def write_attestation(
        self,
        attestation: AuthorityAttestation,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Persist a Red cryptographic attestation to aku_oku_authority_attestations."""
        payload: dict[str, Any] = {
            "attestation_id": attestation.attestation_id,
            "element_id": attestation.element_id,
            "authority_body": attestation.authority_body,
            "scope": attestation.scope,
            "granted_by": attestation.granted_by,
            "granted_at": attestation.granted_at,
            "expires_at": attestation.expires_at,
            "witness_key_id": attestation.witness_key_id,
            "witness_signature": attestation.witness_signature,
            "attestation_payload_hash": attestation.attestation_payload_hash,
            "metadata": metadata or {},
        }
        self._post("aku_oku_authority_attestations", payload)

    def write_black_prohibition(
        self,
        prohibition: BlackProhibitionRecord,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Persist a Black prohibition to aku_oku_black_prohibitions (immutable)."""
        payload: dict[str, Any] = {
            "record_id": prohibition.record_id,
            "element_id": prohibition.element_id,
            "operation_type": prohibition.operation.operation_type,
            "prohibition_reason": prohibition.prohibition_reason,
            "detected_at": prohibition.detected_at,
            "metadata": metadata or {},
        }
        self._post("aku_oku_black_prohibitions", payload)
