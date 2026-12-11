"""
WQ-UNI-3149 — DisputeEngagementBridge.

Wires `InterpretationDispute` lifecycle events into:
  - `RegulatorEngagement` workflow (compliance_dispute engagements)
  - `DisputeRevalidationService` (framework revalidation on dispute open)
  - Witness JSONL audit log (regulatory_dispute.opened / .resolved)

Disputes are *peer artifacts* of engagements: they open a `compliance_dispute`
engagement and link themselves via `EngagementArtifactLink(artifact_type=
"interpretation_dispute")`. The engagement state machine itself is unchanged.

References:
- runtime/regulatory_interpretation/dispute_service.py — DisputeRevalidationService
- runtime/regulatory_interpretation/store.py — DisputeStore, InterpretationStore
- runtime/regulatory_engagement/__init__.py — default_engagement_service
- runtime/witness/emitter.py — emit_dispute_event sibling
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Dict, Optional

from src.protocols.runtime.regulatory_engagement import (
    EngagementType,
    EngagementWorkflowService,
    default_engagement_service,
)
from src.protocols.runtime.regulatory_interpretation.dispute_service import (
    DisputeRevalidationService,
)
from src.protocols.runtime.regulatory_interpretation.store import DisputeStore, InterpretationStore
from src.protocols.runtime.witness.emitter import emit_dispute_event


class DisputeEngagementBridge:
    """Bridge `InterpretationDispute` lifecycle to engagement workflow.

    Maintains an in-memory `dispute_id -> engagement_id` map so
    `on_dispute_resolved` can locate the engagement created by
    `on_dispute_opened`.
    """

    def __init__(
        self,
        *,
        dispute_store: DisputeStore,
        interp_store: InterpretationStore,
        framework_store: Optional[Any] = None,
        engagement_service: Optional[EngagementWorkflowService] = None,
        revalidation_service: Optional[DisputeRevalidationService] = None,
        project_root: Optional[Path] = None,
    ) -> None:
        self._disputes = dispute_store
        self._interps = interp_store
        self._framework_store = framework_store
        self._engagements = engagement_service or default_engagement_service()
        if revalidation_service is None and framework_store is not None:
            revalidation_service = DisputeRevalidationService(
                interpretation_store=interp_store,
                dispute_store=dispute_store,
                framework_store=framework_store,
            )
        self._reval = revalidation_service
        self._project_root = project_root
        self._lock = threading.Lock()
        self._dispute_to_engagement: Dict[str, str] = {}

    # ------------------------------------------------------------------ #
    # Dispute -> Engagement
    # ------------------------------------------------------------------ #

    def on_dispute_opened(
        self,
        dispute_id: str,
        *,
        regulator: str,
        received_by: str,
        framework_id: Optional[str] = None,
        subject: Optional[str] = None,
    ) -> str:
        """Open a compliance_dispute engagement linked to this dispute.

        If `framework_id` is provided and a revalidation service is wired,
        triggers framework revalidation via DisputeRevalidationService.

        Returns the new engagement_id.

        Raises:
            ValueError: if dispute_id is not in the store.
        """
        dispute = self._disputes.get(dispute_id)
        if dispute is None:
            raise ValueError(f"Dispute not found: {dispute_id}")

        eng_subject = subject or f"Interpretation dispute {dispute_id}"
        engagement = self._engagements.open_engagement(
            engagement_type=EngagementType.compliance_dispute,
            regulator=regulator,
            subject=eng_subject,
            description=dispute.dispute_reason,
            received_by=received_by,
        )
        self._engagements.link_artifact(
            engagement_id=engagement.engagement_id,
            artifact_id=dispute_id,
            artifact_type="interpretation_dispute",
            description=f"Linked InterpretationDispute {dispute_id}",
            linked_by=received_by,
        )

        revalidated = False
        if framework_id is not None and self._reval is not None:
            self._reval.handle_dispute_opened(
                dispute_id=dispute_id,
                framework_id=framework_id,
            )
            revalidated = True

        with self._lock:
            self._dispute_to_engagement[dispute_id] = engagement.engagement_id

        emit_dispute_event(
            event_type="regulatory_dispute.opened",
            dispute_id=dispute_id,
            engagement_id=engagement.engagement_id,
            framework_id=framework_id,
            interpretation_id=dispute.interpretation_id,
            status=dispute.status.value,
            revalidation_triggered=revalidated,
            project_root=self._project_root,
        )
        return engagement.engagement_id

    def on_dispute_resolved(
        self,
        dispute_id: str,
        *,
        actor: str,
        outcome_summary: str,
    ) -> str:
        """Resolve the engagement linked to this dispute.

        Returns the engagement_id.

        Raises:
            KeyError: if no engagement is registered for the dispute_id.
        """
        with self._lock:
            engagement_id = self._dispute_to_engagement.get(dispute_id)
        if engagement_id is None:
            raise KeyError(f"No engagement registered for dispute: {dispute_id}")

        self._engagements.resolve_engagement(
            engagement_id=engagement_id,
            actor=actor,
            outcome_summary=outcome_summary,
        )

        emit_dispute_event(
            event_type="regulatory_dispute.resolved",
            dispute_id=dispute_id,
            engagement_id=engagement_id,
            framework_id=None,
            interpretation_id=None,
            status="resolved",
            revalidation_triggered=False,
            project_root=self._project_root,
        )
        return engagement_id

    def get_engagement_for_dispute(self, dispute_id: str) -> Optional[str]:
        """Return the engagement_id for a dispute, or None if not opened."""
        with self._lock:
            return self._dispute_to_engagement.get(dispute_id)

    def list_open_disputes(self) -> Dict[str, str]:
        """Return a snapshot of `{dispute_id: engagement_id}` for open mappings."""
        with self._lock:
            return dict(self._dispute_to_engagement)


# ---------------------------------------------------------------------------
# Process-singleton accessor — mirrors WQ-UNI-3148 pattern.
# ---------------------------------------------------------------------------

_default_bridge: Optional[DisputeEngagementBridge] = None
_default_dispute_store: Optional[DisputeStore] = None
_default_interp_store: Optional[InterpretationStore] = None


def default_dispute_bridge() -> DisputeEngagementBridge:
    """Return the process-singleton `DisputeEngagementBridge`.

    Constructs in-memory `DisputeStore` + `InterpretationStore` on first call.
    Framework store is unwired by default; callers needing revalidation must
    construct their own bridge with `framework_store=...`.
    """
    global _default_bridge, _default_dispute_store, _default_interp_store
    if _default_bridge is None:
        _default_dispute_store = DisputeStore()
        _default_interp_store = InterpretationStore()
        _default_bridge = DisputeEngagementBridge(
            dispute_store=_default_dispute_store,
            interp_store=_default_interp_store,
        )
    return _default_bridge


def default_dispute_store() -> DisputeStore:
    """Return the process-singleton `DisputeStore` paired with the bridge."""
    default_dispute_bridge()
    assert _default_dispute_store is not None
    return _default_dispute_store


def _reset_default_dispute_bridge() -> None:
    """Test-only: reset the singleton."""
    global _default_bridge, _default_dispute_store, _default_interp_store
    _default_bridge = None
    _default_dispute_store = None
    _default_interp_store = None
