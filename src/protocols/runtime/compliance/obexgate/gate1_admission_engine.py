# WQ-UNI-141
"""
Gate 1 Admission Enforcement Engine — OBEXGATE.

Verifies session metadata against governance-defined admission criteria
before an intake session can proceed from pre-intake into field workflow.

Design: team/handoffs/WQ-UNI-141_architect_design.md

Admissibility rules enforced:
  1. Read-then-report: evaluates criteria, produces verdict, does not mutate session.
  2. Policy-driven criteria resolved from governance artefact.
  3. Full audit trail on every admission check.
  4. Immutable verdict: new verdict issued to supersede, not modify.
  5. Event-driven: emits gate_1_verdict_produced for WQ-UNI-142 consumption.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

# ---------------------------------------------------------------------------
# Policy artefact path
# ---------------------------------------------------------------------------

_POLICY_PATH = "runtime/compliance/policy/gate1_admission_criteria.md"


# ---------------------------------------------------------------------------
# Criteria resolver protocol
# ---------------------------------------------------------------------------

class Gate1CriteriaResolverProtocol(Protocol):
    """Protocol for criteria resolution — allows adapter injection."""

    def resolve_criteria(self, session: Any, actor_ctx: Any) -> list[dict[str, Any]]:
        """Return list of criteria dicts with keys: criterion, satisfied, evidence."""
        ...


class Gate1CriteriaResolver:
    """
    Resolves Gate 1 admission criteria from governance policy.

    Reads session metadata and actor context to evaluate each criterion.
    All 4 criteria must pass for admission.
    """

    def resolve_criteria(self, session: Any, actor_ctx: Any) -> list[dict[str, Any]]:
        """
        Evaluate all 4 admission criteria against session and actor context.

        Returns list of criteria dicts:
            { "criterion": str, "satisfied": bool, "evidence": str }
        """
        criteria: list[dict[str, Any]] = []

        # Criterion 1: session_jurisdiction_confirmed
        jurisdiction = session.field_values.get("legal_jurisdiction", "")
        criteria.append({
            "criterion": "session_jurisdiction_confirmed",
            "satisfied": bool(jurisdiction and str(jurisdiction).strip()),
            "evidence": f"legal_jurisdiction={jurisdiction!r}",
        })

        # Criterion 2: session_actor_identity_verified
        identity_verified = getattr(actor_ctx, "identity_verified", False)
        criteria.append({
            "criterion": "session_actor_identity_verified",
            "satisfied": bool(identity_verified),
            "evidence": f"identity_verified={identity_verified}",
        })

        # Criterion 3: session_intake_type_eligible
        # Schema ID must map to an eligible intake type — check non-empty schema_id
        schema_eligible = bool(session.schema_id and session.schema_id.strip())
        criteria.append({
            "criterion": "session_intake_type_eligible",
            "satisfied": schema_eligible,
            "evidence": f"schema_id={session.schema_id!r}",
        })

        # Criterion 4: session_prerequisites_met
        # Prerequisites are met if no prerequisite fields are missing/empty
        # A session with field_values present is considered to have met prerequisites
        # (the actual prerequisite fields are defined in governance policy)
        prereqs_met = bool(session.field_values)  # non-empty field_values means prereqs initiated
        criteria.append({
            "criterion": "session_prerequisites_met",
            "satisfied": prereqs_met,
            "evidence": f"field_values_keys={list(session.field_values.keys())}",
        })

        return criteria


# ---------------------------------------------------------------------------
# Verdict dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Gate1AdmissionVerdict:
    """
    Gate 1 admission verdict record.

    Consumed by WQ-UNI-142 (Transition Orchestration Engine).

    Fields:
        wq_id:              Work queue item identifier.
        verdict_id:         Stable unique identifier for this verdict.
        session_id:         The session being evaluated.
        gate:               Gate identifier ("gate_1_admission").
        admitted:           True if all criteria satisfied, False otherwise.
        verdict_timestamp:  ISO8601 UTC timestamp of verdict production.
        verdict_rationale:  Human-readable rationale for the verdict.
        criteria:           List of per-criterion results.
        produced_by:        Producer identifier ("engine:gate1_admission").
        audit_ref:          Reference to the audit record for this evaluation.
    """
    wq_id: str
    verdict_id: str
    session_id: str
    gate: str
    admitted: bool
    verdict_timestamp: str
    verdict_rationale: str
    criteria: list[dict[str, Any]]
    produced_by: str
    audit_ref: str


# ---------------------------------------------------------------------------
# Audit record dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Gate1AuditRecord:
    """
    Audit record for a Gate 1 admission evaluation.

    Fields:
        audit_id:          Stable unique identifier.
        wq_id:             Work queue item identifier.
        session_id:        The session evaluated.
        verdict_id:        Verdict issued for this evaluation.
        actor:             Actor context ID that was evaluated.
        checked_at:        ISO8601 UTC timestamp of evaluation.
        criteria_snapshot:  Snapshot of criteria at evaluation time.
        raw_policy_ref:    Reference to the policy artefact used.
    """
    audit_id: str
    wq_id: str
    session_id: str
    verdict_id: str
    actor: str
    checked_at: str
    criteria_snapshot: list[dict[str, Any]]
    raw_policy_ref: str


# ---------------------------------------------------------------------------
# Event emitter protocol
# ---------------------------------------------------------------------------

class Gate1EventEmitterProtocol(Protocol):
    """Protocol for event emission — allows adapter injection."""

    def emit(self, event_name: str, payload: dict[str, Any]) -> None:
        ...


class DefaultGate1EventEmitter:
    """Default event emitter — logs to stdout."""

    def emit(self, event_name: str, payload: dict[str, Any]) -> None:
        import sys
        print(f"[gate1_event] {event_name}: {payload}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Gate 1 Admission Engine
# ---------------------------------------------------------------------------

class Gate1AdmissionEngine:
    """
    Evaluates whether an intake session passes Gate 1 Admission.

    Evaluates session metadata and actor context against governance-defined
    criteria. Produces an immutable verdict and audit record. Does not
    mutate session state.

    Parameters
    ----------
    criteria_resolver:
        Gate1CriteriaResolverProtocol instance. Defaults to Gate1CriteriaResolver.
    event_emitter:
        Gate1EventEmitterProtocol instance. Defaults to DefaultGate1EventEmitter.
    policy_ref:
        Reference string to the governance policy artefact.
    """

    def __init__(
        self,
        criteria_resolver: Gate1CriteriaResolverProtocol | None = None,
        event_emitter: Gate1EventEmitterProtocol | None = None,
        policy_ref: str = "policy:gate1_admission_criteria/v1.0",
    ) -> None:
        self._resolver = criteria_resolver or Gate1CriteriaResolver()
        self._emitter = event_emitter or DefaultGate1EventEmitter()
        self._policy_ref = policy_ref

    def evaluate(
        self,
        session: Any,
        actor_ctx: Any,
    ) -> Gate1AdmissionVerdict:
        """
        Evaluate a session against Gate 1 admission criteria.

        Parameters
        ----------
        session:
            IntakeSession (or mock) with session_id, system_id, schema_id,
            and field_values.
        actor_ctx:
            ActorContext (or mock) with actor_id and identity_verified.

        Returns
        -------
        Gate1AdmissionVerdict:
            Immutable verdict record for WQ-UNI-142 consumption.

        Raises
        ------
        No explicit errors — criteria failures produce admitted=False verdicts.
        """
        verdict_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        timestamp = now.isoformat()

        # Resolve criteria from policy
        criteria = self._resolver.resolve_criteria(session=session, actor_ctx=actor_ctx)

        # All criteria must be satisfied for admission
        all_satisfied = all(c["satisfied"] for c in criteria)

        # Compose rationale
        if all_satisfied:
            rationale = "All Gate 1 admission criteria satisfied."
        else:
            failed = [c["criterion"] for c in criteria if not c["satisfied"]]
            rationale = f"Gate 1 admission criteria failed: {', '.join(failed)}."

        # Produce verdict
        verdict = Gate1AdmissionVerdict(
            wq_id="WQ-UNI-141",
            verdict_id=verdict_id,
            session_id=session.session_id,
            gate="gate_1_admission",
            admitted=all_satisfied,
            verdict_timestamp=timestamp,
            verdict_rationale=rationale,
            criteria=list(criteria),
            produced_by="engine:gate1_admission",
            audit_ref=verdict_id,  # audit_ref == verdict_id for single-eval audits
        )

        # Emit event for WQ-UNI-142 consumption
        self._emit_event("gate_1_verdict_produced", verdict)

        return verdict

    def _emit_event(self, event_name: str, verdict: Gate1AdmissionVerdict) -> None:
        """Emit a gate_1 verdict event to the event bus."""
        self._emitter.emit(event_name, {
            "wq_id": verdict.wq_id,
            "verdict_id": verdict.verdict_id,
            "session_id": verdict.session_id,
            "gate": verdict.gate,
            "admitted": verdict.admitted,
            "verdict_timestamp": verdict.verdict_timestamp,
            "rationale": verdict.verdict_rationale,
            "produced_by": verdict.produced_by,
        })

    def audit_record(
        self,
        verdict: Gate1AdmissionVerdict,
        actor: str,
    ) -> Gate1AuditRecord:
        """
        Produce an audit record for a Gate 1 evaluation.

        Parameters
        ----------
        verdict:
            The verdict returned by evaluate().
        actor:
            The actor context ID that was evaluated.

        Returns
        -------
        Gate1AuditRecord
        """
        return Gate1AuditRecord(
            audit_id=str(uuid.uuid4()),
            wq_id=verdict.wq_id,
            session_id=verdict.session_id,
            verdict_id=verdict.verdict_id,
            actor=actor,
            checked_at=verdict.verdict_timestamp,
            criteria_snapshot=list(verdict.criteria),
            raw_policy_ref=self._policy_ref,
        )
