"""Workflow record data model and store protocol.

Defines the foundational types for workflow record persistence:
- WorkflowEvaluation  -- evaluation results linked to a workflow record.
- WorkflowRecord      -- immutable capture of a submitted workflow form.
- WorkflowRecordStore -- abstract protocol for storage backends.

Tasks 2-9 depend on these types.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal, Protocol

from src.protocols.runtime.audit.schema import WorkflowStep


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    """Return current UTC time as an ISO 8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _new_record_id() -> str:
    """Return a new hex UUID string (uuid4)."""
    return uuid.uuid4().hex


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class WorkflowEvaluation:
    """Evaluation results linked to a workflow record."""

    gaps_found: int
    gap_labels: list[str]
    rule_ids: list[str]
    total_weight: float
    assessed_at: str | None = None          # ISO 8601
    regression: bool = False                 # true if new gaps vs prior baseline
    prior_record_id: str | None = None      # chain to prior version of same workflow


@dataclass
class WorkflowRecord:
    """Immutable capture of a submitted workflow form + evaluation linkage.

    All required fields should be provided at construction time.  Fields marked
    with a default are typically populated after initial save.
    """

    record_id: str                           # UUID hex
    workflow_name: str
    description: str | None
    submitted_steps: list[WorkflowStep] = field(default_factory=list)
    raw_submission: dict | None = None       # zero-loss original payload
    source: Literal["monitor", "evf"] = "monitor"

    # Submit metadata
    org_id: str = ""
    submitted_at: str = ""                   # ISO 8601
    submitted_by: str | None = None          # owner_id / actor_user_id
    session_id: str | None = None            # EVF session or monitor session ID

    # Upload metadata (populated when submission came from upload)
    upload_id: str | None = None
    object_key: str | None = None
    parse_status: str | None = None
    parse_error: str | None = None
    unmapped_fields: list[str] | None = None

    # Evaluation linkage (populated after evaluation completes)
    evaluation: WorkflowEvaluation | None = None


# ---------------------------------------------------------------------------
# Store protocol
# ---------------------------------------------------------------------------


class WorkflowRecordStore(Protocol):
    """Storage protocol for WorkflowRecord persistence.

    Backend implementations:
      - JSONFileWorkflowRecordStore (monitor path)
      - SupabaseWorkflowRecordStore  (EVF path)
    """

    def save(self, record: WorkflowRecord) -> str:
        """Persist *record* and return its ``record_id``."""
        ...

    def get(self, record_id: str) -> WorkflowRecord | None:
        """Retrieve a record by ``record_id``, or ``None`` if not found."""
        ...

    def list_by_org(self, org_id: str) -> list[WorkflowRecord]:
        """Return all records for an org, newest first."""
        ...

    def list_by_workflow(
        self, workflow_name: str, org_id: str
    ) -> list[WorkflowRecord]:
        """Return all versions of a named workflow for the org, newest first."""
        ...

    def update_evaluation(
        self, record_id: str, evaluation: WorkflowEvaluation
    ) -> None:
        """Attach *evaluation* to the record identified by *record_id*."""
        ...
