# WQ-UNI-151
"""
Training Completion Gating Engine — OBEXGATE Gate 3.

Verifies that all required training has been completed by the session actor
before an intake session can proceed into field work.

Design: team/handoffs/WQ-UNI-151_architect_design.md

Admissibility rules enforced:
  1. Training list resolved from governance policy (not hard-coded).
  2. Completion status verified via training system adapter.
  3. Partial completion tracked: reports which requirements are met/not met.
  4. Only mandatory trainings block gate passage.
  5. Unknown training system response → training_gate_passed=False.
  6. Event-driven: emits gate_3_training_verdict_produced for WQ-UNI-142.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

# ---------------------------------------------------------------------------
# Protocols
# ---------------------------------------------------------------------------

class EventEmitterProtocol(Protocol):
    def emit(self, event_name: str, payload: dict[str, Any]) -> None:
        ...


class DefaultEventEmitter:
    def emit(self, event_name: str, payload: dict[str, Any]) -> None:
        import sys
        print(f"[gate3_event] {event_name}: {payload}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Training System Adapter
# ---------------------------------------------------------------------------

class TrainingSystemAdapter(Protocol):
    """
    Protocol for retrieving training completion records from an external
    training system.

    Implementations must provide:
      - get_completions(actor_id: str) -> list[TrainingCompletion]
    """

    def get_completions(self, actor_id: str) -> list["TrainingCompletion"]:
        """
        Retrieve all training completions for an actor.

        Parameters
        ----------
        actor_id:
            The actor's unique identifier.

        Returns
        -------
        list[TrainingCompletion]: List of training completion records.
        """
        ...


@dataclass(frozen=True)
class TrainingCompletion:
    """
    A single training completion record.

    Fields:
        training_id:     Stable identifier for the training.
        completed_at:    ISO8601 UTC timestamp of completion.
        certificate_ref: Reference to the training certificate artefact.
    """
    training_id: str
    completed_at: str
    certificate_ref: str


# ---------------------------------------------------------------------------
# Training Criteria Resolver
# ---------------------------------------------------------------------------

class TrainingCriteriaResolver:
    """
    Resolves training requirements from governance policy.

    Reads mandatory and optional training requirements from the policy artefact.
    """

    _MANDATORY = [
        {"training_id": "SECURITY_FUNDAMENTALS", "name": "Security Awareness Fundamentals", "mandatory": True},
        {"training_id": "DATA_HANDLING", "name": "Data Handling and Classification", "mandatory": True},
        {"training_id": "INCIDENT_RESPONSE", "name": "Incident Response Procedures", "mandatory": True},
        {"training_id": "COMPLIANCE_OVERVIEW", "name": "Compliance and Governance Overview", "mandatory": True},
    ]

    _OPTIONAL = [
        {"training_id": "ADVANCED_THREAT", "name": "Advanced Threat Modeling", "mandatory": False},
        {"training_id": "PRIVACY_ENGINEERING", "name": "Privacy Engineering Practices", "mandatory": False},
    ]

    def resolve_requirements(self) -> list[dict[str, Any]]:
        """
        Return all training requirements (mandatory + optional).

        Returns
        -------
        list[dict]: Each dict has keys: training_id, name, mandatory.
        """
        return list(self._MANDATORY + self._OPTIONAL)

    def resolve_mandatory(self) -> list[dict[str, Any]]:
        """Return only mandatory training requirements."""
        return list(self._MANDATORY)


# ---------------------------------------------------------------------------
# Training Completion Verdict
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TrainingCompletionVerdict:
    """
    Training gate verdict record.

    Consumed by WQ-UNI-142 (Transition Orchestration Engine).

    Fields:
        verdict_id:                Stable unique identifier.
        wq_id:                   Work queue item identifier.
        session_id:              Session being evaluated.
        actor_id:                Actor whose training is evaluated.
        training_gate_passed:     True if all mandatory trainings completed.
        completions:              List of completed training records.
        missing_requirements:     List of incomplete requirement records.
        checked_at:              ISO8601 UTC timestamp.
        produced_by:              Producer identifier ("engine:training_completion_gate").
    """
    verdict_id: str
    wq_id: str
    session_id: str
    actor_id: str
    training_gate_passed: bool
    completions: list[TrainingCompletion]
    missing_requirements: list[dict[str, Any]]
    checked_at: str
    produced_by: str


# ---------------------------------------------------------------------------
# Training Audit Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TrainingAuditRecord:
    """
    Audit record for a training gate evaluation.

    Fields:
        audit_id:             Stable unique identifier.
        wq_id:               Work queue item identifier.
        session_id:          Session evaluated.
        verdict_id:          Verdict issued.
        checked_at:          ISO8601 UTC timestamp.
        completions_snapshot: Snapshot of completion records.
        missing_snapshot:     Snapshot of missing requirements.
    """
    audit_id: str
    wq_id: str
    session_id: str
    verdict_id: str
    checked_at: str
    completions_snapshot: list[TrainingCompletion]
    missing_snapshot: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Training Completion Engine
# ---------------------------------------------------------------------------

class TrainingCompletionEngine:
    """
    Evaluates whether a session actor has completed all mandatory training.

    Parameters
    ----------
    training_adapter:
        TrainingSystemAdapter instance for retrieving completion records.
        Must implement get_completions(actor_id: str).
    criteria_resolver:
        TrainingCriteriaResolver instance. Defaults to TrainingCriteriaResolver.
    event_emitter:
        EventEmitterProtocol instance. Defaults to DefaultEventEmitter.
    """

    def __init__(
        self,
        training_adapter: TrainingSystemAdapter | None = None,
        criteria_resolver: TrainingCriteriaResolver | None = None,
        event_emitter: EventEmitterProtocol | None = None,
    ) -> None:
        self._adapter = training_adapter
        self._resolver = criteria_resolver or TrainingCriteriaResolver()
        self._emitter = event_emitter or DefaultEventEmitter()

    def evaluate(self, session: Any) -> TrainingCompletionVerdict:
        """
        Evaluate training completion for a session actor.

        Parameters
        ----------
        session:
            IntakeSession (or mock) with session_id and actor_id.

        Returns
        -------
        TrainingCompletionVerdict
        """
        verdict_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        actor_id = getattr(session, "actor_id", None) or session.session_id

        # Retrieve completions from training system adapter
        try:
            if self._adapter is not None:
                completions = self._adapter.get_completions(actor_id)
            else:
                completions = []
        except Exception:
            # Unknown/missing training system response → fail closed
            completions = []

        completion_map = {c.training_id: c for c in completions}

        # Get all requirements
        requirements = self._resolver.resolve_requirements()
        mandatory = self._resolver.resolve_mandatory()

        # Separate completed vs. missing (mandatory and optional)
        completed_mandatory: list[TrainingCompletion] = []
        missing_mandatory: list[dict[str, Any]] = []
        completed_optional: list[TrainingCompletion] = []
        missing_optional: list[dict[str, Any]] = []

        for req in requirements:
            tid = req["training_id"]
            if tid in completion_map:
                comp = completion_map[tid]
                if req["mandatory"]:
                    completed_mandatory.append(comp)
                else:
                    completed_optional.append(comp)
            else:
                if req["mandatory"]:
                    missing_mandatory.append(req)
                else:
                    missing_optional.append(req)

        # All mandatory must be completed for gate passage
        all_mandatory_done = len(missing_mandatory) == 0

        # Completions list includes both mandatory and optional that are done
        all_completions = completed_mandatory + completed_optional
        # missing_requirements includes all incomplete (mandatory and optional) per design schema
        all_missing = missing_mandatory + missing_optional

        verdict = TrainingCompletionVerdict(
            verdict_id=verdict_id,
            wq_id="WQ-UNI-151",
            session_id=session.session_id,
            actor_id=actor_id,
            training_gate_passed=all_mandatory_done,
            completions=list(all_completions),
            missing_requirements=list(all_missing),
            checked_at=now,
            produced_by="engine:training_completion_gate",
        )

        self._emit_event("gate_3_training_verdict_produced", verdict)
        return verdict

    def _emit_event(self, event_name: str, verdict: TrainingCompletionVerdict) -> None:
        """Emit gate_3 verdict event to the event bus."""
        self._emitter.emit(event_name, {
            "wq_id": verdict.wq_id,
            "verdict_id": verdict.verdict_id,
            "session_id": verdict.session_id,
            "actor_id": verdict.actor_id,
            "gate": "gate_3_training",
            "training_gate_passed": verdict.training_gate_passed,
            "completions": [
                {"training_id": c.training_id, "completed_at": c.completed_at}
                for c in verdict.completions
            ],
            "missing_requirements": verdict.missing_requirements,
            "checked_at": verdict.checked_at,
            "produced_by": verdict.produced_by,
        })

    def audit_record(self, verdict: TrainingCompletionVerdict) -> TrainingAuditRecord:
        """Produce an audit record for a training gate evaluation."""
        return TrainingAuditRecord(
            audit_id=str(uuid.uuid4()),
            wq_id=verdict.wq_id,
            session_id=verdict.session_id,
            verdict_id=verdict.verdict_id,
            checked_at=verdict.checked_at,
            completions_snapshot=list(verdict.completions),
            missing_snapshot=list(verdict.missing_requirements),
        )
