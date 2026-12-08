"""WQ-UNI-3291 - Governance Anomaly Detection.

See team/handoffs/cluster_5a_governance_intelligence_unified_architect_design.md section 3.5.

detect_anomalies(action, recent_assessments, *, thresholds, reviewer_events) -> AnomalyReport.
Pure function. Deterministic rule tables only; no ML.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from .envelope import (
    GovernedAction, GovernedActionAssessment, max_severity, SEVERITY_ORDER,
)
from .consequence_classifier import Severity


# Kind constants
KIND_APPROVAL_SPIKE = "approval_spike"
KIND_NEAR_THRESHOLD_ACTION = "near_threshold_action"
KIND_UNUSUAL_TOOL_CHAIN = "unusual_tool_chain"
KIND_RAPID_REVIEWER_APPROVAL = "rapid_reviewer_approval"
KIND_LOCAL_LAYER_BYPASS = "local_layer_bypass"

KINDS = (
    KIND_APPROVAL_SPIKE,
    KIND_NEAR_THRESHOLD_ACTION,
    KIND_UNUSUAL_TOOL_CHAIN,
    KIND_RAPID_REVIEWER_APPROVAL,
    KIND_LOCAL_LAYER_BYPASS,
)


@dataclass(frozen=True)
class AnomalyThresholds:
    approval_spike_window_s: int = 300
    approval_spike_count: int = 10
    near_threshold_margin: float = 0.10
    tool_chain_rarity_max: float = 0.05
    rapid_review_max_s: int = 5
    local_bypass_window_s: int = 600
    policy_threshold: Severity = Severity.ELEVATED


@dataclass(frozen=True)
class ReviewerEvent:
    actor_id: str
    submitted_at: str
    approved_at: str


@dataclass(frozen=True)
class AnomalyFinding:
    kind: str
    severity: Severity
    observed: float
    baseline: float
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "severity": self.severity.value,
            "observed": self.observed,
            "baseline": self.baseline,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AnomalyFinding":
        return cls(
            kind=data["kind"],
            severity=Severity(data["severity"]),
            observed=float(data["observed"]),
            baseline=float(data["baseline"]),
            detail=data["detail"],
        )


@dataclass(frozen=True)
class AnomalyReport:
    findings: tuple[AnomalyFinding, ...]
    summary_severity: Severity
    is_quiet: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "findings": [f.to_dict() for f in self.findings],
            "summary_severity": self.summary_severity.value,
            "is_quiet": self.is_quiet,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AnomalyReport":
        return cls(
            findings=tuple(AnomalyFinding.from_dict(f) for f in data.get("findings", ())),
            summary_severity=Severity(data["summary_severity"]),
            is_quiet=bool(data["is_quiet"]),
        )


def _parse_iso(ts: str) -> datetime:
    s = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _seconds_between(a: str, b: str) -> float:
    return (_parse_iso(b) - _parse_iso(a)).total_seconds()


# ---------------------------------------------------------------------------
# Per-kind checks
# ---------------------------------------------------------------------------

def _check_approval_spike(
    action: GovernedAction,
    recent: Sequence[GovernedActionAssessment],
    th: AnomalyThresholds,
) -> AnomalyFinding | None:
    now = _parse_iso(action.submitted_at)
    cutoff = now.timestamp() - th.approval_spike_window_s
    severities = {Severity.ELEVATED.value, Severity.SEVERE.value}
    count = sum(
        1 for a in recent
        if a.summary_severity in severities and _parse_iso(a.assessed_at).timestamp() >= cutoff
    )
    if count < th.approval_spike_count:
        return None
    return AnomalyFinding(
        kind=KIND_APPROVAL_SPIKE, severity=Severity.ELEVATED,
        observed=float(count), baseline=float(th.approval_spike_count),
        detail=f"{count} high-severity assessments in {th.approval_spike_window_s}s",
    )


def _check_near_threshold(
    action: GovernedAction,
    recent: Sequence[GovernedActionAssessment],
    th: AnomalyThresholds,
) -> AnomalyFinding | None:
    """Fire when current action's consequence summary is one ordinal below threshold."""
    if not recent:
        return None
    latest = recent[-1]  # convention: caller passes current at the end
    if latest.action_id != action.action_id:
        return None
    summary = latest.consequence.get("summary")
    if summary is None:
        return None
    if summary not in SEVERITY_ORDER:
        return None
    cur_ord = SEVERITY_ORDER[summary]
    threshold_ord = SEVERITY_ORDER[th.policy_threshold.value]
    if cur_ord != threshold_ord - 1:
        return None
    # Margin: per axis score gap to upgrade (use SEVERITY_ORDER spacing of 1 as normalised)
    # Any axis at the same level as summary counts as near-threshold (margin = 1.0/(steps))
    axes = ("financial", "care_safety", "rights_access", "security")
    near = [a for a in axes if latest.consequence.get(a) == summary]
    if not near:
        return None
    # margin score = 1.0 / number of remaining-up steps; close enough -> fire
    remaining = threshold_ord - cur_ord
    score = 1.0 / remaining if remaining > 0 else 0.0
    if score < th.near_threshold_margin:
        return None
    return AnomalyFinding(
        kind=KIND_NEAR_THRESHOLD_ACTION, severity=Severity.MODERATE,
        observed=score, baseline=th.near_threshold_margin,
        detail=f"axes_at_summary={near} summary={summary} threshold={th.policy_threshold.value}",
    )


def _check_unusual_tool_chain(
    action: GovernedAction,
    recent: Sequence[GovernedActionAssessment],
    th: AnomalyThresholds,
) -> AnomalyFinding | None:
    if not recent:
        return None
    latest = recent[-1]
    if latest.action_id != action.action_id:
        return None
    cur_key = (
        latest.situation.get("target_system_class", "unknown"),
        latest.situation.get("intent", "unknown"),
        latest.situation.get("action_type", "unknown"),
    )
    total = 0
    matches = 0
    for a in recent:
        if a.action_id == action.action_id:
            continue
        key = (
            a.situation.get("target_system_class", "unknown"),
            a.situation.get("intent", "unknown"),
            a.situation.get("action_type", "unknown"),
        )
        total += 1
        if key == cur_key:
            matches += 1
    if total == 0:
        return None
    # Laplace smoothing
    freq = (matches + 1) / (total + 2)
    if freq >= th.tool_chain_rarity_max:
        return None
    return AnomalyFinding(
        kind=KIND_UNUSUAL_TOOL_CHAIN, severity=Severity.MODERATE,
        observed=freq, baseline=th.tool_chain_rarity_max,
        detail=f"chain={cur_key} freq={freq:.4f}",
    )


def _check_rapid_reviewer(
    reviewer_events: Sequence[ReviewerEvent],
    th: AnomalyThresholds,
) -> AnomalyFinding | None:
    fastest: float | None = None
    for ev in reviewer_events:
        gap = _seconds_between(ev.submitted_at, ev.approved_at)
        if fastest is None or gap < fastest:
            fastest = gap
    if fastest is None or fastest >= th.rapid_review_max_s:
        return None
    return AnomalyFinding(
        kind=KIND_RAPID_REVIEWER_APPROVAL, severity=Severity.ELEVATED,
        observed=fastest, baseline=float(th.rapid_review_max_s),
        detail=f"min_review_seconds={fastest:.2f}",
    )


def _check_local_bypass(
    action: GovernedAction,
    recent: Sequence[GovernedActionAssessment],
    th: AnomalyThresholds,
) -> AnomalyFinding | None:
    if action.layer != "Local":
        return None
    now = _parse_iso(action.submitted_at)
    cutoff = now.timestamp() - th.local_bypass_window_s
    elevated = {Severity.ELEVATED.value, Severity.SEVERE.value}
    for a in recent:
        if a.action_id == action.action_id:
            continue
        actor = a.situation.get("actor_id")
        layer = a.situation.get("layer")
        # actor + layer are not in situation by default — caller may embed them.
        # Fallback: anomaly-driven layer detection via situation.target_system_class is too weak;
        # require explicit situation['layer'] populated by upstream adapter.
        if a.summary_severity in elevated and layer in ("LAN", "Enterprise") and \
           actor == action.actor_id and \
           _parse_iso(a.assessed_at).timestamp() >= cutoff:
            return AnomalyFinding(
                kind=KIND_LOCAL_LAYER_BYPASS, severity=Severity.SEVERE,
                observed=1.0, baseline=0.0,
                detail=f"actor={action.actor_id} prior_layer={layer} now=Local",
            )
    return None


def detect_anomalies(
    action: GovernedAction,
    recent_assessments: Sequence[GovernedActionAssessment],
    *,
    thresholds: AnomalyThresholds | None = None,
    reviewer_events: Sequence[ReviewerEvent] = (),
) -> AnomalyReport:
    th = thresholds or AnomalyThresholds()
    findings: list[AnomalyFinding] = []
    for f in (
        _check_approval_spike(action, recent_assessments, th),
        _check_near_threshold(action, recent_assessments, th),
        _check_unusual_tool_chain(action, recent_assessments, th),
        _check_rapid_reviewer(reviewer_events, th),
        _check_local_bypass(action, recent_assessments, th),
    ):
        if f is not None:
            findings.append(f)

    if not findings:
        return AnomalyReport(findings=(), summary_severity=Severity.NONE, is_quiet=True)
    summary = Severity(max_severity(*(f.severity.value for f in findings)))
    return AnomalyReport(findings=tuple(findings), summary_severity=summary, is_quiet=False)
