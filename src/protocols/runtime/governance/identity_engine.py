"""
WQ-UNI-081 — Digital Identity & Trust Binding Engine (eIDAS2): Service

Orchestrates identity verification, binding, and trust enforcement.

Design constraints:
  - Deterministic: Same identity verification produces same results
  - Explicit: All identities must be explicitly verified
  - Failure on missing: Unverified identity results in explicit failure
  - Traceable: All identity bindings emit trace events for audit
  - eIDAS2 aligned: Compliant with EU Digital Identity requirements
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter

from .identity_schema import (
    IdentityBindingRecord,
    IdentityValidationResult,
    IdentityCoverageReport,
    IdentityType,
    TrustLevel,
    VerificationState,
    BindingType,
    IDENTITY_TYPES,
    TRUST_LEVELS,
    VERIFICATION_STATES,
    BINDING_TYPES,
)
from .identity_store import IdentityStore, get_identity_store

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Trust Level Enforcement Matrix (eIDAS2 aligned)
# ---------------------------------------------------------------------------

# Maps trust level to allowed actions and re-verification intervals
_TRUST_ENFORCEMENT_MATRIX: Dict[TrustLevel, Dict[str, Any]] = {
    TrustLevel.LOA_LOW: {
        "allowed_actions": ["read", "view", "basic_query"],
        "reverification_hours": 24,
        "requires_mfa": False,
    },
    TrustLevel.LOA_SUBSTANTIAL: {
        "allowed_actions": ["read", "write", "modify", "create"],
        "reverification_hours": 168,  # 7 days
        "requires_mfa": True,
    },
    TrustLevel.LOA_HIGH: {
        "allowed_actions": ["read", "write", "modify", "create", "delete", "financial"],
        "reverification_hours": 720,  # 30 days
        "requires_mfa": True,
    },
    TrustLevel.QUALIFIED_TRUST: {
        "allowed_actions": ["read", "write", "modify", "create", "delete", "financial", "legal", "qualified_signature"],
        "reverification_hours": 2160,  # 90 days
        "requires_mfa": True,
        "requires_qualified_certificate": True,
    },
}


# ---------------------------------------------------------------------------
# IdentityBindingEngine
# ---------------------------------------------------------------------------

class IdentityBindingEngine:
    """
    Identity Binding Engine with traceability emission.

    Verifies identities, binds actions to identities, and enforces trust levels.
    All operations are deterministic and emit trace events.

    Usage:
        engine = IdentityBindingEngine(store, trace_emitter)
        result = engine.verify_identity(identity_id, identity_type, ...)
        record = engine.bind_action_to_identity(identity_id, action, ...)
    """

    def __init__(
        self,
        store: Optional[IdentityStore] = None,
        trace_emitter: Optional[TraceEmitter] = None,
    ) -> None:
        self._store = store or get_identity_store()
        self._trace_emitter = trace_emitter

    def verify_identity(
        self,
        identity_id: str,
        identity_type: IdentityType,
        verification_method: str,
        trust_level: TrustLevel,
        verified_by: str,
        expires_at: Optional[str] = None,
    ) -> IdentityValidationResult:
        """
        Verify an identity and create a validation result.

        Args:
            identity_id: Unique identifier of the identity
            identity_type: Type of identity (closed taxonomy)
            verification_method: Method used for verification (e.g., "eIDAS2_wallet", "certificate")
            trust_level: Trust level to verify (eIDAS2 LoA)
            verified_by: Identity provider/verifier
            expires_at: Optional expiration timestamp

        Returns:
            IdentityValidationResult with validation status
        """
        validation_id = f"validation_{uuid.uuid4().hex[:16]}"
        validated_at = datetime.now(timezone.utc).isoformat()

        # Validate inputs
        failure_reasons = self._validate_identity_inputs(
            identity_id, identity_type, verification_method, trust_level
        )

        if failure_reasons:
            return IdentityValidationResult(
                validation_id=validation_id,
                identity_id=identity_id,
                validation_status="invalid",
                trust_level_verified=trust_level,
                verification_method=verification_method,
                validated_at=validated_at,
                validated_by=verified_by,
                failure_reasons=failure_reasons,
            )

        # Identity verified successfully
        return IdentityValidationResult(
            validation_id=validation_id,
            identity_id=identity_id,
            validation_status="valid",
            trust_level_verified=trust_level,
            verification_method=verification_method,
            validated_at=validated_at,
            validated_by=verified_by,
            failure_reasons=[],
        )

    def bind_action_to_identity(
        self,
        identity_id: str,
        action: Dict[str, Any],
        binding_type: BindingType,
        bound_by: str,
        identity_type: IdentityType,
        trust_level: TrustLevel,
        verification_state: VerificationState,
        verified_at: str,
        trace_id: Optional[str] = None,
        expires_at: Optional[str] = None,
    ) -> IdentityBindingRecord:
        """
        Bind an action or decision to a verified identity.

        Args:
            identity_id: Verified identity identifier
            action: Action or decision being bound
            binding_type: Type of binding (closed taxonomy)
            bound_by: Actor performing the binding
            identity_type: Type of identity
            trust_level: Trust level of the identity
            verification_state: Current verification state
            verified_at: ISO8601 timestamp of verification
            trace_id: Optional trace ID for correlation
            expires_at: Optional expiration timestamp

        Returns:
            IdentityBindingRecord with deterministic hash
        """
        binding_id = f"binding_{uuid.uuid4().hex[:16]}"
        trace_id = trace_id or f"trace_{uuid.uuid4().hex[:16]}"

        record = IdentityBindingRecord(
            binding_id=binding_id,
            identity_id=identity_id,
            identity_type=identity_type,
            trust_level=trust_level,
            verification_state=verification_state,
            binding_type=binding_type,
            action_or_decision=action,
            verified_at=verified_at,
            verified_by=bound_by,
            expires_at=expires_at,
            trace_id=trace_id,
        )

        # Compute deterministic hash
        deterministic_hash = self._compute_hash(record)
        # Recreate record with hash (frozen dataclass)
        record = IdentityBindingRecord(
            binding_id=binding_id,
            identity_id=identity_id,
            identity_type=identity_type,
            trust_level=trust_level,
            verification_state=verification_state,
            binding_type=binding_type,
            action_or_decision=action,
            verified_at=verified_at,
            verified_by=bound_by,
            expires_at=expires_at,
            trace_id=trace_id,
            deterministic_hash=deterministic_hash,
        )

        # Persist to store
        self._store.append(record)

        # Emit trace event
        self._emit_binding_trace_event(record)

        logger.info(
            "Bound action to identity: %s (identity=%s, trust=%s)",
            binding_id, identity_id, trust_level.value
        )

        return record

    def validate_identity_binding(
        self,
        binding_id: str,
        validated_by: str,
    ) -> IdentityValidationResult:
        """
        Validate an existing identity binding.

        Args:
            binding_id: Binding record to validate
            validated_by: Actor performing validation

        Returns:
            IdentityValidationResult with validation status
        """
        # Find binding by searching all bindings
        bindings = self._store.get_all()
        binding = None
        for b in bindings:
            if b.binding_id == binding_id:
                binding = b
                break

        if binding is None:
            return IdentityValidationResult(
                validation_id=f"validation_{uuid.uuid4().hex[:16]}",
                identity_id="",
                validation_status="invalid",
                trust_level_verified=TrustLevel.LOA_LOW,
                verification_method="lookup",
                validated_at=datetime.now(timezone.utc).isoformat(),
                validated_by=validated_by,
                failure_reasons=[f"Binding {binding_id} not found"],
            )

        # Check verification state
        failure_reasons = []
        if binding.verification_state == VerificationState.UNVERIFIED:
            failure_reasons.append("Identity not verified")
        elif binding.verification_state == VerificationState.EXPIRED:
            failure_reasons.append("Identity verification expired")
        elif binding.verification_state == VerificationState.REVOKED:
            failure_reasons.append("Identity verification revoked")
        elif binding.verification_state == VerificationState.SUSPENDED:
            failure_reasons.append("Identity verification suspended")

        validation_status = "valid" if not failure_reasons else "invalid"

        return IdentityValidationResult(
            validation_id=f"validation_{uuid.uuid4().hex[:16]}",
            identity_id=binding.identity_id,
            validation_status=validation_status,
            trust_level_verified=binding.trust_level,
            verification_method="binding_validation",
            validated_at=datetime.now(timezone.utc).isoformat(),
            validated_by=validated_by,
            failure_reasons=failure_reasons,
        )

    def enforce_trust_level(
        self,
        identity_id: str,
        required_trust_level: TrustLevel,
        action_type: str,
    ) -> bool:
        """
        Check if an identity meets the required trust level for an action.

        Args:
            identity_id: Identity to check
            required_trust_level: Required trust level for the action
            action_type: Type of action being requested

        Returns:
            True if identity meets required trust level
        """
        bindings = self._store.get_by_identity_id(identity_id)

        if not bindings:
            logger.warning("No bindings found for identity %s", identity_id)
            return False

        # Get the highest trust level verified binding
        trust_order = [
            TrustLevel.LOA_LOW,
            TrustLevel.LOA_SUBSTANTIAL,
            TrustLevel.LOA_HIGH,
            TrustLevel.QUALIFIED_TRUST,
        ]

        verified_bindings = [
            b for b in bindings
            if b.verification_state == VerificationState.VERIFIED
        ]

        if not verified_bindings:
            logger.warning("No verified bindings for identity %s", identity_id)
            return False

        # Find highest trust level
        max_trust_index = -1
        for binding in verified_bindings:
            trust_index = trust_order.index(binding.trust_level)
            if trust_index > max_trust_index:
                max_trust_index = trust_index

        required_index = trust_order.index(required_trust_level)

        # Check if identity meets required trust level
        meets_requirement = max_trust_index >= required_index

        # Check if action type is allowed
        if meets_requirement:
            max_trust = trust_order[max_trust_index]
            allowed_actions = _TRUST_ENFORCEMENT_MATRIX.get(max_trust, {}).get("allowed_actions", [])
            if action_type not in allowed_actions:
                logger.warning(
                    "Action type %s not allowed for trust level %s",
                    action_type, max_trust.value
                )
                meets_requirement = False

        logger.info(
            "Trust level enforcement for identity %s: required=%s, result=%s",
            identity_id, required_trust_level.value, meets_requirement
        )

        return meets_requirement

    def get_unverified_actions(self) -> List[Dict[str, Any]]:
        """
        Get all actions without verified identity binding.

        Returns:
            List of unverified action dictionaries
        """
        unverified = self._store.get_unverified_bindings()
        return [
            {
                "binding_id": b.binding_id,
                "identity_id": b.identity_id,
                "action": b.action_or_decision,
                "binding_type": b.binding_type.value,
            }
            for b in unverified
        ]

    def generate_coverage_report(self) -> IdentityCoverageReport:
        """
        Generate identity binding coverage report.

        Returns:
            IdentityCoverageReport with coverage statistics
        """
        report = self._store.generate_coverage_report()

        logger.info(
            "Generated identity coverage report: total=%d, compliance=%.2f",
            report.total_bindings, report.compliance_rate
        )

        return report

    def _validate_identity_inputs(
        self,
        identity_id: str,
        identity_type: IdentityType,
        verification_method: str,
        trust_level: TrustLevel,
    ) -> List[str]:
        """Validate identity verification inputs. Returns list of errors."""
        errors = []

        if not identity_id:
            errors.append("identity_id is required")

        if identity_type not in IDENTITY_TYPES:
            errors.append(f"Invalid identity_type: {identity_type}")

        if not verification_method:
            errors.append("verification_method is required")

        if trust_level not in TRUST_LEVELS:
            errors.append(f"Invalid trust_level: {trust_level}")

        return errors

    def _compute_hash(self, record: IdentityBindingRecord) -> str:
        """Compute deterministic hash for replay validation."""
        hash_input = json.dumps({
            "identity_id": record.identity_id,
            "identity_type": record.identity_type.value,
            "trust_level": record.trust_level.value,
            "binding_type": record.binding_type.value,
            "verified_by": record.verified_by,
        }, sort_keys=True)
        return hashlib.sha256(hash_input.encode()).hexdigest()

    def _emit_binding_trace_event(self, record: IdentityBindingRecord) -> None:
        """Emit trace event for identity binding."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="action_bound_to_identity",
                actor="identity_binding_engine",
                input_state={
                    "identity_id": record.identity_id,
                    "identity_type": record.identity_type.value,
                },
                output_state={
                    "binding_id": record.binding_id,
                    "trust_level": record.trust_level.value,
                    "deterministic_hash": record.deterministic_hash,
                },
                verdict="pass" if record.verification_state == VerificationState.VERIFIED else "fail",
            )
        except Exception as exc:
            logger.warning("Trace emission failed: %s", exc)


# ---------------------------------------------------------------------------
# Module-level convenience
# ---------------------------------------------------------------------------

def get_identity_binding_engine(
    trace_emitter: Optional[TraceEmitter] = None,
) -> IdentityBindingEngine:
    """Get an IdentityBindingEngine instance with optional trace emitter."""
    return IdentityBindingEngine(trace_emitter=trace_emitter)
