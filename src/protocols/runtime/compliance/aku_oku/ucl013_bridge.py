"""
Aku/Oku → UCL-013 Bridge — WQ-UNI-3087.

Pre-gate bridge that classifies data elements under the Aku/Oku framework,
validates dual-authority (individual + collective), and produces UCL-013
control violations when authority cannot be established.

Designed to run BEFORE governance rule evaluation. Aku/Oku is a data-level
authority gate, not a compliance assessment engine — it checks whether the
system has authority to act on data before governance rules even apply.

Integration point:
    Caller (host_router or ingest layer) invokes evaluate() for IDA tenant
    data elements. If all elements blocked, no governance rules run. If
    mixed, passed elements proceed with classification tags.

Flow per element:
    1. Classify (AkuOkuClassifierEngine)
    2. AMBIGUOUS → stop-default, write UCL-013 violation, block
    3. Validate authority (AkuOkuAuthorityGate)
    4. Authority FAIL → write UCL-013 violation, block
    5. Authority PASS → tag element, persist, trace, pass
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
    SplitHandlingDirective,
)
from src.protocols.runtime.compliance.aku_oku.classifier import AkuOkuClassifierEngine
from src.protocols.runtime.compliance.aku_oku.authority_gate import AkuOkuAuthorityGate
from src.protocols.runtime.compliance.aku_oku.prism_integration import (
    build_o_category_trace,
    should_trace_classification,
)
from src.protocols.runtime.compliance.aku_oku.escalation import (
    AkuOkuClassificationView,
    GovernanceEscalationEngine,
    GovernanceEscalationLevel,
    HeldElement,
    OperationContext,
    AuthorityHoldRecord,
    AuthorityAttestation,
    BlackProhibitionRecord,
)
from src.protocols.runtime.compliance.aku_oku.supabase_persistence import (
    AkuOkuSupabasePersistence,
)
from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
    canonical_incident_emit,
)
from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Input / Output types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DataElementInput:
    """A single data element to classify and validate under Aku/Oku.

    Attributes:
        element_type: Type descriptor (e.g. "face_photo", "clinical_note").
            Must match a key in DEFAULT_CLASSIFICATION_RULES or a custom rule set.
        element_id: Optional unique identifier. Auto-generated if not provided.
        metadata: Optional element metadata for classification and authority
            resolution. May include:
            - content_keywords: list[str] — for split-handling detection
            - field_classification: dict — per-field classification hints
            - o_category_type: str — O-category type for authority resolution
            - specific_authority: str — override authority body
            - collective_consent: bool — collective consent status
            - consent_basis: str — from InDA guardrail v0.5 (individual,
              whanau, hapu, iwi, inda, public)
            - jurisdiction: str — nz_resident_only, nz_sovereign_cloud,
              offshore_permitted
            - permitted_actions: list[str] — allowed actions for this field
            - retention_rule: str — retention policy description
            - review_trigger: str — event/interval triggering authority review
    """

    element_type: str
    element_id: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None


@dataclass(frozen=True)
class ConsentContext:
    """Consent and authority context for a batch of data elements.

    Attributes:
        individual_consent: Whether individual consent has been granted.
        collective_consent: Whether collective/iwi authority has been granted.
            Only checked for O-category content.
        specific_authority: Optional override for the collective authority body.
        o_category_type: Optional override for the O-category type used in
            authority resolution (e.g. "moko_kauae", "iwi_affiliation").
        consent_basis: Optional consent basis tier from InDA guardrail v0.5
            (individual, whanau, hapu, iwi, inda, public).
        operation_jurisdiction: Optional jurisdiction of the current operation
            for cross-checking against field-level contracts.
        requested_action: Optional action being requested (for field-level
            contract authorization check).
    """

    individual_consent: bool = False
    collective_consent: bool = False
    specific_authority: Optional[str] = None
    o_category_type: Optional[str] = None
    consent_basis: Optional[str] = None
    operation_jurisdiction: Optional[str] = None
    requested_action: Optional[str] = None


@dataclass(frozen=True)
class TaggedElement:
    """A data element that passed Aku/Oku authority validation.

    Carries classification metadata for downstream governance rules.

    Attributes:
        element_id: Unique identifier matching the input.
        element_type: Type descriptor from input.
        classification: The classification result.
        authority_result: The authority validation result.
        split_directive: Split-handling directive, if applicable.
        trace: Trace record for O-category/split/ambiguous decisions, if any.
    """

    element_id: str
    element_type: str
    classification: AkuOkuClassificationResult
    authority_result: AuthorityValidationResult
    split_directive: Optional[SplitHandlingDirective] = None
    trace: Optional[AkuOkuTraceRecord] = None


@dataclass(frozen=True)
class BlockedElement:
    """A data element blocked by Aku/Oku authority validation.

    Attributes:
        element_id: Unique identifier matching the input.
        element_type: Type descriptor from input.
        reason: Human-readable reason for the block.
        classification: The classification result (may be AMBIGUOUS).
        authority_result: The authority validation result (failed).
        trace: Trace record for this decision, if applicable.
    """

    element_id: str
    element_type: str
    reason: str
    classification: AkuOkuClassificationResult
    authority_result: AuthorityValidationResult
    trace: Optional[AkuOkuTraceRecord] = None


@dataclass(frozen=True)
class AkuOkuBridgeResult:
    """Result of evaluating a batch of data elements through the Aku/Oku bridge.

    Attributes:
        passed_elements: Elements that passed authority validation.
            Proceed to governance rule evaluation.
        blocked_elements: Elements blocked by authority validation.
            Do not proceed — caller should return blocked response.
        violations: ControlViolationRecords written for blocked elements.
            Feed to EnforcementGate for evaluation.
        traces: Trace records persisted for audit.
    """

    passed_elements: tuple[TaggedElement, ...] = ()
    held_elements: tuple[HeldElement, ...] = ()
    blocked_elements: tuple[BlockedElement, ...] = ()
    violations: tuple[ControlViolationRecord, ...] = ()
    traces: tuple[AkuOkuTraceRecord, ...] = ()


# ---------------------------------------------------------------------------
# Bridge — convenience no-Supabase constructor
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# AkuOkuBridge
# ---------------------------------------------------------------------------


class AkuOkuBridge:
    """Pre-gate bridge: classify + validate authority under Aku/Oku framework.

    Runs before governance rule evaluation. For each data element:
      1. Classify (A/O/AMBIGUOUS)
      2. AMBIGUOUS → stop-default, block, write UCL-013 violation
      3. Validate dual-authority
      4. Authority FAIL → block, write UCL-013 violation
      5. Authority PASS → tag, persist, trace

    Args:
        classifier: AkuOkuClassifierEngine instance.
        authority_gate: AkuOkuAuthorityGate instance.
        violation_writer: ControlViolationWriter for writing UCL-013 violations.
        persistence: Optional Supabase persistence adapter. When provided,
            classification + authority + trace records are persisted.
            Failures are logged and swallowed (non-blocking).
    """

    def __init__(
        self,
        classifier: AkuOkuClassifierEngine,
        authority_gate: AkuOkuAuthorityGate,
        violation_writer: ControlViolationWriter,
        persistence: Optional[AkuOkuSupabasePersistence] = None,
        incident_engine: Optional[IncidentResponseEngine] = None,
        escalation_engine: Optional[GovernanceEscalationEngine] = None,
    ) -> None:
        self._classifier = classifier
        self._authority_gate = authority_gate
        self._violation_writer = violation_writer
        self._persistence = persistence
        self._incident_engine: Optional[IncidentResponseEngine] = (
            incident_engine or IncidentResponseEngine()
        )
        self._escalation_engine = escalation_engine

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate(
        self,
        elements: list[DataElementInput],
        consent: ConsentContext,
        tenant_context: Optional[dict[str, Any]] = None,
        *,
        trace_id: str = "",
        turn_number: int = 1,
        sequence: int = 1,
        operation_context: Optional[OperationContext] = None,
    ) -> AkuOkuBridgeResult:
        """Classify and validate authority for a batch of data elements.

        Args:
            elements: Data elements to evaluate.
            consent: Consent and authority context.
            tenant_context: Optional tenant context (tenant_id, session_id, etc.)
                passed through to Supabase persistence metadata.
            trace_id: Causal trace ID for ControlViolationWriter.
            turn_number: Turn number for ControlViolationWriter.
            sequence: Sequence number for ControlViolationWriter.
            operation_context: Optional OperationContext for escalation engine.
                When provided + escalation engine configured, each element is
                run through the escalation engine after classification +
                authority validation.

        Returns:
            AkuOkuBridgeResult with passed/held/blocked elements and violations.
        """
        tenant_context = tenant_context or {}
        passed: list[TaggedElement] = []
        held: list[HeldElement] = []
        blocked: list[BlockedElement] = []
        violations: list[ControlViolationRecord] = []
        traces: list[AkuOkuTraceRecord] = []

        for element in elements:
            result = self._evaluate_one(element, consent, tenant_context)

            if isinstance(result, _BlockedOutcome):
                # Run escalation engine if configured
                if self._escalation_engine is not None and operation_context is not None:
                    view = AkuOkuClassificationView(
                        result.blocked.classification,
                        result.blocked.authority_result,
                    )
                    esc_result = self._escalation_engine.determine_level(
                        view, result.blocked.authority_result, operation_context,
                    )
                    if esc_result.level == GovernanceEscalationLevel.AMBER:
                        hold_record = self._escalation_engine.create_hold_record(esc_result)
                        held.append(HeldElement(
                            element_id=result.blocked.element_id,
                            element_type=result.blocked.element_type,
                            reason=result.blocked.reason,
                            classification=result.blocked.classification,
                            authority_result=result.blocked.authority_result,
                            escalation=esc_result,
                            trace=result.blocked.trace,
                        ))
                        self._persist_hold_record(hold_record, tenant_context)
                        if result.trace is not None:
                            traces.append(result.trace)
                        continue  # AMBER: held, not blocked

                blocked.append(result.blocked)
                if result.violation is not None:
                    violations.append(result.violation)
                if result.trace is not None:
                    traces.append(result.trace)
            else:
                # Run escalation engine on passed elements too
                if self._escalation_engine is not None and operation_context is not None:
                    view = AkuOkuClassificationView(
                        result.passed.classification,
                        result.passed.authority_result,
                    )
                    esc_result = self._escalation_engine.determine_level(
                        view, result.passed.authority_result, operation_context,
                    )
                    if esc_result.level == GovernanceEscalationLevel.AMBER:
                        hold_record = self._escalation_engine.create_hold_record(esc_result)
                        held.append(HeldElement(
                            element_id=result.passed.element_id,
                            element_type=result.passed.element_type,
                            reason=esc_result.rationale,
                            classification=result.passed.classification,
                            authority_result=result.passed.authority_result,
                            escalation=esc_result,
                            trace=result.passed.trace,
                        ))
                        self._persist_hold_record(hold_record, tenant_context)
                        if result.trace is not None:
                            traces.append(result.trace)
                        continue
                    elif esc_result.level in (
                        GovernanceEscalationLevel.RED,
                        GovernanceEscalationLevel.BLACK,
                    ):
                        blocked.append(BlockedElement(
                            element_id=result.passed.element_id,
                            element_type=result.passed.element_type,
                            reason=esc_result.rationale,
                            classification=result.passed.classification,
                            authority_result=result.passed.authority_result,
                            trace=result.passed.trace,
                        ))
                        if result.trace is not None:
                            traces.append(result.trace)
                        continue

                passed.append(result.passed)
                if result.trace is not None:
                    traces.append(result.trace)

        return AkuOkuBridgeResult(
            passed_elements=tuple(passed),
            held_elements=tuple(held),
            blocked_elements=tuple(blocked),
            violations=tuple(violations),
            traces=tuple(traces),
        )

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _evaluate_one(
        self,
        element: DataElementInput,
        consent: ConsentContext,
        tenant_context: dict[str, Any],
    ) -> _PassedOutcome | _BlockedOutcome:
        """Evaluate a single data element through the Aku/Oku pipeline."""
        element_id = element.element_id or self._generate_id(element.element_type)
        metadata = element.metadata or {}

        # Step 1: Classify
        try:
            classification = self._classifier.classify_element(
                element_type=element.element_type,
                metadata=metadata,
                element_id=element_id,
            )
        except ValueError as exc:
            # Unknown element type — cannot classify, treat as AMBIGUOUS
            return self._fail(
                element_id=element_id,
                element_type=element.element_type,
                reason=str(exc),
                classification=None,
                consent=consent,
                tenant_context=tenant_context,
            )

        # Persist classification (non-blocking)
        self._persist_classification(classification, element.element_type, tenant_context)

        # Step 2: AMBIGUOUS → stop-default
        if classification.primary_category == AkuOkuCategory.AMBIGUOUS:
            return self._fail(
                element_id=element_id,
                element_type=element.element_type,
                reason=(
                    f"Data element '{element_id}' classified as AMBIGUOUS — "
                    f"stop-default. Cannot proceed without clear classification."
                ),
                classification=classification,
                consent=consent,
                tenant_context=tenant_context,
            )

        # Step 3: Validate authority
        auth_context = self._build_auth_context(classification, consent)
        authority_result = self._authority_gate.validate_authority(
            classification=classification,
            individual_consent=consent.individual_consent,
            context=auth_context,
        )

        # Persist authority decision (non-blocking)
        self._persist_authority(classification, authority_result, tenant_context)

        # Step 4: Build trace record if needed
        trace: Optional[AkuOkuTraceRecord] = None
        if should_trace_classification(classification):
            trace = build_o_category_trace(classification, authority_result)
            self._persist_trace(trace, tenant_context)

        # Step 5: Check authority result
        if not authority_result.passed:
            violation = self._write_violation(
                element_id=element_id,
                authority_result=authority_result,
                trace_id=tenant_context.get("trace_id", ""),
                turn_number=tenant_context.get("turn_number", 1),
                sequence=tenant_context.get("sequence", 1),
            )
            reason = self._authority_gate.produce_plain_language_explanation(authority_result)
            return _BlockedOutcome(
                blocked=BlockedElement(
                    element_id=element_id,
                    element_type=element.element_type,
                    reason=reason,
                    classification=classification,
                    authority_result=authority_result,
                    trace=trace,
                ),
                violation=violation,
                trace=trace,
            )

        # Step 6: Detect split handling
        split_directive: Optional[SplitHandlingDirective] = None
        if classification.requires_split_handling:
            split_directive = self._classifier.detect_split_handling(
                classification, metadata
            )
            if split_directive is not None:
                self._persist_split_directive(split_directive, tenant_context)

        return _PassedOutcome(
            passed=TaggedElement(
                element_id=element_id,
                element_type=element.element_type,
                classification=classification,
                authority_result=authority_result,
                split_directive=split_directive,
                trace=trace,
            ),
            trace=trace,
        )

    # ------------------------------------------------------------------
    # Failure helper
    # ------------------------------------------------------------------

    def _fail(
        self,
        element_id: str,
        element_type: str,
        reason: str,
        classification: Optional[AkuOkuClassificationResult],
        consent: ConsentContext,
        tenant_context: dict[str, Any],
    ) -> _BlockedOutcome:
        """Produce a blocked outcome for an element that failed classification."""
        from src.protocols.runtime.compliance.aku_oku.schema import AkuOkuCategory

        now = _now_iso()

        # Build a synthetic classification if none provided
        if classification is None:
            classification = AkuOkuClassificationResult(
                data_element_id=element_id,
                primary_category=AkuOkuCategory.AMBIGUOUS,
                secondary_categories=(),
                confidence=0.0,
                classification_basis=reason,
                requires_split_handling=False,
                requires_collective_authority=False,
                classified_at=now,
            )

        # Build a failed authority result
        authority_result = AuthorityValidationResult(
            data_element_id=element_id,
            category=classification.primary_category,
            individual_consent_granted=consent.individual_consent,
            collective_authority_granted=None,
            collective_authority_body=None,
            authority_basis=f"Classification failed: {reason}",
            validated_at=now,
            passed=False,
        )

        # Write violation
        violation = self._write_violation(
            element_id=element_id,
            authority_result=authority_result,
            trace_id=tenant_context.get("trace_id", ""),
            turn_number=tenant_context.get("turn_number", 1),
            sequence=tenant_context.get("sequence", 1),
        )

        # Build trace for audit
        trace: Optional[AkuOkuTraceRecord] = None
        if should_trace_classification(classification):
            trace = build_o_category_trace(classification, authority_result)
            self._persist_trace(trace, tenant_context)

        return _BlockedOutcome(
            blocked=BlockedElement(
                element_id=element_id,
                element_type=element_type,
                reason=reason,
                classification=classification,
                authority_result=authority_result,
                trace=trace,
            ),
            violation=violation,
            trace=trace,
        )

    # ------------------------------------------------------------------
    # Violation writing
    # ------------------------------------------------------------------

    def _write_violation(
        self,
        element_id: str,
        authority_result: AuthorityValidationResult,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> ControlViolationRecord:
        """Write a UCL-013 control violation for an authority failure.

        Returns the written ControlViolationRecord for downstream processing.
        """
        record = ControlViolationRecord(
            control_id="UCL-013",
            rule_id=f"aku_oku_authority_{element_id}",
            actor_id=element_id,
            violation_type="aku_oku_authority_failure",
            detected_at=authority_result.validated_at,
            blocked=True,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "Aku/Oku framework — authority validation failed for "
                f"category {authority_result.category.value}. "
                "Aku/Oku is a T1 never-exceptionable authority gate."
            ),
        )
        try:
            self._violation_writer.write(
                violation=record,
                trace_id=trace_id or f"aku-oku-{uuid4().hex[:12]}",
                turn_number=turn_number,
                sequence=sequence,
            )
            if self._incident_engine is not None:
                try:
                    canonical_incident_emit(record, engine=self._incident_engine)
                except Exception:
                    pass  # Non-blocking — emit failure must not break authority gate
        except Exception as exc:
            logger.warning("Aku/Oku violation write failed: %s", exc)
        return record

    # ------------------------------------------------------------------
    # Persistence helpers (non-blocking)
    # ------------------------------------------------------------------

    def _persist_classification(
        self,
        classification: AkuOkuClassificationResult,
        element_type: str,
        tenant_context: dict[str, Any],
    ) -> None:
        """Persist classification to Supabase (non-blocking)."""
        if self._persistence is None:
            return
        try:
            self._persistence.write_classification(
                classification, element_type, metadata=tenant_context
            )
        except Exception as exc:
            logger.warning("Aku/Oku classification persist failed: %s", exc)

    def _persist_authority(
        self,
        classification: AkuOkuClassificationResult,
        authority: AuthorityValidationResult,
        tenant_context: dict[str, Any],
    ) -> None:
        """Persist authority decision to Supabase (non-blocking)."""
        if self._persistence is None:
            return
        try:
            self._persistence.write_authority_decision(
                authority, metadata=tenant_context
            )
        except Exception as exc:
            logger.warning("Aku/Oku authority persist failed: %s", exc)

    def _persist_split_directive(
        self,
        directive: SplitHandlingDirective,
        tenant_context: dict[str, Any],
    ) -> None:
        """Persist split directive to Supabase (non-blocking)."""
        if self._persistence is None:
            return
        try:
            self._persistence.write_split_directive(directive)
        except Exception as exc:
            logger.warning("Aku/Oku split directive persist failed: %s", exc)

    def _persist_trace(
        self,
        trace: AkuOkuTraceRecord,
        tenant_context: dict[str, Any],
    ) -> None:
        """Persist trace record to Supabase (non-blocking)."""
        if self._persistence is None:
            return
        try:
            self._persistence.write_trace_record(trace)
        except Exception as exc:
            logger.warning("Aku/Oku trace persist failed: %s", exc)

    def _persist_hold_record(
        self,
        hold: AuthorityHoldRecord,
        tenant_context: dict[str, Any],
    ) -> None:
        """Persist Amber hold record to Supabase (non-blocking)."""
        if self._persistence is None:
            return
        try:
            self._persistence.write_authority_hold(hold)
        except Exception as exc:
            logger.warning("Aku/Oku hold record persist failed: %s", exc)

    @staticmethod
    def _generate_id(element_type: str) -> str:
        """Generate a unique element ID."""
        return f"{element_type}_{uuid4().hex[:12]}"

    @staticmethod
    def _build_auth_context(
        classification: AkuOkuClassificationResult,
        consent: ConsentContext,
    ) -> dict[str, Any]:
        """Build authority context dict from consent context.

        Only includes collective_consent when O-category content is present.
        Passes through consent_basis, operation_jurisdiction, and requested_action
        for field-level contract enforcement (InDA guardrail v0.5).
        """
        ctx: dict[str, Any] = {}
        if classification.requires_collective_authority:
            ctx["collective_consent"] = consent.collective_consent
            if consent.specific_authority:
                ctx["specific_authority"] = consent.specific_authority
            if consent.o_category_type:
                ctx["o_category_type"] = consent.o_category_type
        if consent.consent_basis is not None:
            ctx["consent_basis"] = consent.consent_basis
        if consent.operation_jurisdiction is not None:
            ctx["operation_jurisdiction"] = consent.operation_jurisdiction
        if consent.requested_action is not None:
            ctx["requested_action"] = consent.requested_action
        return ctx


# ---------------------------------------------------------------------------
# Internal outcome types (not part of public API)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _PassedOutcome:
    passed: TaggedElement
    trace: Optional[AkuOkuTraceRecord] = None


@dataclass(frozen=True)
class _BlockedOutcome:
    blocked: BlockedElement
    violation: Optional[ControlViolationRecord] = None
    trace: Optional[AkuOkuTraceRecord] = None
