"""
Dispute Revalidation Service — WQ-328.

Wires InterpretationDispute lifecycle events to RegulatoryFramework revalidation:
  - When a dispute is raised (DisputeStatus.open), the associated RegulatoryFramework
    is stamped with dispute_id and revalidation_triggered_at via trigger_revalidation().
  - Provides create_override_from_dispute() to create an OverrideRequest linked to
    a dispute, enabling the regulator-override pathway.

References:
- runtime/regulatory_interpretation/store.py — InterpretationStore, DisputeStore
- runtime/regulatory_interpretation/schema.py — InterpretationDispute, DisputeStatus,
  OverrideClassification
- runtime/compliance/regulatory_framework.py — RegulatoryFramework
- runtime/compliance/regulatory_drift.py — trigger_revalidation
- runtime/governance/override_request.py — OverrideRequest, OverrideClassification
- runtime/governance/override_service.py — OverrideService
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.regulatory_drift import trigger_revalidation
from src.protocols.runtime.governance.override_request import (
    OverrideClassification,
    OverrideRequest,
    OverrideStatus,
)
from src.protocols.runtime.regulatory_interpretation.store import DisputeStore, InterpretationStore


class DisputeRevalidationService:
    """
    Connects InterpretationDispute lifecycle events to RegulatoryFramework
    revalidation and override creation.

    Usage:
        service = DisputeRevalidationService(
            interpretation_store=interp_store,
            dispute_store=dispute_store,
            framework_store=framework_store,
        )

        # When a dispute is raised to status OPEN:
        service.handle_dispute_opened(dispute_id, framework_id)

        # To create an OverrideRequest from a dispute:
        override = service.create_override_from_dispute(
            dispute=dispute,
            requesting_actor_id="regulator_agent",
            original_decision_id="gdec_...",
        )
    """

    def __init__(
        self,
        interpretation_store: InterpretationStore,
        dispute_store: DisputeStore,
        framework_store,  # RegulatoryFrameworkStore
    ) -> None:
        self._interp_store = interpretation_store
        self._dispute_store = dispute_store
        self._framework_store = framework_store

    # ------------------------------------------------------------------ #
    # Gap 1: Dispute -> Framework revalidation trigger
    # ------------------------------------------------------------------ #

    def handle_dispute_opened(
        self,
        dispute_id: str,
        framework_id: str,
        validated_at: Optional[str] = None,
        ttl_days: int = 365,
    ) -> object:
        """
        WQ-328 Gap 1: When a dispute is opened, force-revalidate the associated
        RegulatoryFramework and stamp it with the dispute_id.

        This closes the loop: regulator raises a dispute -> framework is flagged
        for revalidation with explicit dispute linkage.

        Args:
            dispute_id:   The InterpretationDispute.dispute_id that triggered revalidation.
            framework_id: The RegulatoryFramework.framework_id to revalidate.
            validated_at: Optional ISO8601 datetime string. Defaults to now.
            ttl_days:     Days until the new expiry. Default 365.

        Returns:
            Updated RegulatoryFramework record.

        Raises:
            KeyError: if framework_id is not found.
            ValueError: if dispute_id is not found.
        """
        dispute = self._dispute_store.get(dispute_id)
        if dispute is None:
            raise ValueError(f"Dispute not found: {dispute_id}")

        framework = trigger_revalidation(
            store=self._framework_store,
            framework_id=framework_id,
            validated_at=validated_at,
            ttl_days=ttl_days,
            dispute_id=dispute_id,
        )
        return framework

    # ------------------------------------------------------------------ #
    # Gap 2: Dispute -> OverrideRequest pathway
    # ------------------------------------------------------------------ #

    def create_override_from_dispute(
        self,
        dispute,  # InterpretationDispute
        requesting_actor_id: str,
        original_decision_id: str,
        target_workflow_id: str,
        target_state_id: str,
        target_trace_id: str,
        expires_at: str,
        reason: str,
        approver_context: Optional[object] = None,  # ApproverAuthorityContext
    ) -> OverrideRequest:
        """
        WQ-328 Gap 2: Create an OverrideRequest that is explicitly linked to
        an InterpretationDispute, using OverrideClassification.REGULATORY_EXCEPTION.

        This establishes the pathway: regulator dispute -> override request ->
        approver pre-adjudication -> approved override -> apply-time enforcement.

        Args:
            dispute:                The InterpretationDispute record linking to this override.
            requesting_actor_id:    Actor requesting the override (e.g. regulator_agent).
            original_decision_id:   The governance_decision that blocked the workflow.
            target_workflow_id:     The workflow being overridden.
            target_state_id:        The governance state being overridden.
            target_trace_id:        The causal trace being overridden.
            expires_at:             ISO8601 UTC — override is invalid after this.
            reason:                 Human-readable justification.
            approver_context:       Optional ApproverAuthorityContext. If provided,
                                    the override is created with status APPROVED.

        Returns:
            OverrideRequest with:
              - classification = REGULATORY_EXCEPTION
              - dispute_id set in notes field (notes stores linkage metadata)
              - status = APPROVED if approver_context provided, else PENDING
        """
        override = OverrideRequest(
            requesting_actor_id=requesting_actor_id,
            reason=f"[DISPUTE:{dispute.dispute_id}] {reason}",
            target_trace_id=target_trace_id,
            target_workflow_id=target_workflow_id,
            target_state_id=target_state_id,
            expires_at=expires_at,
            original_decision_id=original_decision_id,
            classification=OverrideClassification.REGULATORY_EXCEPTION,
            approver_context=approver_context,
            status=OverrideStatus.APPROVED if approver_context else OverrideStatus.PENDING,
        )
        return override
