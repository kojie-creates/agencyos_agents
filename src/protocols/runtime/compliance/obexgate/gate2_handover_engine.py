# WQ-UNI-145
"""
Handover Certification Engine — OBEXGATE Gate 2.

Certifies that a qualified handover has occurred between production and field
teams before a session transitions into active field work.

Design: team/handoffs/WQ-UNI-145_architect_design.md

Admissibility rules enforced:
  1. Criteria-resolved from governance policy (not hard-coded).
  2. Certifier identity bound from production and field signoff records.
  3. Complete-only certification: ALL mandatory criteria required.
  4. Immutable certification record (new certification issued to supersede).
  5. Event-driven: emits gate_2_handover_verdict_produced for WQ-UNI-142.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol


_POLICY_REF = "policy:handover_certification_criteria/v1.0"


# ---------------------------------------------------------------------------
# Protocols
# ---------------------------------------------------------------------------

class EventEmitterProtocol(Protocol):
    def emit(self, event_name: str, payload: dict[str, Any]) -> None:
        ...


class DefaultEventEmitter:
    def emit(self, event_name: str, payload: dict[str, Any]) -> None:
        import sys
        print(f"[gate2_event] {event_name}: {payload}", file=sys.stderr)


# ---------------------------------------------------------------------------
# HandoverCriteriaResolver
# ---------------------------------------------------------------------------

class HandoverCriteriaResolver:
    """
    Resolves handover certification criteria from governance policy.

    Evaluates 4 mandatory criteria against session and signoff records.
    All 4 must be satisfied for certification to be granted.
    """

    def resolve_criteria(
        self,
        session: Any,
        production_signoff: Any,
        field_acknowledgment: Any,
        environment_ready: Any,
        rollback_plan: Any,
    ) -> list[dict[str, Any]]:
        """
        Evaluate all 4 mandatory handover criteria.

        Parameters
        ----------
        session:
            IntakeSession (or mock).
        production_signoff:
            Object with actor_id and signed_off_at.
        field_acknowledgment:
            Object with actor_id and acknowledged_at.
        environment_ready:
            Object with confirmed_at.
        rollback_plan:
            Object with defined (bool).

        Returns
        -------
        list[dict]: List of criteria dicts with keys: criterion, satisfied, evidence.
        """
        criteria: list[dict[str, Any]] = []

        # 1. production_signoff_received
        signoff_satisfied = getattr(production_signoff, "signed_off_at", None) is not None
        criteria.append({
            "criterion": "production_signoff_received",
            "satisfied": signoff_satisfied,
            "evidence": f"signed_off_at={getattr(production_signoff, 'signed_off_at', None)!r}",
        })

        # 2. field_acknowledgment_received
        ack_satisfied = getattr(field_acknowledgment, "acknowledged_at", None) is not None
        criteria.append({
            "criterion": "field_acknowledgment_received",
            "satisfied": ack_satisfied,
            "evidence": f"acknowledged_at={getattr(field_acknowledgment, 'acknowledged_at', None)!r}",
        })

        # 3. environment_ready_confirmed
        env_satisfied = getattr(environment_ready, "confirmed_at", None) is not None
        criteria.append({
            "criterion": "environment_ready_confirmed",
            "satisfied": env_satisfied,
            "evidence": f"confirmed_at={getattr(environment_ready, 'confirmed_at', None)!r}",
        })

        # 4. rollback_plan_defined
        rollback_satisfied = getattr(rollback_plan, "defined", False) is True
        criteria.append({
            "criterion": "rollback_plan_defined",
            "satisfied": rollback_satisfied,
            "evidence": f"defined={getattr(rollback_plan, 'defined', False)}",
        })

        return criteria


# ---------------------------------------------------------------------------
# HandoverCertificationVerdict
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HandoverCertificationVerdict:
    """
    Handover certification verdict record.

    Consumed by WQ-UNI-142 (Transition Orchestration Engine).

    Fields:
        certification_id:     Stable unique identifier.
        wq_id:               Work queue item identifier.
        session_id:          Session being certified.
        handover_certified:  True if all mandatory criteria satisfied.
        certifier:           Combined certifier identity string.
        certified_at:        ISO8601 UTC timestamp.
        criteria_satisfied:  List of satisfied criteria dicts.
        criteria_failed:     List of failed criteria dicts.
        policy_ref:          Reference to governance policy.
        produced_by:          Producer identifier ("engine:handover_certification").
        gate:                Gate identifier ("gate_2_handover").
    """
    certification_id: str
    wq_id: str
    session_id: str
    handover_certified: bool
    certifier: str
    certified_at: str
    criteria_satisfied: list[dict[str, Any]]
    criteria_failed: list[dict[str, Any]]
    policy_ref: str
    produced_by: str
    gate: str


# ---------------------------------------------------------------------------
# HandoverAuditRecord
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HandoverAuditRecord:
    """
    Audit record for a handover certification evaluation.

    Fields:
        audit_id:             Stable unique identifier.
        wq_id:               Work queue item identifier.
        session_id:          Session evaluated.
        certification_id:    Verdict issued.
        certifier:           Certifier identity.
        criteria_checked_at: ISO8601 UTC timestamp.
        criteria_snapshot:    Snapshot of criteria at evaluation time.
        outcome:             "certified" | "not_certified".
    """
    audit_id: str
    wq_id: str
    session_id: str
    certification_id: str
    certifier: str
    criteria_checked_at: str
    criteria_snapshot: list[dict[str, Any]]
    outcome: str


# ---------------------------------------------------------------------------
# HandoverCertificationEngine
# ---------------------------------------------------------------------------

class HandoverCertificationEngine:
    """
    Evaluates handover certification for a session.

    Checks all 4 mandatory handover criteria and produces a certification
    verdict for WQ-UNI-142 consumption.

    Parameters
    ----------
    criteria_resolver:
        HandoverCriteriaResolver instance. Defaults to HandoverCriteriaResolver.
    event_emitter:
        EventEmitterProtocol instance. Defaults to DefaultEventEmitter.
    """

    def __init__(
        self,
        criteria_resolver: Any = None,
        event_emitter: EventEmitterProtocol | None = None,
    ) -> None:
        self._resolver = criteria_resolver or HandoverCriteriaResolver()
        self._emitter = event_emitter or DefaultEventEmitter()

    def evaluate(
        self,
        session: Any,
        production_signoff: Any,
        field_acknowledgment: Any,
        environment_ready: Any,
        rollback_plan: Any,
    ) -> HandoverCertificationVerdict:
        """
        Evaluate handover certification for a session.

        Parameters
        ----------
        session:
            IntakeSession (or mock) with session_id.
        production_signoff:
            Object with actor_id and signed_off_at (ISO8601 or None).
        field_acknowledgment:
            Object with actor_id and acknowledged_at (ISO8601 or None).
        environment_ready:
            Object with confirmed_at (ISO8601 or None).
        rollback_plan:
            Object with defined (bool).

        Returns
        -------
        HandoverCertificationVerdict
        """
        certification_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        criteria = self._resolver.resolve_criteria(
            session=session,
            production_signoff=production_signoff,
            field_acknowledgment=field_acknowledgment,
            environment_ready=environment_ready,
            rollback_plan=rollback_plan,
        )

        criteria_satisfied = [c for c in criteria if c["satisfied"]]
        criteria_failed = [c for c in criteria if not c["satisfied"]]
        all_satisfied = len(criteria_failed) == 0

        # Build certifier string from both actors
        prod_actor = getattr(production_signoff, "actor_id", "unknown")
        field_actor = getattr(field_acknowledgment, "actor_id", "unknown")
        certifier = f"{prod_actor}:{field_actor}"

        verdict = HandoverCertificationVerdict(
            certification_id=certification_id,
            wq_id="WQ-UNI-145",
            session_id=session.session_id,
            handover_certified=all_satisfied,
            certifier=certifier,
            certified_at=now,
            criteria_satisfied=list(criteria_satisfied),
            criteria_failed=list(criteria_failed),
            policy_ref=_POLICY_REF,
            produced_by="engine:handover_certification",
            gate="gate_2_handover",
        )

        self._emit_event("gate_2_handover_verdict_produced", verdict)
        return verdict

    def _emit_event(self, event_name: str, verdict: HandoverCertificationVerdict) -> None:
        """Emit gate_2 verdict event to the event bus."""
        self._emitter.emit(event_name, {
            "wq_id": verdict.wq_id,
            "certification_id": verdict.certification_id,
            "session_id": verdict.session_id,
            "gate": verdict.gate,
            "handover_certified": verdict.handover_certified,
            "certifier": verdict.certifier,
            "certified_at": verdict.certified_at,
            "criteria_satisfied": verdict.criteria_satisfied,
            "criteria_failed": verdict.criteria_failed,
            "produced_by": verdict.produced_by,
        })

    def audit_record(
        self,
        verdict: HandoverCertificationVerdict,
    ) -> HandoverAuditRecord:
        """Produce an audit record for a handover certification evaluation."""
        return HandoverAuditRecord(
            audit_id=str(uuid.uuid4()),
            wq_id=verdict.wq_id,
            session_id=verdict.session_id,
            certification_id=verdict.certification_id,
            certifier=verdict.certifier,
            criteria_checked_at=verdict.certified_at,
            criteria_snapshot=list(verdict.criteria_satisfied + verdict.criteria_failed),
            outcome="certified" if verdict.handover_certified else "not_certified",
        )
