"""
Tiered Governance Escalation Engine — WQ-UNI-3474 + WQ-UNI-3475.

Five-level escalation model (Green->Black) for governed data operations.
Domain-agnostic engine with aku/oku decision rules pre-registered.
Sits between the authority gate and OBEXGATE EnforcementGate.

Domain-specific types (HeldElement, AuthorityHoldRecord, etc.) remain
here. Protocol types (ClassificationProtocol, GovernanceEscalationLevel,
OperationContext, EscalationResult) are imported from escalation_protocol.

Design authorities:
- team/handoffs/WQ-UNI-3474_architect_design.md
- team/handoffs/WQ-UNI-3475_architect_design.md
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
    AkuOkuClassificationResult,
    AkuOkuTraceRecord,
    AuthorityValidationResult,
)
from src.protocols.runtime.compliance.escalation_protocol import (
    AuthorityResult,
    ClassificationProtocol,
    DecisionRule,
    EscalationResult,
    GovernanceEscalationLevel,
    OperationContext,
    UnknownDomainError,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# AkuOkuClassificationView — adapter to ClassificationProtocol
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AkuOkuClassificationView:
    """Adapter: makes aku/oku types conform to ClassificationProtocol.

    Does NOT modify AkuOkuClassificationResult or AuthorityValidationResult.
    Created by the bridge (or caller) before calling the escalation engine.
    """
    _classification: AkuOkuClassificationResult
    _authority_result: AuthorityValidationResult

    @property
    def data_category(self) -> str:
        return self._classification.primary_category.value

    @property
    def requires_collective_authority(self) -> bool:
        return self._classification.requires_collective_authority

    @property
    def authority_passed(self) -> bool:
        return self._authority_result.passed

    @property
    def severity_indicators(self) -> dict[str, Any]:
        indicators: dict[str, Any] = {
            "confidence": self._classification.confidence,
        }
        if self._classification.requires_split_handling:
            indicators["requires_split_handling"] = True
        if self._classification.secondary_categories:
            indicators["secondary_categories"] = [
                c.value for c in self._classification.secondary_categories
            ]
        return indicators

    @property
    def domain(self) -> str:
        return "aku_oku"

    @property
    def data_element_id(self) -> str:
        return self._classification.data_element_id

    @property
    def element_id(self) -> str:
        return self._classification.data_element_id


# ---------------------------------------------------------------------------
# Domain-specific types (use domain-specific fields, not protocols)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HeldElement:
    """A data element held for authority review (Amber level)."""
    element_id: str
    element_type: str
    reason: str
    classification: AkuOkuClassificationResult
    authority_result: AuthorityValidationResult
    escalation: EscalationResult
    trace: Optional[AkuOkuTraceRecord] = None


_DEFAULT_HOLD_TTL_HOURS = 72


@dataclass(frozen=True)
class AuthorityHoldRecord:
    """Record of an authority hold (Amber level)."""
    hold_id: str
    element_id: str
    escalation: EscalationResult
    authority_body: Optional[str]
    notification_sent_at: str
    status: str
    expires_at: str
    resolved_at: Optional[str] = None
    resolution: Optional[str] = None

    def is_expired(self, *, now: Optional[str] = None) -> bool:
        now = now or _now_iso()
        return now >= self.expires_at


@dataclass(frozen=True)
class AuthorityAttestation:
    """Cryptographic proof that collective authority has been granted."""
    attestation_id: str
    element_id: str
    authority_body: str
    scope: str
    granted_by: str
    granted_at: str
    expires_at: Optional[str]
    witness_key_id: str
    witness_signature: str
    attestation_payload_hash: str


@dataclass(frozen=True)
class BlackProhibitionRecord:
    """Immutable record of a Black-level prohibition."""
    record_id: str
    element_id: str
    operation: OperationContext
    classification: AkuOkuClassificationResult
    prohibition_reason: str
    detected_at: str = field(default_factory=_now_iso)


# ---------------------------------------------------------------------------
# Scope validation constants
# ---------------------------------------------------------------------------

_SCOPE_COVERAGE: dict[str, set[str]] = {
    "local_clinical": {"clinical_use"},
    "secondary_analysis": {"secondary_analysis"},
    "vendor_access": {"vendor_access"},
    "offshore_transfer": {"offshore_transfer"},
    "full": {
        "clinical_use", "secondary_analysis", "vendor_access",
        "offshore_transfer", "commercialisation", "research",
    },
}


# ---------------------------------------------------------------------------
# Lazy witness signing import (WQ-SEC-004)
# ---------------------------------------------------------------------------

_verify_attestation_fn: Optional[Any] = None


def _get_verify_attestation():
    global _verify_attestation_fn
    if _verify_attestation_fn is not None:
        return _verify_attestation_fn
    try:
        from src.protocols.runtime.witness.signing import verify_attestation
        _verify_attestation_fn = verify_attestation
    except ImportError:
        def _stub_verify(**kwargs: Any) -> bool:
            logger.warning(
                "Witness signing not available — attestation accepted (stub). "
                "Replace when WQ-SEC-004 key custody lands."
            )
            return True
        _verify_attestation_fn = _stub_verify
    return _verify_attestation_fn


# ---------------------------------------------------------------------------
# Aku/Oku decision rules (15-row table as pure functions)
# ---------------------------------------------------------------------------

def _aku_oku_rule_00_excluded(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """EXCLUDED category -> BLACK hard-stop. No override. (InDA guardrail v0.5)"""
    if c.data_category == "excluded":
        return GovernanceEscalationLevel.BLACK
    return None


def _aku_oku_rule_00_strip_metadata(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """Strip metadata / admin override -> BLACK hard-stop. (InDA guardrail v0.5)"""
    if op.operation_type == "strip_metadata":
        return GovernanceEscalationLevel.BLACK
    return None


def _aku_oku_rule_01(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """AMBIGUOUS + no authority -> AMBER hold for review."""
    if not a.passed and c.data_category == "ambiguous":
        return GovernanceEscalationLevel.AMBER
    return None


def _aku_oku_rule_02(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """O-category without collective authority -> RED."""
    if (
        not a.passed
        and c.requires_collective_authority
        and c.data_category == "o"
    ):
        return GovernanceEscalationLevel.RED
    return None


def _aku_oku_rule_03(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """A-category without consent -> YELLOW."""
    if not a.passed and c.data_category == "a":
        return GovernanceEscalationLevel.YELLOW
    return None


def _aku_oku_rule_04(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """Sale of oku data -> BLACK."""
    if op.data_sale and c.requires_collective_authority:
        return GovernanceEscalationLevel.BLACK
    return None


def _aku_oku_rule_05(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """Model training on oku data -> BLACK."""
    if op.model_training and c.requires_collective_authority:
        return GovernanceEscalationLevel.BLACK
    return None


def _aku_oku_rule_06(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """Scraping oku data -> BLACK."""
    if op.is_scraping and c.requires_collective_authority:
        return GovernanceEscalationLevel.BLACK
    return None


def _aku_oku_rule_07(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """Oku data offshore -> RED."""
    if op.offshore_transfer and c.requires_collective_authority:
        return GovernanceEscalationLevel.RED
    return None


def _aku_oku_rule_08(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """Commercial use of oku data -> RED."""
    if op.commercial_use and c.requires_collective_authority:
        return GovernanceEscalationLevel.RED
    return None


def _aku_oku_rule_09(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """Vendor access to oku data -> AMBER."""
    if op.vendor_involved and c.requires_collective_authority:
        return GovernanceEscalationLevel.AMBER
    return None


def _aku_oku_rule_10(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """Secondary use of oku data -> AMBER."""
    if op.operation_type == "secondary_analysis" and c.requires_collective_authority:
        return GovernanceEscalationLevel.AMBER
    return None


def _aku_oku_rule_11(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """O-category local clinical with full authority -> YELLOW."""
    if (
        c.data_category == "o"
        and op.scope == "local"
        and op.operation_type == "clinical_use"
        and a.passed
    ):
        return GovernanceEscalationLevel.YELLOW
    return None


def _aku_oku_rule_12(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """A-category local clinical with consent -> GREEN."""
    if (
        c.data_category == "a"
        and a.passed
        and op.scope == "local"
        and op.operation_type == "clinical_use"
    ):
        return GovernanceEscalationLevel.GREEN
    return None


def _aku_oku_rule_13(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """A-category with consent -> YELLOW."""
    if c.data_category == "a" and a.passed:
        return GovernanceEscalationLevel.YELLOW
    return None


def _aku_oku_rule_14(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """AMBIGUOUS + no authority -> RED."""
    if c.data_category == "ambiguous" and not a.passed:
        return GovernanceEscalationLevel.RED
    return None


def _aku_oku_rule_15(
    c: ClassificationProtocol,
    a: AuthorityResult,
    op: OperationContext,
) -> GovernanceEscalationLevel | None:
    """Catch-all — hold for review (safe default)."""
    return GovernanceEscalationLevel.AMBER


_AKU_OKU_DECISION_RULES: list[DecisionRule] = [
    _aku_oku_rule_00_excluded,
    _aku_oku_rule_00_strip_metadata,
    _aku_oku_rule_01,
    _aku_oku_rule_02,
    _aku_oku_rule_03,
    _aku_oku_rule_04,
    _aku_oku_rule_05,
    _aku_oku_rule_06,
    _aku_oku_rule_07,
    _aku_oku_rule_08,
    _aku_oku_rule_09,
    _aku_oku_rule_10,
    _aku_oku_rule_11,
    _aku_oku_rule_12,
    _aku_oku_rule_13,
    _aku_oku_rule_14,
    _aku_oku_rule_15,
]


# ---------------------------------------------------------------------------
# Rationale map per rule (for EscalationResult construction)
# ---------------------------------------------------------------------------

_RATIONALE: dict[int, str] = {
    1: "EXCLUDED category — hard stop, no override (InDA guardrail v0.5)",
    2: "Strip metadata or authority tags — hard stop across all categories (InDA guardrail v0.5)",
    3: "Cannot classify — hold for review (AMBIGUOUS stop-default)",
    4: "O-category without collective authority — block pending proof",
    5: "A-category without consent — proceed with audit (consent gap, not sovereignty violation)",
    6: "Sale of oku data — hard stop",
    7: "Model training on oku data — hard stop",
    8: "Scraping oku data — hard stop",
    9: "Oku data offshore transfer — block pending proof",
    10: "Commercial use of oku data — block pending proof",
    11: "Vendor access to oku data — hold for review",
    12: "Secondary use of oku data — hold for review",
    13: "O-category local clinical with full authority — proceed with audit",
    14: "A-category local clinical with consent — clear to proceed",
    15: "A-category with consent — proceed with audit",
    16: "AMBIGUOUS + no authority — block pending classification + proof",
    17: "Cannot determine — hold for review (safe default)",
}


# ---------------------------------------------------------------------------
# GovernanceEscalationEngine
# ---------------------------------------------------------------------------

class GovernanceEscalationEngine:
    """Determines the tiered escalation level for governed data operations.

    Domain-agnostic engine that dispatches to registered DecisionRule tables
    based on ``classification.domain``. Aku/oku rules are pre-registered
    by default for zero-config backward compatibility.

    The engine is stateless per-element: it always produces a level for
    the CURRENT (classification, authority, operation) triple. Domain rule
    tables are configuration state, not execution state.
    """

    def __init__(
        self,
        domain_rules: dict[str, list[DecisionRule]] | None = None,
    ) -> None:
        self._domain_rules: dict[str, list[DecisionRule]] = {}
        self._domain_rules["aku_oku"] = list(_AKU_OKU_DECISION_RULES)
        if domain_rules:
            for domain, rules in domain_rules.items():
                self.register_domain(domain, rules)

    def register_domain(self, domain: str, rules: list[DecisionRule]) -> None:
        """Register or replace decision rules for a classification domain.

        Args:
            domain: Domain identifier (e.g. "aku_oku", "gdpr").
            rules: Ordered list of DecisionRules. First match wins.
                   Must have at least one rule.

        Raises:
            ValueError: If rules is empty.
        """
        if not rules:
            raise ValueError(
                f"Domain '{domain}' requires at least one DecisionRule"
            )
        self._domain_rules[domain] = list(rules)

    # ------------------------------------------------------------------
    # Core level determination (protocol-based)
    # ------------------------------------------------------------------

    def determine_level(
        self,
        classification: ClassificationProtocol,
        authority_result: AuthorityResult,
        operation: OperationContext,
    ) -> EscalationResult:
        """Determine escalation level via domain-dispatched decision rules.

        Evaluates the rule table for ``classification.domain`` in priority
        order. First matching row wins.
        """
        domain = classification.domain
        rules = self._domain_rules.get(domain)
        if rules is None:
            raise UnknownDomainError(
                f"No decision rules registered for domain "
                f"'{domain}'. Registered: {list(self._domain_rules.keys())}"
            )

        element_id: str = _element_id_from(classification)

        for idx, rule in enumerate(rules):
            level = rule(classification, authority_result, operation)
            if level is not None:
                rationale = _RATIONALE.get(
                    idx + 1,
                    _rationale_for(level, classification),
                )
                return EscalationResult(
                    element_id=element_id,
                    level=level,
                    classification=classification,
                    authority_result=authority_result,
                    operation=operation,
                    rationale=rationale,
                    requires_hold=(level == GovernanceEscalationLevel.AMBER),
                    requires_crypto_proof=(level == GovernanceEscalationLevel.RED),
                    is_hard_stop=(level == GovernanceEscalationLevel.BLACK),
                    allow_admin_override=(level != GovernanceEscalationLevel.BLACK),
                    determined_at=_now_iso(),
                )

        # Safe fallthrough (row 15 equivalent — unreachable when catch-all
        # rule exists but present as safety net for custom domain tables)
        return EscalationResult(
            element_id=element_id,
            level=GovernanceEscalationLevel.AMBER,
            classification=classification,
            authority_result=authority_result,
            operation=operation,
            rationale=f"No decision rule matched in domain '{domain}' — "
                      f"defaulting to AMBER hold",
            requires_hold=True,
            determined_at=_now_iso(),
        )

    # ------------------------------------------------------------------
    # Convenience: domain-specific determine_level (backward compat)
    # ------------------------------------------------------------------

    def _determine_level_raw(
        self,
        classification: AkuOkuClassificationResult,
        authority_result: AuthorityValidationResult,
        operation: OperationContext,
    ) -> EscalationResult:
        """Backward-compat: wrap aku/oku types in adapter before dispatch."""
        view = AkuOkuClassificationView(classification, authority_result)
        return self.determine_level(view, authority_result, operation)

    # ------------------------------------------------------------------
    # Batch evaluation
    # ------------------------------------------------------------------

    def determine_batch(
        self,
        elements: list[tuple[AkuOkuClassificationResult, AuthorityValidationResult]],
        operation: OperationContext,
    ) -> list[EscalationResult]:
        """Determine levels for a batch of elements under the same operation."""
        return [
            self._determine_level_raw(classif, auth, operation)
            for classif, auth in elements
        ]

    # ------------------------------------------------------------------
    # Red: Cryptographic attestation verification
    # ------------------------------------------------------------------

    def verify_authority_attestation(
        self, attestation: AuthorityAttestation
    ) -> bool:
        verify = _get_verify_attestation()
        try:
            return verify(
                key_id=attestation.witness_key_id,
                signature=attestation.witness_signature,
                payload_hash=attestation.attestation_payload_hash,
            )
        except Exception as exc:
            logger.warning("Attestation verification failed: %s", exc)
            return False

    def _validate_attestation_scope(
        self,
        attestation: AuthorityAttestation,
        operation: OperationContext,
    ) -> bool:
        covered = _SCOPE_COVERAGE.get(attestation.scope, set())
        if attestation.scope == "full":
            if operation.data_sale or operation.model_training or operation.is_scraping:
                return False
            return True
        return operation.operation_type in covered

    def evaluate_with_attestation(
        self,
        classification: AkuOkuClassificationResult,
        authority_result: AuthorityValidationResult,
        operation: OperationContext,
        attestation: Optional[AuthorityAttestation],
    ) -> EscalationResult:
        """Determine level, optionally verifying an AuthorityAttestation."""
        view = AkuOkuClassificationView(classification, authority_result)
        base = self.determine_level(view, authority_result, operation)

        if base.level != GovernanceEscalationLevel.RED:
            return base
        if attestation is None:
            return base
        if not self.verify_authority_attestation(attestation):
            return base
        if not self._validate_attestation_scope(attestation, operation):
            return EscalationResult(
                element_id=classification.data_element_id,
                level=GovernanceEscalationLevel.RED,
                classification=view,
                authority_result=authority_result,
                operation=operation,
                rationale=(
                    f"Attestation scope '{attestation.scope}' does not cover "
                    f"operation '{operation.operation_type}' — remains RED"
                ),
                requires_crypto_proof=True,
                allow_admin_override=True,
            )

        # De-escalate based on category
        if (
            classification.primary_category == AkuOkuCategory.O
            and operation.scope == "local"
            and operation.operation_type == "clinical_use"
        ):
            return EscalationResult(
                element_id=classification.data_element_id,
                level=GovernanceEscalationLevel.YELLOW,
                classification=view,
                authority_result=authority_result,
                operation=operation,
                rationale="Red de-escalated to Yellow via valid attestation — proceed with audit",
            )

        if classification.primary_category == AkuOkuCategory.A:
            return EscalationResult(
                element_id=classification.data_element_id,
                level=GovernanceEscalationLevel.GREEN,
                classification=view,
                authority_result=authority_result,
                operation=operation,
                rationale="Red de-escalated to Green via valid attestation — clear to proceed",
            )

        return EscalationResult(
            element_id=classification.data_element_id,
            level=GovernanceEscalationLevel.YELLOW,
            classification=view,
            authority_result=authority_result,
            operation=operation,
            rationale="Red de-escalated via valid attestation — proceed with audit",
        )

    # ------------------------------------------------------------------
    # Amber: Hold record creation + expiry check
    # ------------------------------------------------------------------

    def create_hold_record(
        self,
        escalation: EscalationResult,
        *,
        authority_body: Optional[str] = None,
        ttl_hours: int = _DEFAULT_HOLD_TTL_HOURS,
    ) -> AuthorityHoldRecord:
        from datetime import timedelta

        now = _now_iso()
        expiry_dt = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)

        return AuthorityHoldRecord(
            hold_id=f"hold_{uuid4().hex[:12]}",
            element_id=escalation.element_id,
            escalation=escalation,
            authority_body=authority_body,
            notification_sent_at=now,
            status="pending_review",
            expires_at=expiry_dt.isoformat(),
        )

    def check_hold_expiry(
        self, hold: AuthorityHoldRecord
    ) -> AuthorityHoldRecord:
        if hold.status not in ("pending_review",):
            return hold
        if not hold.is_expired():
            return hold
        return AuthorityHoldRecord(
            hold_id=hold.hold_id,
            element_id=hold.element_id,
            escalation=hold.escalation,
            authority_body=hold.authority_body,
            notification_sent_at=hold.notification_sent_at,
            status="expired",
            expires_at=hold.expires_at,
            resolved_at=_now_iso(),
            resolution="Hold expired — treated as denied",
        )

    # ------------------------------------------------------------------
    # Black: Prohibition record
    # ------------------------------------------------------------------

    @staticmethod
    def create_black_prohibition(
        escalation: EscalationResult,
        classification: AkuOkuClassificationResult,
        *,
        operation: Optional[OperationContext] = None,
    ) -> BlackProhibitionRecord:
        reason_map: dict[str, str] = {
            "Sale of oku data — hard stop": "data_sale",
            "Model training on oku data — hard stop": "model_training",
            "Scraping oku data — hard stop": "scraping",
        }
        return BlackProhibitionRecord(
            record_id=f"black_{uuid4().hex[:12]}",
            element_id=escalation.element_id,
            operation=operation or escalation.operation,
            classification=classification,
            prohibition_reason=reason_map.get(
                escalation.rationale, "unknown"
            ),
            detected_at=escalation.determined_at,
        )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _element_id_from(classification: ClassificationProtocol) -> str:
    """Extract element_id from a protocol-conforming classification.

    Tries ``data_element_id`` (aku/oku convention) then falls back to
    ``element_id`` or a generated value.
    """
    raw = classification
    if hasattr(raw, "data_element_id"):
        return getattr(raw, "data_element_id")  # type: ignore[no-any-return]
    if hasattr(raw, "element_id"):
        return getattr(raw, "element_id")  # type: ignore[no-any-return]
    return f"unknown_{uuid4().hex[:8]}"


def _rationale_for(
    level: GovernanceEscalationLevel,
    classification: ClassificationProtocol,
) -> str:
    """Generate a fallback rationale for a given level + classification."""
    cat = classification.data_category
    if level == GovernanceEscalationLevel.GREEN:
        return f"{cat}-category operation — clear to proceed"
    if level == GovernanceEscalationLevel.YELLOW:
        return f"{cat}-category operation — proceed with audit"
    if level == GovernanceEscalationLevel.AMBER:
        return f"{cat}-category operation — hold for review"
    if level == GovernanceEscalationLevel.RED:
        return f"{cat}-category operation — block pending proof"
    if level == GovernanceEscalationLevel.BLACK:
        return f"{cat}-category operation — hard stop"
    return "Unknown level"


# ---------------------------------------------------------------------------
# Re-exports for backward compatibility
# ---------------------------------------------------------------------------

__all__ = [
    # From escalation_protocol
    "GovernanceEscalationLevel",
    "OperationContext",
    "EscalationResult",
    # Adapter
    "AkuOkuClassificationView",
    # Domain-specific types
    "HeldElement",
    "AuthorityHoldRecord",
    "AuthorityAttestation",
    "BlackProhibitionRecord",
    # Engine
    "GovernanceEscalationEngine",
    # Decision rules
    "_AKU_OKU_DECISION_RULES",
]
