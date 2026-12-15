"""
RBAC data models — WQ-UNI-146.

Defines ActorContext (the interface contract consumed by WQ-UNI-147) and
RuntimeAction enum (enforceable runtime actions).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class RuntimeAction(str, Enum):
    """
    Enforceable runtime actions at the EVF intake engine layer.

    Extensible — add new actions as the system grows.
    These are runtime-plane actions, NOT governance-plane mutations
    (governance-plane is handled by OBEXGATE enforcement_gate.py).
    """

    SUBMIT_FIELD_VALUE = "submit_field_value"
    BIND_EVIDENCE = "bind_evidence"
    FINALIZE_SUBMISSION = "finalize_submission"
    RUN_EVALUATION = "run_evaluation"
    # WQ-UNI-219: Usage Visibility API actions
    READ_USAGE_METRICS = "read_usage_metrics"
    READ_USAGE_TRENDS = "read_usage_trends"
    READ_USAGE_TIER = "read_usage_tier"
    # WQ-UNI-492: Client evidence document actions
    UPLOAD_DOCUMENT = "upload_document"
    VIEW_EVIDENCE_DOCUMENT = "view_evidence_document"
    # WQ-UNI-3356: Disputed Evidence workflow actions
    OPEN_DISPUTE = "open_dispute"
    LIST_DISPUTES = "list_disputes"
    TRANSITION_DISPUTE = "transition_dispute"
    # WQ-UNI-3375: Reviewer Calibration ledger actions
    READ_REVIEWER_CALIBRATION = "read_reviewer_calibration"
    WRITE_REVIEWER_CALIBRATION = "write_reviewer_calibration"


@dataclass(frozen=True)
class ActorContext:
    """
    Carries actor identity through a runtime action.

    Produced by intake engine methods after RBAC enforcement;
    consumed by WQ-UNI-147 (Action Attribution) for writing
    action attribution records.

    Parameters
    ----------
    actor: str
        Canonical role name resolved from role_descriptions.md.
        Examples: "Engineering", "Architect", "qa-tester".
    session_id: str
        The intake session this action was performed on.
    action: RuntimeAction
        The action that was performed.
    temporal_context: str
        ISO8601 UTC timestamp of when the action occurred.
    """

    actor: str
    session_id: str
    action: RuntimeAction
    temporal_context: str

    @classmethod
    def create(
        cls,
        actor: str,
        session_id: str,
        action: RuntimeAction,
    ) -> "ActorContext":
        """
        Factory to create an ActorContext with current UTC timestamp.
        """
        return cls(
            actor=actor,
            session_id=session_id,
            action=action,
            temporal_context=datetime.now(timezone.utc).isoformat(),
        )
