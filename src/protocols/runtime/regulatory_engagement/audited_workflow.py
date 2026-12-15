"""
WQ-UNI-3148 — AuditedEngagementWorkflowService.

Wraps EngagementWorkflowService and emits Witness JSONL audit events on every
state-changing operation. Audit-log write failures are logged but never raise
(canonical pattern from runtime/witness/emitter.py).
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .schema import (
    EngagementArtifactLink,
    EngagementStatus,
    EngagementType,
    RegulatorEngagement,
)
from .workflow import EngagementWorkflowService

logger = logging.getLogger(__name__)

WITNESS_LOG_RELPATH = Path("runtime_state") / "witness_events.jsonl"


def _emit(event_type: str, payload: dict, project_root: Optional[Path] = None) -> str:
    event_id = str(uuid.uuid4())
    event = {
        "event_id": event_id,
        "event_type": event_type,
        "emitted_at": datetime.now(timezone.utc).isoformat(),
        "emitted_by": "regulatory_engagement.audited_workflow",
        "ticket_ref": "WQ-UNI-3148",
        **payload,
    }
    path = (project_root or Path.cwd()) / WITNESS_LOG_RELPATH
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception as exc:  # pragma: no cover — defensive only
        logger.error("[regulatory-engagement] witness write failed: %s", exc)
    return event_id


class AuditedEngagementWorkflowService(EngagementWorkflowService):
    """EngagementWorkflowService that emits Witness events on state changes."""

    def __init__(self, *args, project_root: Optional[Path] = None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._project_root = project_root

    def open_engagement(self, *args, **kwargs) -> RegulatorEngagement:
        eng = super().open_engagement(*args, **kwargs)
        _emit(
            "regulatory_engagement.opened",
            {
                "engagement_id": eng.engagement_id,
                "engagement_type": eng.engagement_type.value,
                "regulator": eng.regulator,
                "subject": eng.subject,
            },
            project_root=self._project_root,
        )
        return eng

    def advance_status(self, *args, **kwargs) -> RegulatorEngagement:
        eng = super().advance_status(*args, **kwargs)
        _emit(
            "regulatory_engagement.status_changed",
            {
                "engagement_id": eng.engagement_id,
                "to_status": eng.status.value,
            },
            project_root=self._project_root,
        )
        return eng

    def link_artifact(self, *args, **kwargs) -> EngagementArtifactLink:
        link = super().link_artifact(*args, **kwargs)
        _emit(
            "regulatory_engagement.artifact_linked",
            {
                "engagement_id": link.engagement_id,
                "artifact_id": link.artifact_id,
                "artifact_type": link.artifact_type,
            },
            project_root=self._project_root,
        )
        return link
