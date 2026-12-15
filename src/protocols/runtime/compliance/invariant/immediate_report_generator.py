"""
Immediate Report Generator — WQ-UNI-223
======================================
Governed artifact — do not modify without architectural review.

Authority: context/wq/WQ-UNI-223_structural_design.md

Responsibility (contract §6):
  Given an EscalationTriggerEvent that matches a trigger event class
  (Tier-1 or Tier-2), generates an ImmediateReport containing full violation
  context, PRISM causal trace, ownership chain, and recommended actions.

Key constraints (contract §9.3 stability surfaces):
  * generate_immediate_report() MUST be async fire-and-forget from the
    caller's perspective — it never blocks the enforcement path.
  * Report generation does NOT block alert delivery (hard constraint).
  * The ImmediateReport dataclass field set is frozen once shipped.
  * The deduplication_key computation (SHA256 of event_id + violation_id)
    is stable and cannot be altered.

Module placement rationale (contract §6.1):
  Co-located with OBEXGATE enforcement logic (enforcement_gate.py),
  alert emission (role_to_human_escalation.py), and the WQ-UNI-201 transport
  interface. This is the enforcement layer's reporting companion.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
    EscalationTriggerEvent,
)
from src.protocols.runtime.compliance.invariant.triggered_report_events import (
    is_triggered_report_event,
    is_tier1_event,
    is_tier2_event,
)


# ---------------------------------------------------------------------------
# Dataclasses — Report content schema (WQ-UNI-223 §3)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TraceSegment:
    """
    Single segment in a PRISM causal trace chain (WQ-UNI-223 §3.2).

    All fields are required. No nullable fields. Construction with any
    null/empty field is rejected in __post_init__ per Invariant 1.
    """

    segment_id: str  # position in sequence (0-indexed)
    step_type: str  # "input_validation" | "authority_check" | "rule_evaluation" | "decision" | "enforcement"
    step_label: str  # human-readable step label
    inputs: Dict[str, Any]  # inputs to this step
    outputs: Dict[str, Any]  # outputs / decisions from this step
    rule_id: Optional[str]  # applicable rule if any
    verdict: str  # "pass" | "fail" | "bypass" | "override"
    causal_relevance: str  # "direct" | "contributing" | "incidental"

    def __post_init__(self) -> None:
        if not isinstance(self.segment_id, str) or not self.segment_id.strip():
            raise ValueError("segment_id must be a non-empty string")
        if not isinstance(self.step_type, str) or not self.step_type.strip():
            raise ValueError("step_type must be a non-empty string")
        if not isinstance(self.step_label, str) or not self.step_label.strip():
            raise ValueError("step_label must be a non-empty string")
        if not isinstance(self.inputs, dict):
            raise ValueError("inputs must be a dict")
        if not isinstance(self.outputs, dict):
            raise ValueError("outputs must be a dict")
        if self.rule_id is not None and (
            not isinstance(self.rule_id, str) or not self.rule_id.strip()
        ):
            raise ValueError("rule_id must be a non-empty string or None")
        if self.verdict not in {"pass", "fail", "bypass", "override"}:
            raise ValueError(
                f"verdict must be one of pass|fail|bypass|override; got {self.verdict!r}"
            )
        if self.causal_relevance not in {"direct", "contributing", "incidental"}:
            raise ValueError(
                f"causal_relevance must be one of direct|contributing|incidental; "
                f"got {self.causal_relevance!r}"
            )


@dataclass(frozen=True)
class ViolationContext:
    """
    Full violation context embedded in an ImmediateReport (WQ-UNI-223 §3.1).

    Raw payload is stored at full fidelity (internal audit). PII redaction
    is applied at transport egress per WQ-UNI-194.
    """

    violation_id: str
    violation_type: str  # matches event_class
    severity: str  # CRITICAL | HIGH
    description: str  # human-readable violation description
    raw_payload: Dict[str, Any]  # full event payload (PII-redacted per WQ-UNI-194 at egress)


@dataclass(frozen=True)
class CausalTrace:
    """
    PRISM causal trace embedded in an ImmediateReport (WQ-UNI-223 §3.1).

    Reconstructed from ImmutableEventLog using the event's trace_id per
    contract §6.3 (same trace reconstruction used by WQ-UNI-207).
    """

    trace_id: str
    sequence: Tuple[TraceSegment, ...]  # ordered list of causal chain segments
    root_cause: str  # root cause summary
    contributing_factors: Tuple[str, ...]  # contributing factor labels
    input_state_summary: str
    governance_decision_summary: str


@dataclass(frozen=True)
class OwnershipChain:
    """
    Ownership chain embedded in an ImmediateReport (WQ-UNI-223 §3.1).

    Derived from the EscalationTriggerEvent causal_context and role_resolver
    per contract §6.2 step 3.
    """

    violating_actor_id: Optional[str]  # null if system-generated
    violating_actor_role: str
    owner_id: str
    operator_id: Optional[str]
    escalated_to: Optional[str]  # role or human EscalationTarget


@dataclass(frozen=True)
class RecommendedActions:
    """
    Recommended actions embedded in an ImmediateReport (WQ-UNI-223 §3.1).

    Actions are categorized by urgency window.
    """

    immediate: Tuple[str, ...]  # actions within 1 hour
    short_term: Tuple[str, ...]  # actions within 24 hours
    long_term: Tuple[str, ...]  # actions within 7 days


@dataclass(frozen=True)
class DeliveryMetadata:
    """
    Delivery metadata embedded in an ImmediateReport (WQ-UNI-223 §3.1).

    Populated by the report delivery dispatcher after transport confirmation.
    """

    transport_id: str  # which WQ-UNI-201 transport delivered this report
    delivery_confirmed: bool
    delivery_confirmed_at: Optional[str]  # ISO8601 UTC
    report_recipient_role: str
    report_recipient_contact: str  # redacted at egress per WQ-UNI-194


@dataclass(frozen=True)
class DeduplicationKey:
    """
    Deduplication metadata embedded in an ImmediateReport (WQ-UNI-223 §3.1).

    The deduplication_key is SHA256(event_id + ":" + violation_id) — stable
    across report types. Used by WQ-UNI-222 scheduled reports to detect
    duplicate violations already reported.
    """

    scheduled_report_id: Optional[str]  # WQ-UNI-222 scheduled report containing same event
    deduplication_key: str  # SHA256(event_id + ":" + violation_id)
    is_duplicate_of_scheduled: bool  # true if this event also appears in a scheduled report


@dataclass(frozen=True)
class ImmediateReport:
    """
    Event-triggered immediate violation report (WQ-UNI-223 §3.1).

    Frozen dataclass — no mutation after construction per Invariant 1.
    All fields required; no nullable fields except where explicitly noted.

    Generation flow (contract §6.2):
      1. Extract violation_context from event payload
      2. Query PRISM causal trace using event.trace_id
      3. Reconstruct ownership_chain from event payload + role_resolver
      4. Generate recommended_actions from violation_type + rule_id
      5. Assign report_id (UUID v4)
      6. Compute deduplication_key
      7. Emit report_immediately_triggered to ImmutableEventLog
      8. Submit ReportDeliveryRequest to report_delivery_dispatcher (async)
      9. Return ImmediateReport (fire-and-forget from caller's perspective)
    """

    report_id: str  # UUID v4 — unique per report instance
    triggered_by_event_id: str  # EscalationTriggerEvent.event_id that triggered this report
    triggered_by_event_class: str
    generated_at: str  # ISO8601 UTC — report generation timestamp
    triggered_at: str  # ISO8601 UTC — original event timestamp

    violation_context: ViolationContext
    causal_trace: CausalTrace
    ownership_chain: OwnershipChain
    recommended_actions: RecommendedActions

    delivery_metadata: DeliveryMetadata  # populated by dispatcher
    deduplication: DeduplicationKey

    # Internal tracking fields (not part of the stable public schema)
    _generation_duration_ms: Optional[float] = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.report_id, str) or not self.report_id.strip():
            raise ValueError("report_id must be a non-empty string")
        if not isinstance(self.triggered_by_event_id, str) or not self.triggered_by_event_id.strip():
            raise ValueError("triggered_by_event_id must be a non-empty string")
        if not isinstance(self.generated_at, str) or not self.generated_at.strip():
            raise ValueError("generated_at must be a non-empty string")
        if not isinstance(self.triggered_at, str) or not self.triggered_at.strip():
            raise ValueError("triggered_at must be a non-empty string")
        if not isinstance(self.violation_context, ViolationContext):
            raise ValueError("violation_context must be a ViolationContext")
        if not isinstance(self.causal_trace, CausalTrace):
            raise ValueError("causal_trace must be a CausalTrace")
        if not isinstance(self.ownership_chain, OwnershipChain):
            raise ValueError("ownership_chain must be an OwnershipChain")
        if not isinstance(self.recommended_actions, RecommendedActions):
            raise ValueError("recommended_actions must be a RecommendedActions")
        if not isinstance(self.delivery_metadata, DeliveryMetadata):
            raise ValueError("delivery_metadata must be a DeliveryMetadata")
        if not isinstance(self.deduplication, DeduplicationKey):
            raise ValueError("deduplication must be a DeduplicationKey")


# ---------------------------------------------------------------------------
# Deduplication key computation (WQ-UNI-223 §5.1)
# ---------------------------------------------------------------------------


def compute_deduplication_key(event_id: str, violation_id: str) -> str:
    """
    Compute the stable deduplication key for a triggered report.

    Algorithm (contract §5.1):
      deduplication_key = SHA256(event_id + ":" + violation_id)

    This key is:
      - Stable: same event always produces same key
      - Unique: different events produce different keys
      - Computed at report generation time

    Used by WQ-UNI-222 scheduled reports to detect violations already
    reported via an immediate triggered report.
    """
    if not event_id:
        raise ValueError("event_id must be a non-empty string")
    if not violation_id:
        raise ValueError("violation_id must be a non-empty string")

    raw = f"{event_id}:{violation_id}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# PRISM trace reconstruction helpers (WQ-UNI-223 §6.3)
# ---------------------------------------------------------------------------


def _default_now() -> str:
    """Production wall-clock source (ISO8601 UTC)."""
    return datetime.now(timezone.utc).isoformat()


def _default_event_id() -> str:
    """Production event-id source (UUID4 string)."""
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Recommended action generation (WQ-UNI-223 §6.2 step 4)
# ---------------------------------------------------------------------------


# Recommended action templates by violation type and severity.
# These are general guidance templates; the caller should augment with
# violation-specific details where available.
_ACTION_TEMPLATES: Dict[str, Dict[str, List[str]]] = {
    "TIER1_VIOLATION_DETECTED": {
        "immediate": [
            "Isolate affected system or process immediately",
            "Notify the governance authority role",
            "Preserve all causal trace evidence",
        ],
        "short_term": [
            "Root-cause analysis of the governance boundary breach",
            "Identify and remediate any compensating controls",
            "Update UCL criticality registry if control gap identified",
        ],
        "long_term": [
            "Review and strengthen governance enforcement invariants",
            "Conduct retrospective analysis of causal chain",
            "Update training data if ML pipeline is involved",
        ],
    },
    "ADVERSARIAL_INPUT_DETECTED": {
        "immediate": [
            "Quarantine the adversarial input artifacts",
            "Notify security operations and governance authority",
            "Preserve full causal trace and input payload",
        ],
        "short_term": [
            "Conduct adversarial input pattern analysis",
            "Review and harden input validation controls",
            "Assess whether the adversarial input targeted a specific actor",
        ],
        "long_term": [
            "Implement adversarial robustness training for ML components",
            "Update input validation invariants to cover detected pattern",
            "Review access control boundaries for actor involved",
        ],
    },
    "AUTHORITY_BOUNDARY_VIOLATION": {
        "immediate": [
            "Identify the actor and scope of authority exceeded",
            "Notify the violating actor's supervisory role",
            "Preserve authority delegation chain evidence",
        ],
        "short_term": [
            "Review and correct the actor's authority delegation",
            "Assess whether any unauthorized actions were executed",
            "Update role authority boundaries in role_descriptions.md",
        ],
        "long_term": [
            "Conduct comprehensive review of authority delegation model",
            "Implement automated authority boundary monitoring",
            "Update governance authorization matrix if needed",
        ],
    },
    "COMMIT_BOUND_BYPASS": {
        "immediate": [
            "Halt any in-flight operations on the affected commit boundary",
            "Notify the governance authority and security operations",
            "Preserve all evidence of the commit boundary bypass",
        ],
        "short_term": [
            "Identify the specific commit boundary controls bypassed",
            "Assess the scope and impact of the bypass",
            "Remediate the commit-bound enforcement mechanism",
        ],
        "long_term": [
            "Implement additional commit boundary integrity checks",
            "Conduct retrospective of all commit operations in the window",
            "Update commit_path_bypass_detection invariants",
        ],
    },
    "INVARIANT_BREAK_DETECTED": {
        "immediate": [
            "Identify and isolate the system or process where invariant broke",
            "Notify governance authority immediately",
            "Preserve the full causal trace of the invariant violation",
        ],
        "short_term": [
            "Conduct root-cause analysis of the invariant violation",
            "Identify compensating controls or emergency breaks",
            "Review whether the invariant definition needs correction",
        ],
        "long_term": [
            "Strengthen the invariant definition or enforcement mechanism",
            "Implement monitoring to detect invariant drift early",
            "Update governance invariants documentation",
        ],
    },
    "ALERT_DELIVERY_UNCONFIRMED": {
        "immediate": [
            "Verify alert delivery infrastructure is operational",
            "Attempt manual notification to the escalation target",
            "Notify operations and governance authority of delivery failure",
        ],
        "short_term": [
            "Diagnose root cause of alert delivery failure",
            "Repair or bypass the failing transport mechanism",
            "Implement fallback alert delivery paths",
        ],
        "long_term": [
            "Strengthen alert delivery redundancy across transports",
            "Implement automated delivery health monitoring",
            "Review and update SLA confirm_timeout thresholds",
        ],
    },
    "ESCALATION_TIER2_TRIGGERED": {
        "immediate": [
            "Activate Tier-2 escalation response procedures",
            "Notify the escalation target and governance authority",
            "Preserve all escalation chain evidence",
        ],
        "short_term": [
            "Conduct root-cause analysis of the Tier-2 trigger",
            "Coordinate with escalation target on remediation",
            "Assess whether Tier-3 escalation is warranted",
        ],
        "long_term": [
            "Review Tier-2 escalation thresholds and tuning",
            "Implement proactive monitoring to prevent Tier-2 triggers",
            "Update escalation playbooks based on lessons learned",
        ],
    },
    "OPERATOR_ROLE_UNRESOLVABLE": {
        "immediate": [
            "Manually resolve the operator role binding",
            "Notify governance authority of unresolvable escalation path",
            "Preserve evidence of the unresolvable operator role",
        ],
        "short_term": [
            "Fix the operator role binding in operator_role_bindings.yaml",
            "Verify the corrected binding resolves correctly",
            "Review other bindings for similar issues",
        ],
        "long_term": [
            "Implement automated binding validation at registration time",
            "Conduct comprehensive audit of all operator role bindings",
            "Update binding registration invariants",
        ],
    },
    "GOVERNANCE_DECISION_OVERRIDE": {
        "immediate": [
            "Identify the override initiator and scope of override",
            "Notify governance authority of the override",
            "Preserve the override decision and its justification",
        ],
        "short_term": [
            "Review the governance decision that was overridden",
            "Assess whether the override was authorized and appropriate",
            "Document the override rationale for audit trail",
        ],
        "long_term": [
            "Review override authorization boundaries",
            "Update governance_decision_override invariants",
            "Implement monitoring for frequent override patterns",
        ],
    },
}


def _generate_recommended_actions(
    violation_type: str,
    severity: str,
    control_id: Optional[str] = None,
    rule_id: Optional[str] = None,
) -> RecommendedActions:
    """
    Generate recommended actions for a violation based on type and severity.

    Returns immediate, short_term, and long_term action lists.
    Uses violation-type-specific templates when available; falls back to
    a generic template for unknown violation types.

    Per WQ-UNI-223 §6.2 step 4: these are generated from violation_type
    and rule_id context.
    """
    templates = _ACTION_TEMPLATES.get(
        violation_type,
        {
            "immediate": [
                "Investigate the violation and notify governance authority",
                "Preserve all causal evidence",
                "Assess scope and impact of the violation",
            ],
            "short_term": [
                "Conduct root-cause analysis",
                "Identify compensating controls",
                "Update relevant governance artifacts",
            ],
            "long_term": [
                "Strengthen governance enforcement mechanisms",
                "Implement proactive monitoring",
                "Update training and documentation",
            ],
        },
    )

    # Annotate with control_id/rule_id context if available
    def annotate(actions: List[str]) -> List[str]:
        if control_id:
            actions = [f"[Control: {control_id}] {a}" for a in actions]
        if rule_id:
            actions = [f"[Rule: {rule_id}] {a}" for a in actions]
        return actions

    return RecommendedActions(
        immediate=tuple(annotate(list(templates["immediate"]))),
        short_term=tuple(annotate(list(templates["short_term"]))),
        long_term=tuple(annotate(list(templates["long_term"]))),
    )


# ---------------------------------------------------------------------------
# Report generation pipeline (WQ-UNI-223 §6.2)
# ---------------------------------------------------------------------------


# Type alias for the event_log query function used in trace reconstruction.
EventLogQueryFn = Callable[[str], List[Dict[str, Any]]]


def _reconstruct_causal_trace(
    trace_id: str,
    query_event_log: EventLogQueryFn,
) -> CausalTrace:
    """
    Reconstruct the PRISM causal trace from the ImmutableEventLog.

    Per WQ-UNI-223 §6.3, this uses the same trace reconstruction as
    WQ-UNI-207's Art. 12 exporter:
      query_event_log(trace_id=event.trace_id)
        -> sort by sequence number
        -> reconstruct TraceSegment list
        -> identify root_cause and contributing_factors via verdict pattern matching

    The query_event_log function should return raw event records from the
    ImmutableEventLog filtered by trace_id.
    """
    events = query_event_log(trace_id)

    if not events:
        # No trace events found — return an empty trace
        return CausalTrace(
            trace_id=trace_id,
            sequence=(),
            root_cause="No causal trace events found for this trace_id",
            contributing_factors=(),
            input_state_summary="No trace events available",
            governance_decision_summary="No governance decisions found in trace",
        )

    # Sort by sequence number
    sorted_events = sorted(events, key=lambda e: e.get("sequence", 0))

    segments: List[TraceSegment] = []
    for idx, event in enumerate(sorted_events):
        payload = event.get("payload", {})
        event_type = event.get("event_type", "unknown")

        # Classify step type from event_type
        step_type_map = {
            "governance_decision": "decision",
            "rule_applied": "rule_evaluation",
            "enforcement_decision": "enforcement",
            "boundary_check": "authority_check",
            "condition_evaluation": "rule_evaluation",
            "alert_dispatched": "enforcement",
            "escalation_trigger_sent": "enforcement",
        }
        step_type = step_type_map.get(event_type, "enforcement")

        # Extract verdict from payload
        verdict = payload.get("verdict", payload.get("enforcement_state", "unknown"))
        if verdict in {"pass", "fail", "bypass", "override"}:
            pass  # already in correct format
        elif payload.get("enforcement_state") in {"ALLOWED", "allowed"}:
            verdict = "pass"
        elif payload.get("enforcement_state") in {
            "BLOCKED_HARD",
            "BLOCKED_WITH_PATH",
            "BLOCKED_EXCEPTION",
        }:
            verdict = "fail"
        else:
            verdict = "incidental"

        # Determine causal relevance
        if idx == 0:
            causal_relevance = "direct"
        elif verdict == "fail":
            causal_relevance = "contributing"
        else:
            causal_relevance = "incidental"

        segment = TraceSegment(
            segment_id=str(idx),
            step_type=step_type,
            step_label=payload.get("step_label", f"{event_type} at sequence {event.get('sequence', idx)}"),
            inputs=payload.get("inputs", {}),
            outputs=payload.get("outputs", payload),
            rule_id=payload.get("rule_id"),
            verdict=verdict,
            causal_relevance=causal_relevance,
        )
        segments.append(segment)

    # Identify root cause: first "fail" verdict in sequence
    root_cause = "Unknown root cause"
    for seg in segments:
        if seg.verdict == "fail":
            root_cause = f"Root cause at step {seg.segment_id}: {seg.step_label}"
            break

    # Contributing factors: all "contributing" segments
    contributing_factors = tuple(
        f"Contributing factor: {seg.step_label}" for seg in segments if seg.causal_relevance == "contributing"
    )

    # Summarize input state
    input_events = [e for e in sorted_events if e.get("event_type") in {"external_input", "candidate_submitted"}]
    if input_events:
        input_state_summary = f"Input state derived from {len(input_events)} input event(s)"
    else:
        input_state_summary = "No external input events in trace"

    # Governance decision summary
    gov_dec_events = [e for e in sorted_events if e.get("event_type") == "governance_decision"]
    if gov_dec_events:
        governance_decision_summary = f"Found {len(gov_dec_events)} governance decision(s) in trace"
    else:
        governance_decision_summary = "No governance decisions in trace"

    return CausalTrace(
        trace_id=trace_id,
        sequence=tuple(segments),
        root_cause=root_cause,
        contributing_factors=contributing_factors,
        input_state_summary=input_state_summary,
        governance_decision_summary=governance_decision_summary,
    )


def _extract_ownership_chain(
    event: EscalationTriggerEvent,
) -> OwnershipChain:
    """
    Extract ownership chain from the EscalationTriggerEvent.

    Per WQ-UNI-223 §6.2 step 3: reconstruct from event payload + role_resolver.

    The EscalationTriggerEvent carries:
      - causal_context: may contain violating_actor_id, owner_id
      - consequence_owner: the governance role responsible for the violation
      - accountable_role: the role accountable for the system
      - resolved_operator_role: the human or role to escalate to
    """
    causal_context = event.causal_context or {}

    violating_actor_id = causal_context.get("violating_actor_id")
    violating_actor_role = causal_context.get("violating_actor_role", "unknown")
    owner_id = causal_context.get("owner_id", event.consequence_owner)
    operator_id = event.resolved_operator_role
    escalated_to = causal_context.get("escalated_to", event.resolved_operator_role)

    return OwnershipChain(
        violating_actor_id=violating_actor_id,
        violating_actor_role=violating_actor_role,
        owner_id=owner_id,
        operator_id=operator_id,
        escalated_to=escalated_to,
    )


def _extract_violation_context(
    event: EscalationTriggerEvent,
) -> ViolationContext:
    """
    Extract violation context from the EscalationTriggerEvent.

    Per WQ-UNI-223 §6.2 step 1: extract from event payload.
    The raw_payload is stored at full fidelity (internal audit); PII redaction
    is applied at transport egress per WQ-UNI-194.
    """
    causal_context = event.causal_context or {}

    # Determine severity from event class
    if is_tier1_event(event.event_class):
        severity = "CRITICAL"
    elif is_tier2_event(event.event_class):
        severity = "HIGH"
    else:
        severity = event.severity.upper()

    # Build description
    control_id = event.control_id
    violation_id = event.violation_ref
    description = (
        f"A {severity} violation of type {event.event_class} was detected "
        f"for control {control_id}. Violation ID: {violation_id}. "
        f"This event requires immediate attention and reporting."
    )

    return ViolationContext(
        violation_id=violation_id,
        violation_type=event.event_class,
        severity=severity,
        description=description,
        raw_payload=dict(causal_context),
    )


def _should_trigger_report(event: EscalationTriggerEvent) -> bool:
    """
    Determine whether an EscalationTriggerEvent should trigger an immediate report.

    Per WQ-UNI-223 §2.3:
      IF event.event_class IN TIER1_TRIGGERS OR event.event_class IN TIER2_TRIGGERS:
          dispatch_immediate_report(event)
    """
    return is_triggered_report_event(event.event_class)


async def generate_immediate_report(
    event: EscalationTriggerEvent,
    query_event_log: EventLogQueryFn,
    report_delivery_dispatcher_submit,  # Async callable to submit delivery request
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> ImmediateReport:
    """
    Generate an ImmediateReport from an EscalationTriggerEvent.

    Per WQ-UNI-223 §6.2, the generation steps are:
      1. Extract violation_context from event payload
      2. Query PRISM causal trace using event.trace_id
      3. Reconstruct ownership_chain from event payload + role_resolver
      4. Generate recommended_actions from violation_type + rule_id
      5. Assign report_id (UUID v4)
      6. Compute deduplication_key
      7. Emit report_immediately_triggered to ImmutableEventLog
      8. Submit ReportDeliveryRequest to report_delivery_dispatcher (async)
      9. Return ImmediateReport (fire-and-forget from caller's perspective)

    CRITICAL CONSTRAINT (contract §4.4, §9.3):
      This function MUST be called as async fire-and-forget from the
      enforcement gate. It must NEVER block the alert delivery path.

    Parameters
    ----------
    event:
        The EscalationTriggerEvent that triggered this report.
    query_event_log:
        A callable that takes a trace_id and returns a list of event records
        from the ImmutableEventLog. Used for PRISM trace reconstruction.
    report_delivery_dispatcher_submit:
        An async callable that takes an ImmediateReport and submits it to
        the report delivery dispatcher. This is async to ensure fire-and-forget
        semantics — the caller awaits this as a background task.
    now_fn:
        Optional wall-clock override for testing.
    event_id_fn:
        Optional report_id override for testing.

    Returns
    -------
    ImmediateReport
        The generated report. The caller should NOT await this function;
        instead use `asyncio.create_task(generate_immediate_report(...))` to
        fire it as a background task that does not block the enforcement path.

    Note
    ----
    This function is async to support the fire-and-forget pattern required
    by the contract. The caller uses `asyncio.create_task()` to schedule
    this as a background task without awaiting its completion.
    """
    if not _should_trigger_report(event):
        raise ValueError(
            f"Event class {event.event_class!r} is not a trigger event class. "
            f"Only Tier-1 or Tier-2 trigger events produce immediate reports. "
            f"Use is_triggered_report_event() to check before calling this function."
        )

    _now = now_fn if now_fn is not None else _default_now
    _new_id = event_id_fn if event_id_fn is not None else _default_event_id

    start_time = datetime.now(timezone.utc)

    # Step 5: Assign report_id (UUID v4)
    report_id = _new_id()

    # Step 6: Compute deduplication_key
    deduplication_key = compute_deduplication_key(event.event_id, event.violation_ref)

    # Step 1: Extract violation_context
    violation_context = _extract_violation_context(event)

    # Step 2: Query PRISM causal trace
    causal_trace = _reconstruct_causal_trace(event.trace_id, query_event_log)

    # Step 3: Reconstruct ownership_chain
    ownership_chain = _extract_ownership_chain(event)

    # Step 4: Generate recommended_actions
    causal_context = event.causal_context or {}
    recommended_actions = _generate_recommended_actions(
        violation_type=event.event_class,
        severity=violation_context.severity,
        control_id=event.control_id,
        rule_id=causal_context.get("rule_id"),
    )

    # Timestamps
    generated_at = _now()
    triggered_at = event.emitted_at

    # Delivery metadata placeholder — to be populated by dispatcher
    delivery_metadata = DeliveryMetadata(
        transport_id="pending",
        delivery_confirmed=False,
        delivery_confirmed_at=None,
        report_recipient_role=event.resolved_operator_role,
        report_recipient_contact=event.resolved_operator_role,  # Will be redacted at egress
    )

    # Deduplication metadata
    deduplication = DeduplicationKey(
        scheduled_report_id=None,
        deduplication_key=deduplication_key,
        is_duplicate_of_scheduled=False,
    )

    end_time = datetime.now(timezone.utc)
    generation_duration_ms = (end_time - start_time).total_seconds() * 1000

    report = ImmediateReport(
        report_id=report_id,
        triggered_by_event_id=event.event_id,
        triggered_by_event_class=event.event_class,
        generated_at=generated_at,
        triggered_at=triggered_at,
        violation_context=violation_context,
        causal_trace=causal_trace,
        ownership_chain=ownership_chain,
        recommended_actions=recommended_actions,
        delivery_metadata=delivery_metadata,
        deduplication=deduplication,
        _generation_duration_ms=generation_duration_ms,
    )

    # Step 8: Submit to report delivery dispatcher (async, fire-and-forget)
    # The caller schedules this as a background task via asyncio.create_task().
    await report_delivery_dispatcher_submit(report)

    # Step 9: Return the report (caller does not await this function)
    return report


__all__ = [
    "TraceSegment",
    "ViolationContext",
    "CausalTrace",
    "OwnershipChain",
    "RecommendedActions",
    "DeliveryMetadata",
    "DeduplicationKey",
    "ImmediateReport",
    "compute_deduplication_key",
    "is_triggered_report_event",
    "is_tier1_event",
    "is_tier2_event",
    "generate_immediate_report",
]
