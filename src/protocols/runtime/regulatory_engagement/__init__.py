"""
runtime.regulatory_engagement — Regulatory Engagement & Challenge Workflow (WQ-384).

Handles regulator inquiries, audit challenges, and compliance disputes systematically.
All interactions are tracked with artifact/decision linkage and structured resolution.

Public surface
--------------
Schema:
    EngagementType          — inquiry, audit_challenge, compliance_dispute, notice
    EngagementStatus        — open, in_progress, pending_response, escalated, resolved, withdrawn
    VALID_TRANSITIONS       — state machine transition map
    RegulatorEngagement     — frozen dataclass for an engagement record
    EngagementArtifactLink  — frozen dataclass linking engagement to artifact/decision
    EngagementStatusEvent   — frozen dataclass for a status transition audit event

Store:
    EngagementStore             — add(), get(), list_all(), list_by_type(),
                                  list_by_status(), list_by_regulator()
    EngagementArtifactLinkStore — add(), get(), list_all(), list_by_engagement(),
                                  list_by_artifact(), list_by_decision()
    EngagementStatusEventStore  — add(), list_by_engagement(), list_all()

Service:
    EngagementWorkflowService   — open_engagement(), advance_status(),
                                  resolve_engagement(), link_artifact(),
                                  get_engagement(), get_status_history(),
                                  get_artifact_links()
"""

from .schema import (
    EngagementType,
    EngagementStatus,
    VALID_TRANSITIONS,
    RegulatorEngagement,
    EngagementArtifactLink,
    EngagementStatusEvent,
    new_id,
    now_iso,
)
from .store import (
    EngagementStore,
    EngagementArtifactLinkStore,
    EngagementStatusEventStore,
)
from .workflow import EngagementWorkflowService

# ---------------------------------------------------------------------------
# WQ-UNI-3148 — process-singleton accessor for live wiring
# ---------------------------------------------------------------------------

_default_service: "EngagementWorkflowService | None" = None


def default_engagement_service() -> "EngagementWorkflowService":
    """Return the process-singleton EngagementWorkflowService.

    Constructs in-memory stores on first call. Wired into the compliance
    orchestrator and PRISM regulatory reports (WQ-UNI-3148).
    """
    global _default_service
    if _default_service is None:
        _default_service = EngagementWorkflowService(
            engagement_store=EngagementStore(),
            link_store=EngagementArtifactLinkStore(),
            event_store=EngagementStatusEventStore(),
        )
    return _default_service


def _reset_default_engagement_service() -> None:
    """Test-only: reset the singleton."""
    global _default_service
    _default_service = None


__all__ = [
    "EngagementType",
    "EngagementStatus",
    "VALID_TRANSITIONS",
    "RegulatorEngagement",
    "EngagementArtifactLink",
    "EngagementStatusEvent",
    "new_id",
    "now_iso",
    "EngagementStore",
    "EngagementArtifactLinkStore",
    "EngagementStatusEventStore",
    "EngagementWorkflowService",
    "default_engagement_service",
]
