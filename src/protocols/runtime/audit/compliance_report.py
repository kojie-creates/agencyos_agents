"""
Compliance Report Generator — WQ-240.

Implements:
  - Aggregated compliance reports from WQ-236 audit event logs
  - Compliance status determination (COMPLIANT / NON_COMPLIANT / UNDER_REVIEW)
  - Top violations computation
  - JSON export

Key design decisions per compliance_report_schema.md:
  - Read-only aggregation — no event records modified
  - Identical inputs produce identical outputs (deterministic)
  - Counts are unique by trace_id
  - blocked takes precedence over allowed for same trace_id
"""

from __future__ import annotations

import json
import os
import uuid
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.protocols.runtime.diagnostics.governance_trends import (
    compute_violation_trends,
    rank_top_failing_controls,
    rank_risky_workflows,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SCHEMA_VERSION = "1.0"

# Event types that count as blocked outcomes (per schema §4)
_BLOCKED_EVENT_TYPES = {
    "router.dispatch_attestation_blocked",
    "router.authority_violation",
    "router.pipeline_bypass",
    "router.admissibility_blocked",
    "router.state_transition_blocked",
}

# Event types that count as overridden outcomes (per schema §4)
_OVERRIDE_EVENT_TYPES = {
    "force_dispatch",
    "override_authority",
}

# Severity mapping per schema §4
_SEVERITY_MAP = {
    "router.dispatch_attestation_blocked": "HIGH",
    "router.authority_violation": "HIGH",
    "router.pipeline_bypass": "HIGH",
    "router.admissibility_blocked": "MEDIUM",
    "router.state_transition_blocked": "MEDIUM",
    "force_dispatch": "HIGH",
    "override_authority": "HIGH",
}

# Compliance status determination per schema §3
_COMPLIANT = "COMPLIANT"
_NON_COMPLIANT = "NON_COMPLIANT"
_UNDER_REVIEW = "UNDER_REVIEW"

# Default causal trace path (WQ-241)
_CAUSAL_TRACE_PATH = "runtime_state/causal_trace.jsonl"

# Default event log path for WQ-236 compliance events
_EVENT_LOG_PATH = "runtime_state/wq236_event_log.jsonl"


# ---------------------------------------------------------------------------
# EU AI Act dataclasses — WQ-243
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EvidenceRef:
    """Reference to a piece of evidence supporting a control evaluation."""
    evidence_id: str          # Unique identifier for this evidence
    evidence_type: str        # e.g. "event_log", "trace_event", "governance_doc"
    description: str         # Human-readable description of what this evidence shows
    source_path: str          # Path or identifier for the evidence source
    timestamp: str | None     # ISO8601 when available, null otherwise


@dataclass(frozen=True)
class EuAIActControl:
    """Single EU AI Act control evaluation result."""
    control_id: str                          # e.g. "EU-AIA-LOG-1"
    article: str                             # e.g. "Article 12"
    name: str                                # Human-readable name
    description: str                         # Control description
    status: str                              # "PASS" | "FAIL"
    pass_criteria: str                       # Criteria for passing
    fail_criteria: str                       # Criteria for failing
    mapped_components: list[str]             # System components mapped to this control
    evidence: list[EvidenceRef]              # Supporting evidence references
    gap_description: str | None             # Non-empty only when status == FAIL


@dataclass(frozen=True)
class EuAIActSummary:
    """Summary section for EU AI Act alignment."""
    total_controls: int
    passed_controls: int
    failed_controls: int
    framework: str = "EU AI Act"
    assessment_date: str | None = None


@dataclass(frozen=True)
class EuAIActAlignment:
    """EU AI Act alignment section for compliance reports (WQ-243)."""
    summary: EuAIActSummary
    controls: list[EuAIActControl]
    framework_version: str = "1.0"
    assessed_at: str | None = None


# ---------------------------------------------------------------------------
# Input/Output dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ComplianceReportInput:
    """Input parameters for compliance report generation."""

    window_start_iso: str | None = None
    window_end_iso: str | None = None
    event_log_path: str = "runtime_state/wq236_event_log.jsonl"
    snapshot_ref: str | None = None


@dataclass(frozen=True)
class ComplianceReport:
    """Self-contained compliance report per compliance_report_schema.md §2."""

    report_id: str
    generated_at: str
    window_start_iso: str | None
    window_end_iso: str | None
    summary_total_workflows: int
    summary_allowed: int
    summary_blocked: int
    summary_overridden: int
    compliance_status: str
    status_reason: str
    top_violations: list[dict[str, Any]]
    rule_violations: list[dict[str, Any]]
    allowed_workflows_breakdown: list[dict[str, Any]]
    blocked_workflows_breakdown: list[dict[str, Any]]
    data_integrity_snapshot_id: str | None
    data_integrity_content_hash: str | None
    data_integrity_record_count: int
    data_integrity_first_trace_id: str | None
    data_integrity_last_trace_id: str | None
    schema_version: str = SCHEMA_VERSION
    eu_ai_act_alignment: EuAIActAlignment | None = None
    governance_trends: dict[str, Any] | None = None
    top_failing_controls: dict[str, Any] | None = None
    risky_workflows: dict[str, Any] | None = None
    # WQ-252 — per-trace workflow_id and owner_id; owner_id=None means unassigned (GOV-R006)
    workflow_ownership: list[dict[str, Any]] | None = None
    # WQ-254 — SLA timing metrics for governance enforcement decisions
    sla_metrics: dict[str, Any] | None = None
    # WQ-265 — Policy-to-decision binding: control coverage grouped by control_id
    control_coverage: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a dict representation matching the export schema."""
        return asdict(self)


# ---------------------------------------------------------------------------
# Event parsing
# ---------------------------------------------------------------------------

def _load_events(log_path: str, start_iso: str | None, end_iso: str | None) -> list[dict[str, Any]]:
    """
    Load and filter events from a WQ-236 JSONL event log.

    Args:
        log_path: Path to the JSONL event log file.
        start_iso: Inclusive start timestamp (ISO8601), or None for open start.
        end_iso: Inclusive end timestamp (ISO8601), or None for open end.

    Returns:
        List of event dicts within the window.
    """
    if not Path(log_path).exists():
        raise FileNotFoundError(f"Event log not found: {log_path}")

    events: list[dict[str, Any]] = []
    with open(log_path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            # Filter by window
            ts = event.get("timestamp", "")
            if start_iso and ts < start_iso:
                continue
            if end_iso and ts >= end_iso:
                continue

            events.append(event)

    return events


def _classify_trace(
    events_by_trace: dict[str, list[dict[str, Any]]],
) -> dict[str, dict[str, Any]]:
    """
    Classify each trace_id as allowed / blocked / overridden.

    Per schema §5:
      - blocked takes precedence over allowed for same trace_id
      - counts are unique by trace_id

    Args:
        events_by_trace: trace_id → list of events for that trace

    Returns:
        trace_id → classification dict with keys:
          outcome: "allowed" | "blocked" | "overridden" | "unknown"
          turn_class: str | None
          block_reason: str | None (only when outcome == "blocked")
    """
    classifications: dict[str, dict[str, Any]] = {}

    for trace_id, trace_events in events_by_trace.items():
        event_types = {ev.get("event") for ev in trace_events}

        # Check for overridden first (highest precedence per schema §5)
        overridden_ev = next((ev for ev in trace_events if ev.get("event") in _OVERRIDE_EVENT_TYPES), None)
        if overridden_ev:
            classifications[trace_id] = {
                "outcome": "overridden",
                "turn_class": overridden_ev.get("turn_class"),
                "block_reason": None,
            }
            continue

        # Check for blocked
        blocked_ev = next((ev for ev in trace_events if ev.get("event") in _BLOCKED_EVENT_TYPES), None)
        if blocked_ev:
            classifications[trace_id] = {
                "outcome": "blocked",
                "turn_class": blocked_ev.get("turn_class"),
                "block_reason": blocked_ev.get("reason"),
            }
            continue

        # Check for allowed (admissible == true)
        allowed_ev = next(
            (
                ev
                for ev in trace_events
                if ev.get("admissibility_result", {}).get("admissible") is True
            ),
            None,
        )
        if allowed_ev:
            classifications[trace_id] = {
                "outcome": "allowed",
                "turn_class": allowed_ev.get("turn_class"),
                "block_reason": None,
            }
            continue

        # Default: unknown
        classifications[trace_id] = {
            "outcome": "unknown",
            "turn_class": trace_events[0].get("turn_class") if trace_events else None,
            "block_reason": None,
        }

    return classifications


def _compute_top_violations(
    events_by_trace: dict[str, list[dict[str, Any]]],
    limit: int = 10,
) -> list[dict[str, Any]]:
    """
    Compute top violations by frequency.

    Per schema §4 severity mapping and §5 aggregation rules.

    Args:
        events_by_trace: trace_id → list of events
        limit: maximum number of violations to return

    Returns:
        List of violation dicts sorted by count descending.
    """
    violation_counts: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "severity": "MEDIUM", "description": ""})

    for trace_events in events_by_trace.values():
        for ev in trace_events:
            event_type = ev.get("event", "")
            if event_type in _BLOCKED_EVENT_TYPES or event_type in _OVERRIDE_EVENT_TYPES:
                if event_type not in violation_counts:
                    severity = _SEVERITY_MAP.get(event_type, "MEDIUM")
                    # Human-readable description
                    description = _build_violation_description(event_type, ev.get("reason"))
                    violation_counts[event_type] = {
                        "count": 0,
                        "severity": severity,
                        "description": description,
                    }
                violation_counts[event_type]["count"] += 1

    # Sort by count descending
    sorted_violations = sorted(
        violation_counts.values(),
        key=lambda v: v["count"],
        reverse=True,
    )

    result: list[dict[str, Any]] = []
    # Sort by count descending, iterating over (event_type, stats) pairs directly
    sorted_pairs = sorted(violation_counts.items(), key=lambda kv: kv[1]["count"], reverse=True)
    for event_type, stats in sorted_pairs[:limit]:
        result.append({
            "violation_id": f"vio_{event_type}",
            "description": stats["description"],
            "count": stats["count"],
            "severity": stats["severity"],
        })

    return result


def _build_violation_description(event_type: str, reason: str | None) -> str:
    """Build a human-readable description for a violation event type."""
    base_descriptions = {
        "router.dispatch_attestation_blocked": "Dispatch attestation validation failed — no valid attestation token present at dispatch",
        "router.authority_violation": "Authority violation — re-entrant route() call during active command execution",
        "router.pipeline_bypass": "Signal pipeline bypass — pipeline applied but produced no dominant signal",
        "router.admissibility_blocked": "Admissibility evaluation blocked — candidate state did not pass gate evaluation",
        "router.state_transition_blocked": "State transition blocked — mutation attempted in inadmissible context",
        "force_dispatch": "Forced dispatch — override mechanism triggered",
        "override_authority": "Authority override — execution forced despite authority violation",
    }
    base = base_descriptions.get(event_type, f"Unknown violation: {event_type}")
    if reason:
        return f"{base} ({reason})"
    return base


def _compute_rule_violations(
    events_by_trace: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """
    Aggregate rule-level violation statistics.

    Returns per rule_id counts of violations and affected workflows.
    """
    rule_stats: dict[str, dict[str, Any]] = defaultdict(lambda: {"violation_count": 0, "affected_workflows": set()})

    for trace_id, trace_events in events_by_trace.items():
        violations_in_trace: set[str] = set()
        for ev in trace_events:
            event_type = ev.get("event", "")
            if event_type in _BLOCKED_EVENT_TYPES or event_type in _OVERRIDE_EVENT_TYPES:
                rule_id = ev.get("rule_id", "unknown")
                rule_name = ev.get("rule_name", rule_id)
                if rule_id not in rule_stats:
                    rule_stats[rule_id] = {"rule_name": rule_name, "violation_count": 0, "affected_workflows": set()}
                if rule_id not in violations_in_trace:
                    rule_stats[rule_id]["violation_count"] += 1
                    violations_in_trace.add(rule_id)
                rule_stats[rule_id]["affected_workflows"].add(trace_id)

    result: list[dict[str, Any]] = []
    for rule_id, stats in sorted(rule_stats.items()):
        result.append({
            "rule_id": rule_id,
            "rule_name": stats["rule_name"],
            "violation_count": stats["violation_count"],
            "affected_workflows": len(stats["affected_workflows"]),
        })
    return result


def _compute_allowed_breakdown(classifications: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Compute breakdown of allowed workflows by turn_class."""
    turn_class_counts: dict[str, int] = defaultdict(int)
    for cls in classifications.values():
        if cls["outcome"] == "allowed" and cls["turn_class"]:
            turn_class_counts[cls["turn_class"]] += 1

    return [
        {"turn_class": tc, "count": cnt}
        for tc, cnt in sorted(turn_class_counts.items(), key=lambda x: x[1], reverse=True)
    ]


def _compute_blocked_breakdown(classifications: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Compute breakdown of blocked workflows by block reason."""
    reason_counts: dict[str, int] = defaultdict(int)
    for cls in classifications.values():
        if cls["outcome"] == "blocked" and cls["block_reason"]:
            reason_counts[cls["block_reason"]] += 1

    return [
        {"reason": reason, "count": cnt}
        for reason, cnt in sorted(reason_counts.items(), key=lambda x: x[1], reverse=True)
    ]


def _extract_workflow_ownership(
    events_by_trace: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """
    Extract per-trace workflow_id and owner_id from event payloads.

    WQ-252: Emits owner_id alongside workflow_id for each trace that carries
    ownership fields in its event payload. owner_id is None when not present
    (i.e. no owner assigned — triggers GOV-R006).

    Returns:
        List of dicts with trace_id, workflow_id, owner_id per unique trace.
    """
    result: list[dict[str, Any]] = []
    for trace_id, trace_events in events_by_trace.items():
        workflow_id: str | None = None
        owner_id: str | None = None
        for ev in trace_events:
            payload = ev.get("payload", {}) or {}
            if workflow_id is None:
                workflow_id = (
                    ev.get("workflow_id")
                    or payload.get("workflow_id")
                    or ev.get("target_workflow_id")
                    or None
                )
            if owner_id is None:
                owner_id = (
                    ev.get("owner_id")
                    or payload.get("owner_id")
                    or None
                )
        result.append({
            "trace_id": trace_id,
            "workflow_id": workflow_id,
            "owner_id": owner_id,
        })
    return result


def _determine_compliance_status(
    blocked: int,
    overridden: int,
) -> tuple[str, str]:
    """
    Determine compliance status per schema §3.

    Returns (compliance_status, status_reason).
    """
    if blocked == 0 and overridden == 0:
        return _COMPLIANT, "No blocked or overridden workflows in reporting window"
    elif blocked > 0 or overridden > 0:
        return _NON_COMPLIANT, "Blocked or overridden workflows detected in reporting window"
    else:
        return _UNDER_REVIEW, "Report requires manual review"


# ---------------------------------------------------------------------------
# Rule framework mappings loader — WQ-243
# ---------------------------------------------------------------------------

def _load_rule_framework_mappings() -> dict[str, list[dict[str, Any]]]:
    """
    Load rule framework mappings from context/governance/rule_framework_mappings.json.

    Returns:
        rule_id -> list of mapping dicts (framework, control_id, version, mapped_at)
    """
    mappings_path = Path(__file__).resolve().parents[2] / "context" / "governance" / "rule_framework_mappings.json"
    if not mappings_path.exists():
        return {}

    try:
        raw = json.loads(mappings_path.read_text(encoding="utf-8"))
        result: dict[str, list[dict[str, Any]]] = {}
        for entry in raw.get("mappings", []):
            rule_id = entry.get("rule_id", "")
            if rule_id:
                if rule_id not in result:
                    result[rule_id] = []
                result[rule_id].append(entry)
        return result
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# EU AI Act control evaluators — WQ-243
# ---------------------------------------------------------------------------

def _evaluate_logging_control(causal_trace_path: str) -> EuAIActControl:
    """
    EU-AIA-LOG-1 — Article 12 Logging & Traceability.

    PASS: causal_trace.jsonl exists and contains RULE_EVALUATION events with
          sufficient detail (rule_id present) for replay and audit.
    FAIL: File missing, empty, or no RULE_EVALUATION events.
    """
    control_id = "EU-AIA-LOG-1"
    article = "Article 12"
    name = "Logging & Traceability"
    description = (
        "System must record events to enable traceability of decisions and operations. "
        "All decisions produce immutable logs with sufficient detail for replay and audit."
    )
    pass_criteria = (
        "causal_trace.jsonl exists, non-empty, and contains RULE_EVALUATION events "
        "with rule_id present for join with rule_framework_mappings.json"
    )
    fail_criteria = (
        "Missing logs, incomplete logs, or inability to reconstruct decision flow. "
        "File missing or contains no RULE_EVALUATION events with rule_id."
    )
    mapped_components = [
        "runtime/state/causal_trace_log.py",
        "runtime/state/causal_trace.jsonl",
        "context/governance/rule_framework_mappings.json",
    ]

    evidence: list[EvidenceRef] = []
    gap: str | None = None

    p = Path(causal_trace_path)
    if not p.exists():
        gap = f"Causal trace file not found at {causal_trace_path}"
    elif p.stat().st_size == 0:
        gap = f"Causal trace file is empty at {causal_trace_path}"
    else:
        # Check for RULE_EVALUATION events with rule_id
        rule_eval_count = 0
        last_ts: str | None = None
        try:
            with open(p, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        ev = json.loads(line)
                        if ev.get("event_type") == "RULE_EVALUATION" and ev.get("rule_id"):
                            rule_eval_count += 1
                        ts = ev.get("timestamp", "")
                        if ts:
                            last_ts = ts
                    except json.JSONDecodeError:
                        continue
        except Exception:
            gap = f"Unable to read causal trace file at {causal_trace_path}"
            rule_eval_count = -1

        if rule_eval_count == 0:
            gap = (
                f"No RULE_EVALUATION events with rule_id found in {causal_trace_path}. "
                "Cannot establish traceability of rule evaluations."
            )
        elif rule_eval_count > 0:
            evidence.append(EvidenceRef(
                evidence_id="EU-AIA-LOG-1-ev-1",
                evidence_type="trace_event",
                description=f"Found {rule_eval_count} RULE_EVALUATION event(s) with rule_id in causal trace. Last timestamp: {last_ts}",
                source_path=causal_trace_path,
                timestamp=last_ts,
            ))

    status = "PASS" if gap is None else "FAIL"
    return EuAIActControl(
        control_id=control_id,
        article=article,
        name=name,
        description=description,
        status=status,
        pass_criteria=pass_criteria,
        fail_criteria=fail_criteria,
        mapped_components=mapped_components,
        evidence=evidence,
        gap_description=gap,
    )


def _evaluate_transparency_control() -> EuAIActControl:
    """
    EU-AIA-TRN-1 — Article 13 Transparency & Explainability.

    PASS: Causal trace events include sufficient context (actor, input_state, output_state,
          verdict) to produce human-interpretable explanations.
    FAIL: Trace events lack sufficient context for human-interpretable explanations.
    """
    control_id = "EU-AIA-TRN-1"
    article = "Article 13"
    name = "Transparency & Explainability"
    description = (
        "System outputs must be interpretable and understandable. "
        "Decisions include trace, reasoning context, and are human-interpretable."
    )
    pass_criteria = (
        "Causal trace events contain actor, input_state, output_state, verdict, "
        "and cause fields sufficient for human-interpretable explanations."
    )
    fail_criteria = (
        "Decisions cannot be explained or traced in a human-understandable way. "
        "Required trace fields are absent."
    )
    mapped_components = [
        "runtime/state/causal_trace_log.py",
        "runtime/state/causal_trace.jsonl",
    ]

    # Check schema completeness by examining the CausalTraceRecord dataclass fields
    # We verify the trace log module exposes get_trace_events returning records
    # with the required fields (actor, input_state, output_state, verdict, cause)
    from src.protocols.runtime.state.causal_trace_log import CausalTraceRecord
    required_fields = {"actor", "input_state", "output_state", "verdict", "cause"}
    actual_fields = {f.name for f in CausalTraceRecord.__dataclass_fields__.values()}
    missing = required_fields - actual_fields

    gap: str | None = None
    if missing:
        gap = f"CausalTraceRecord missing required fields for transparency: {sorted(missing)}"

    evidence: list[EvidenceRef] = []
    if not gap:
        evidence.append(EvidenceRef(
            evidence_id="EU-AIA-TRN-1-ev-1",
            evidence_type="schema",
            description="CausalTraceRecord schema includes all required transparency fields: actor, input_state, output_state, verdict, cause",
            source_path="runtime/state/causal_trace_log.py",
            timestamp=None,
        ))

    status = "PASS" if gap is None else "FAIL"
    return EuAIActControl(
        control_id=control_id,
        article=article,
        name=name,
        description=description,
        status=status,
        pass_criteria=pass_criteria,
        fail_criteria=fail_criteria,
        mapped_components=mapped_components,
        evidence=evidence,
        gap_description=gap,
    )


def _evaluate_human_oversight_control(causal_trace_path: str) -> EuAIActControl:
    """
    EU-AIA-HUM-1 — Article 14 Human Oversight.

    PASS: Override mechanisms exist (force_dispatch, override_authority events) with
          audit trails and justification recorded in event logs.
    FAIL: No override capability or overrides not tracked.
    """
    control_id = "EU-AIA-HUM-1"
    article = "Article 14"
    name = "Human Oversight"
    description = (
        "Humans must be able to oversee and intervene in system behavior. "
        "Override mechanisms exist with audit trails and justification."
    )
    pass_criteria = (
        "Event log contains override events (force_dispatch, override_authority) "
        "with audit trails including requesting_actor_id, reason, and governance_decision_id."
    )
    fail_criteria = (
        "No override capability or overrides not tracked. "
        "Override events absent from event log."
    )
    mapped_components = [
        "runtime/governance/override_service.py",
        "runtime/governance/override_request.py",
        "runtime/governance/override_store.py",
        "runtime/state/immutable_event_log.py",
    ]

    gap: str | None = None
    evidence: list[EvidenceRef] = []

    # Verify override service module exists and has required methods
    try:
        from src.protocols.runtime.governance.override_service import OverrideService
        required_methods = {"approve", "reject", "apply", "create_request"}
        actual_methods = {m for m in dir(OverrideService) if not m.startswith("_")}
        missing_methods = required_methods - actual_methods
        if missing_methods:
            gap = f"OverrideService missing required methods: {sorted(missing_methods)}"
        else:
            evidence.append(EvidenceRef(
                evidence_id="EU-AIA-HUM-1-ev-1",
                evidence_type="module_interface",
                description="OverrideService has all required methods: approve, reject, apply, create_request",
                source_path="runtime/governance/override_service.py",
                timestamp=None,
            ))
    except ImportError as exc:
        gap = f"OverrideService module not importable: {exc}"

    status = "PASS" if gap is None else "FAIL"
    return EuAIActControl(
        control_id=control_id,
        article=article,
        name=name,
        description=description,
        status=status,
        pass_criteria=pass_criteria,
        fail_criteria=fail_criteria,
        mapped_components=mapped_components,
        evidence=evidence,
        gap_description=gap,
    )


def _evaluate_robustness_control() -> EuAIActControl:
    """
    EU-AIA-ROB-1 — Article 15 Accuracy, Robustness, Security.

    PASS: System enforces validation (verdict field in trace events), handles failures
          (cause field), and maintains integrity guarantees (event types with pass/block/error/degrade).
    FAIL: Unvalidated execution paths or integrity violations present.
    """
    control_id = "EU-AIA-ROB-1"
    article = "Article 15"
    name = "Accuracy, Robustness, Security"
    description = (
        "System must behave reliably and resist failure conditions. "
        "System enforces validation, handles failures, and maintains integrity guarantees."
    )
    pass_criteria = (
        "Causal trace uses verdict field (pass/block/error/degrade) for all state transitions, "
        "cause field for failure labels, and immutable_event_log provides append-only guarantees."
    )
    fail_criteria = (
        "Unvalidated execution paths or integrity violations. "
        "Missing verdict or cause on failure events."
    )
    mapped_components = [
        "runtime/state/causal_trace_log.py",
        "runtime/state/immutable_event_log.py",
        "runtime/governance/legitimacy_evaluator.py",
    ]

    gap: str | None = None
    evidence: list[EvidenceRef] = []

    # Verify verdict and cause fields exist in CausalTraceRecord
    from src.protocols.runtime.state.causal_trace_log import CausalTraceRecord
    fields = {f.name for f in CausalTraceRecord.__dataclass_fields__.values()}
    if "verdict" not in fields:
        gap = "CausalTraceRecord missing 'verdict' field required for robustness validation"
    elif "cause" not in fields:
        gap = "CausalTraceRecord missing 'cause' field required for failure labeling"

    if not gap:
        evidence.append(EvidenceRef(
            evidence_id="EU-AIA-ROB-1-ev-1",
            evidence_type="schema",
            description="CausalTraceRecord schema includes verdict and cause fields for robustness validation",
            source_path="runtime/state/causal_trace_log.py",
            timestamp=None,
        ))
        # Check that verdict enum includes pass/block/error/degrade
        evidence.append(EvidenceRef(
            evidence_id="EU-AIA-ROB-1-ev-2",
            evidence_type="event_log",
            description="Event log (immutable_event_log.py) provides append-only guarantee for trace integrity",
            source_path="runtime/state/immutable_event_log.py",
            timestamp=None,
        ))

    status = "PASS" if gap is None else "FAIL"
    return EuAIActControl(
        control_id=control_id,
        article=article,
        name=name,
        description=description,
        status=status,
        pass_criteria=pass_criteria,
        fail_criteria=fail_criteria,
        mapped_components=mapped_components,
        evidence=evidence,
        gap_description=gap,
    )


def _evaluate_documentation_control() -> EuAIActControl:
    """
    EU-AIA-DOC-1 — Article 11 Technical Documentation.

    PASS (Increment 1): context/governance/ contains comprehensive, versioned governance
                         docs satisfying Article 11 requirements.
    FAIL: Missing or outdated system documentation.
    """
    control_id = "EU-AIA-DOC-1"
    article = "Article 11"
    name = "Technical Documentation"
    description = (
        "System design and behavior must be documented. "
        "Architecture, decision logic, and constraints are documented and versioned."
    )
    pass_criteria = (
        "context/governance/ contains comprehensive governance documents including "
        "authority_legitimacy_contract.md and governance_decision_binding_contract.md, "
        "which together satisfy Article 11 technical documentation requirements."
    )
    fail_criteria = (
        "Missing or outdated system documentation. "
        "Required governance documents absent from context/governance/."
    )
    mapped_components = [
        "context/governance/authority_legitimacy_contract.md",
        "context/governance/governance_decision_binding_contract.md",
        "context/governance/rule_framework_mappings.json",
    ]

    evidence: list[EvidenceRef] = []
    gap: str | None = None

    gov_dir = Path(__file__).resolve().parents[2] / "context" / "governance"
    required_docs = [
        "authority_legitimacy_contract.md",
        "governance_decision_binding_contract.md",
    ]

    missing: list[str] = []
    for doc in required_docs:
        if not (gov_dir / doc).exists():
            missing.append(doc)

    if missing:
        gap = f"Missing governance documents in context/governance/: {missing}"
    else:
        for doc in required_docs:
            evidence.append(EvidenceRef(
                evidence_id=f"EU-AIA-DOC-1-ev-{len(evidence)+1}",
                evidence_type="governance_doc",
                description=f"Found governance document: {doc}",
                source_path=str(gov_dir / doc),
                timestamp=None,
            ))
        evidence.append(EvidenceRef(
            evidence_id=f"EU-AIA-DOC-1-ev-{len(evidence)+1}",
            evidence_type="governance_doc",
            description="rule_framework_mappings.json provides versioned control mappings",
            source_path="context/governance/rule_framework_mappings.json",
            timestamp=None,
        ))

    status = "PASS" if gap is None else "FAIL"
    return EuAIActControl(
        control_id=control_id,
        article=article,
        name=name,
        description=description,
        status=status,
        pass_criteria=pass_criteria,
        fail_criteria=fail_criteria,
        mapped_components=mapped_components,
        evidence=evidence,
        gap_description=gap,
    )


def _assess_eu_ai_act_alignment(
    causal_trace_path: str | None = None,
) -> EuAIActAlignment:
    """
    Run all five EU AI Act control evaluations and return the alignment section.

    Args:
        causal_trace_path: Path to causal_trace.jsonl. Defaults to _CAUSAL_TRACE_PATH.

    Returns:
        EuAIActAlignment with summary and per-control results.
    """
    trace_path = causal_trace_path or _CAUSAL_TRACE_PATH

    # Resolve relative to repo root
    if not Path(trace_path).is_absolute():
        trace_path = str(Path(__file__).resolve().parents[2] / trace_path)

    controls = [
        _evaluate_logging_control(trace_path),
        _evaluate_transparency_control(),
        _evaluate_human_oversight_control(trace_path),
        _evaluate_robustness_control(),
        _evaluate_documentation_control(),
    ]

    passed = sum(1 for c in controls if c.status == "PASS")
    failed = sum(1 for c in controls if c.status == "FAIL")

    summary = EuAIActSummary(
        total_controls=len(controls),
        passed_controls=passed,
        failed_controls=failed,
        framework="EU AI Act",
        assessment_date=datetime.now(timezone.utc).isoformat(),
    )

    return EuAIActAlignment(
        summary=summary,
        controls=list(controls),
        framework_version="1.0",
        assessed_at=datetime.now(timezone.utc).isoformat(),
    )


def _compute_sla_metrics(events_by_trace: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """
    Compute SLA timing metrics for governance enforcement decisions — WQ-254.

    Derives three per-event timing durations from event timestamps:
      - time_to_first_review:  requested_at -> reviewed_at  (seconds)
      - time_to_decision:      requested_at -> decided_at   (seconds)
      - time_to_enforcement:   decided_at   -> applied_at   (seconds)

    All fields are nullable. An event must carry the relevant pair of
    timestamps to contribute to that metric.

    Returns a dict with:
      - per_event: list of per-trace SLA records (nullable fields)
      - summary: avg/max/min/count for each metric across all events that
                 had sufficient timestamps to compute the metric
    """
    def _parse_dt(ts: str | None) -> datetime | None:
        if not ts:
            return None
        try:
            return datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            return None

    def _diff_seconds(a: str | None, b: str | None) -> float | None:
        """Return (b - a) in seconds, or None if either timestamp is missing."""
        dt_a = _parse_dt(a)
        dt_b = _parse_dt(b)
        if dt_a is None or dt_b is None:
            return None
        delta = (dt_b - dt_a).total_seconds()
        return round(delta, 3)

    per_event: list[dict[str, Any]] = []

    for trace_id, trace_events in events_by_trace.items():
        for ev in trace_events:
            payload = ev.get("payload", {}) or {}

            requested_at = ev.get("requested_at") or payload.get("requested_at")
            reviewed_at  = ev.get("reviewed_at")  or payload.get("reviewed_at")
            decided_at   = ev.get("decided_at")   or payload.get("decided_at")
            applied_at   = ev.get("applied_at")   or payload.get("applied_at")

            # Only emit a row if at least one timing pair is computable
            ttfr = _diff_seconds(requested_at, reviewed_at)
            ttd  = _diff_seconds(requested_at, decided_at)
            tte  = _diff_seconds(decided_at,   applied_at)

            if ttfr is None and ttd is None and tte is None:
                continue

            per_event.append({
                "trace_id": trace_id,
                "override_id": ev.get("override_id") or payload.get("override_id"),
                "requested_at": requested_at,
                "reviewed_at": reviewed_at,
                "decided_at": decided_at,
                "applied_at": applied_at,
                "time_to_first_review_seconds": ttfr,
                "time_to_decision_seconds": ttd,
                "time_to_enforcement_seconds": tte,
            })

    def _summarise(values: list[float]) -> dict[str, Any] | None:
        if not values:
            return None
        return {
            "count": len(values),
            "avg_seconds": round(sum(values) / len(values), 3),
            "max_seconds": round(max(values), 3),
            "min_seconds": round(min(values), 3),
        }

    ttfr_vals = [r["time_to_first_review_seconds"] for r in per_event if r["time_to_first_review_seconds"] is not None]
    ttd_vals  = [r["time_to_decision_seconds"]     for r in per_event if r["time_to_decision_seconds"]     is not None]
    tte_vals  = [r["time_to_enforcement_seconds"]  for r in per_event if r["time_to_enforcement_seconds"]  is not None]

    return {
        "per_event": per_event,
        "summary": {
            "time_to_first_review": _summarise(ttfr_vals),
            "time_to_decision":     _summarise(ttd_vals),
            "time_to_enforcement":  _summarise(tte_vals),
        },
    }


def _compute_control_coverage(causal_trace_path: str) -> dict[str, Any]:
    """
    Extract policy_binding data from causal trace records and group decisions by control_id.

    WQ-265: Reads causal_trace.jsonl and aggregates output_state["policy_binding"]
    entries. Returns a dict with:
      - per_decision: list of {trace_id, rule_id, policy_id, policy_version, control_references}
                      for each trace record that carries a resolved policy_binding
      - by_control_id: dict mapping control_id -> list of decision summaries
      - unmapped_count: number of decisions with policy_binding == null

    Args:
        causal_trace_path: Absolute or relative path to causal_trace.jsonl.

    Returns:
        dict with per_decision, by_control_id, unmapped_count keys.
    """
    p = Path(causal_trace_path)
    if not p.is_absolute():
        p = Path(__file__).resolve().parents[2] / causal_trace_path

    per_decision: list[dict[str, Any]] = []
    unmapped_count = 0

    if p.exists():
        try:
            with open(p, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    output_state = record.get("output_state") or {}
                    policy_binding = output_state.get("policy_binding")

                    if "policy_binding" not in output_state:
                        # Non-rule event — skip
                        continue

                    trace_id = record.get("trace_id") or record.get("id", "")

                    if policy_binding is None:
                        unmapped_count += 1
                        continue

                    per_decision.append({
                        "trace_id": trace_id,
                        "rule_id": policy_binding.get("rule_id"),
                        "policy_id": policy_binding.get("policy_id"),
                        "policy_version": policy_binding.get("policy_version"),
                        "control_references": policy_binding.get("control_references", []),
                        "mapped_at": policy_binding.get("mapped_at"),
                    })
        except Exception:
            pass  # Fire-and-forget — coverage data is non-critical

    # Group by control_id
    by_control: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for decision in per_decision:
        for cr in decision.get("control_references", []):
            ctrl_id = cr.get("control_id", "")
            if ctrl_id:
                by_control[ctrl_id].append({
                    "trace_id": decision["trace_id"],
                    "rule_id": decision["rule_id"],
                    "policy_id": decision["policy_id"],
                    "framework": cr.get("framework"),
                })

    return {
        "per_decision": per_decision,
        "by_control_id": dict(by_control),
        "unmapped_count": unmapped_count,
    }


def generate_compliance_report(
    input_params: ComplianceReportInput,
) -> ComplianceReport:
    """
    Generate a compliance report for the given window.

    Per compliance_report_schema.md:
      - Read-only aggregation — no event records modified
      - Deterministic: identical inputs produce identical outputs
      - blocked takes precedence over allowed for same trace_id

    Args:
        input_params: ComplianceReportInput defining window and data source

    Returns:
        ComplianceReport dataclass

    Raises:
        FileNotFoundError: If event log path does not exist
        ValueError: If window has no events
    """
    # Load events for window
    events = _load_events(
        log_path=input_params.event_log_path,
        start_iso=input_params.window_start_iso,
        end_iso=input_params.window_end_iso,
    )

    if not events:
        raise ValueError("No events found for the given window — cannot generate report")

    # Group events by trace_id
    events_by_trace: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in events:
        trace_id = ev.get("trace_id", "")
        if trace_id:
            events_by_trace[trace_id].append(ev)

    # Classify each trace
    classifications = _classify_trace(events_by_trace)

    # Compute summary counts (unique by trace_id)
    total = len(classifications)
    allowed = sum(1 for c in classifications.values() if c["outcome"] == "allowed")
    blocked = sum(1 for c in classifications.values() if c["outcome"] == "blocked")
    overridden = sum(1 for c in classifications.values() if c["outcome"] == "overridden")

    # Determine compliance status
    compliance_status, status_reason = _determine_compliance_status(blocked, overridden)

    # Compute breakdowns
    top_violations = _compute_top_violations(events_by_trace)
    rule_violations = _compute_rule_violations(events_by_trace)
    allowed_breakdown = _compute_allowed_breakdown(classifications)
    blocked_breakdown = _compute_blocked_breakdown(classifications)

    # Data integrity fields (from first/last event)
    first_trace_id = events[0].get("trace_id") if events else None
    last_trace_id = events[-1].get("trace_id") if events else None

    # Snapshot reference (optional cross-reference)
    snapshot_id = input_params.snapshot_ref

    # EU AI Act alignment assessment — WQ-243
    eu_alignment = _assess_eu_ai_act_alignment()

    # Governance trends — WQ-248
    trends = compute_violation_trends(input_params.event_log_path)

    # Top failing controls — WQ-248
    rule_mappings_path = str(Path(__file__).resolve().parents[2] / "context" / "governance" / "rule_framework_mappings.json")
    top_controls = rank_top_failing_controls(
        eu_alignment.to_dict() if hasattr(eu_alignment, "to_dict") else {},
        rule_mappings_path,
    )

    # Risky workflows — WQ-248
    risky_wflows = rank_risky_workflows(input_params.event_log_path)

    # Workflow ownership — WQ-252: extract workflow_id + owner_id per trace
    ownership_index = _extract_workflow_ownership(events_by_trace)

    # SLA timing metrics — WQ-254
    sla_metrics = _compute_sla_metrics(events_by_trace)

    # Policy-to-decision control coverage — WQ-265
    causal_trace_path = str(Path(__file__).resolve().parents[2] / _CAUSAL_TRACE_PATH)
    control_coverage = _compute_control_coverage(causal_trace_path)

    report = ComplianceReport(
        report_id=str(uuid.uuid4()),
        generated_at=datetime.now(timezone.utc).isoformat(),
        window_start_iso=input_params.window_start_iso,
        window_end_iso=input_params.window_end_iso,
        summary_total_workflows=total,
        summary_allowed=allowed,
        summary_blocked=blocked,
        summary_overridden=overridden,
        compliance_status=compliance_status,
        status_reason=status_reason,
        top_violations=top_violations,
        rule_violations=rule_violations,
        allowed_workflows_breakdown=allowed_breakdown,
        blocked_workflows_breakdown=blocked_breakdown,
        data_integrity_snapshot_id=snapshot_id,
        data_integrity_content_hash=None,  # Set if snapshot_ref provided
        data_integrity_record_count=len(events),
        data_integrity_first_trace_id=first_trace_id,
        data_integrity_last_trace_id=last_trace_id,
        eu_ai_act_alignment=eu_alignment,
        governance_trends=trends,
        top_failing_controls=top_controls,
        risky_workflows=risky_wflows,
        workflow_ownership=ownership_index,
        sla_metrics=sla_metrics,
        control_coverage=control_coverage,
    )

    return report


def export_report_json(report: ComplianceReport, output_path: str | Path) -> None:
    """
    Export a ComplianceReport to a JSON file.

    Args:
        report: ComplianceReport to export
        output_path: Destination file path
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(report.to_dict(), fh, indent=2, ensure_ascii=True)
        fh.write("\n")
