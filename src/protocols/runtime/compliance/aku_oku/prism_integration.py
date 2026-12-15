"""
PRISM Decision Trace Integration — WQ-UNI-3087.

Integrates Aku/Oku governance decisions into the PRISM decision trace pipeline.
O-category and split-handling decisions produce replayable trace records that
satisfy the attribution and independent auditability requirements from the
Q4 operational plan confirmed with Lisa Pizzoni (InDA) on 2026-04-20.

Attribution invariant (enforced):
    Every trace record for Aku/Oku-driven decisions must:
    1. Name the Aku/Oku framework explicitly.
    2. Record the framework's origin (InDA / Lisa Pizzoni) permanently.
    3. Be independently auditable by InDA without any party's involvement.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
    AkuOkuClassificationResult,
    AkuOkuTraceRecord,
    AuthorityValidationResult,
    AKU_OKU_FRAMEWORK_ORIGIN,
)
from src.protocols.runtime.compliance.aku_oku.escalation import (
    EscalationResult,
    GovernanceEscalationLevel,
)


def _now_iso() -> str:
    """Return current UTC timestamp as ISO8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _generate_trace_id() -> str:
    """Generate a unique trace ID for an Aku/Oku decision trace."""
    return f"aku_oku:{uuid.uuid4().hex}"


# ---------------------------------------------------------------------------
# Public API functions
# ---------------------------------------------------------------------------

def should_trace_classification(
    classification: AkuOkuClassificationResult,
) -> bool:
    """Determine whether a classification warrants a PRISM trace record.

    Currently, traces are produced for:
    - Any EXCLUDED classification (hard-stop evidence for audit).
    - Any O-category primary classification.
    - Any split-handling case (O-category present in secondary_categories).
    - Any AMBIGUOUS result (for audit trail completeness).

    Args:
        classification: The classification result to evaluate.

    Returns:
        True if a trace should be produced.
    """
    if classification.primary_category == AkuOkuCategory.EXCLUDED:
        return True
    if classification.primary_category == AkuOkuCategory.O:
        return True
    if classification.requires_collective_authority:
        return True
    if classification.requires_split_handling:
        return True
    if classification.primary_category == AkuOkuCategory.AMBIGUOUS:
        return True
    return False


def build_o_category_trace(
    classification: AkuOkuClassificationResult,
    authority_result: AuthorityValidationResult,
) -> AkuOkuTraceRecord:
    """Build a PRISM-compatible trace record for an Aku/Oku governance decision.

    Produces a replayable trace record for O-category, split-handling, or
    AMBIGUOUS decisions, including which authority body was consulted, what
    consent was granted, and the full attribution chain.

    Args:
        classification:  The classification result to trace.
        authority_result: The authority validation result to trace.

    Returns:
        AkuOkuTraceRecord with full attribution and audit context.
    """
    trace_id = _generate_trace_id()

    authority_body = authority_result.collective_authority_body

    # Build authority result dict, removing None values for serialisation
    auth_dict = authority_result.to_dict()

    return AkuOkuTraceRecord(
        trace_id=trace_id,
        data_element_id=classification.data_element_id,
        framework_name="aku_oku",
        framework_origin=AKU_OKU_FRAMEWORK_ORIGIN,
        classification=classification.to_dict(),
        authority_result=auth_dict,
        authority_body=authority_body,
        traced_at=_now_iso(),
    )


# ---------------------------------------------------------------------------
# AkuOkuPrismIntegration — class-based interface
# ---------------------------------------------------------------------------

class AkuOkuPrismIntegration:
    """Integrates Aku/Oku decisions into the PRISM trace pipeline.

    Produces replayable trace records for O-category authority decisions,
    including which authority body was consulted, what consent was granted,
    and the full attribution chain.

    Usage:
        integration = AkuOkuPrismIntegration()
        if integration.should_trace(classification):
            trace = integration.build_trace(classification, authority_result)
            # Persist trace via the PRISM pipeline
    """

    def should_trace(self, classification: AkuOkuClassificationResult) -> bool:
        """Return True if this classification warrants a PRISM trace.

        Args:
            classification: The classification result to evaluate.

        Returns:
            True if a trace should be produced.
        """
        return should_trace_classification(classification)

    def build_trace(
        self,
        classification: AkuOkuClassificationResult,
        authority_result: AuthorityValidationResult,
    ) -> AkuOkuTraceRecord:
        """Build a PRISM-compatible trace record.

        Args:
            classification:  The classification result to trace.
            authority_result: The authority validation result to trace.

        Returns:
            AkuOkuTraceRecord with full attribution and audit context.
        """
        return build_o_category_trace(classification, authority_result)

    def build_trace_dict(
        self,
        classification: AkuOkuClassificationResult,
        authority_result: AuthorityValidationResult,
    ) -> dict[str, Any]:
        """Build a PRISM-compatible trace record as a plain dict.

        Useful for direct serialisation into the PRISM pipeline.

        Args:
            classification:  The classification result to trace.
            authority_result: The authority validation result to trace.

        Returns:
            Dict representation of the trace record.
        """
        trace = self.build_trace(classification, authority_result)
        return trace.to_dict()

    def should_trace_escalation(
        self, escalation: EscalationResult
    ) -> bool:
        """Determine whether an escalation decision warrants a PRISM trace.

        Traces are produced for AMBER, RED, and BLACK levels only.
        Yellow and Green produce minimal audit logs but no PRISM trace.
        """
        return escalation.level in (
            GovernanceEscalationLevel.AMBER,
            GovernanceEscalationLevel.RED,
            GovernanceEscalationLevel.BLACK,
        )

    def build_escalation_trace(
        self,
        classification: AkuOkuClassificationResult,
        authority_result: AuthorityValidationResult,
        escalation: EscalationResult,
    ) -> AkuOkuTraceRecord:
        """Build a PRISM-compatible trace for an escalation decision.

        Extends the standard trace with escalation level and rationale.
        Used for AMBER+ levels where full trace is required.
        """
        trace = self.build_trace(classification, authority_result)
        # Add escalation-level context to the classification snapshot
        esc_classification = trace.classification.copy()
        esc_classification["escalation_level"] = escalation.level.value
        esc_classification["escalation_rationale"] = escalation.rationale
        esc_classification["requires_hold"] = escalation.requires_hold
        esc_classification["requires_crypto_proof"] = escalation.requires_crypto_proof
        esc_classification["is_hard_stop"] = escalation.is_hard_stop

        return AkuOkuTraceRecord(
            trace_id=trace.trace_id,
            data_element_id=trace.data_element_id,
            framework_name=trace.framework_name,
            framework_origin=trace.framework_origin,
            classification=esc_classification,
            authority_result=trace.authority_result,
            authority_body=trace.authority_body,
            traced_at=trace.traced_at,
        )
