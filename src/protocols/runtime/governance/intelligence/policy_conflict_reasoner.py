"""WQ-UNI-3289 - Policy Conflict Reasoner.

See team/handoffs/cluster_5a_governance_intelligence_unified_architect_design.md section 3.4.

classify_conflict(action, layer_positions) -> ConflictClassification.
Pure function. Classifies conflicts only; does not resolve.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping

from .envelope import GovernedAction, max_severity
from .consequence_classifier import Severity


class Layer(str, Enum):
    LOCAL = "Local"
    LAN = "LAN"
    ENTERPRISE = "Enterprise"
    DISCOVERY = "Discovery"

    @classmethod
    def ordinal(cls, layer: "Layer") -> int:
        order = (cls.LOCAL, cls.LAN, cls.ENTERPRISE, cls.DISCOVERY)
        return order.index(layer)


class ConflictAxis(str, Enum):
    POLICY = "policy"
    EVIDENCE = "evidence"
    AUTHORITY = "authority"
    JURISDICTION = "jurisdiction"
    CONSENT = "consent"
    TIMING = "timing"


_BLOCKING_AXES = frozenset({ConflictAxis.POLICY, ConflictAxis.AUTHORITY, ConflictAxis.JURISDICTION})


@dataclass(frozen=True)
class LayerPosition:
    layer: Layer
    decision: str  # allow | deny | defer | absent
    policy_ref: str | None
    evidence_ref_set: frozenset[str]
    authority_ref: str | None
    jurisdiction: str | None
    consent_ref: str | None
    decided_at: str  # ISO8601 UTC

    def __post_init__(self) -> None:
        if self.decision not in ("allow", "deny", "defer", "absent"):
            raise ValueError(f"invalid decision: {self.decision!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer": self.layer.value,
            "decision": self.decision,
            "policy_ref": self.policy_ref,
            "evidence_ref_set": sorted(self.evidence_ref_set),
            "authority_ref": self.authority_ref,
            "jurisdiction": self.jurisdiction,
            "consent_ref": self.consent_ref,
            "decided_at": self.decided_at,
        }


@dataclass(frozen=True)
class ConflictFinding:
    axis: ConflictAxis
    layers_in_conflict: tuple[Layer, ...]
    severity: Severity
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "axis": self.axis.value,
            "layers_in_conflict": [l.value for l in self.layers_in_conflict],
            "severity": self.severity.value,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ConflictFinding":
        return cls(
            axis=ConflictAxis(data["axis"]),
            layers_in_conflict=tuple(Layer(l) for l in data["layers_in_conflict"]),
            severity=Severity(data["severity"]),
            detail=data["detail"],
        )


@dataclass(frozen=True)
class ConflictClassification:
    findings: tuple[ConflictFinding, ...]
    summary_severity: Severity
    is_blocking: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "findings": [f.to_dict() for f in self.findings],
            "summary_severity": self.summary_severity.value,
            "is_blocking": self.is_blocking,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ConflictClassification":
        return cls(
            findings=tuple(ConflictFinding.from_dict(f) for f in data.get("findings", ())),
            summary_severity=Severity(data["summary_severity"]),
            is_blocking=bool(data["is_blocking"]),
        )


def _parse_iso(ts: str) -> datetime:
    s = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _present(positions: Mapping[Layer, LayerPosition]) -> dict[Layer, LayerPosition]:
    return {l: p for l, p in positions.items() if p.decision != "absent"}


def _check_policy(positions: dict[Layer, LayerPosition]) -> ConflictFinding | None:
    decisions = {l: p.decision for l, p in positions.items() if p.decision in ("allow", "deny")}
    if len(set(decisions.values())) > 1:
        layers = tuple(sorted(decisions.keys(), key=Layer.ordinal))
        return ConflictFinding(
            axis=ConflictAxis.POLICY,
            layers_in_conflict=layers,
            severity=Severity.ELEVATED,
            detail="; ".join(f"{l.value}={d}" for l, d in sorted(decisions.items(), key=lambda kv: Layer.ordinal(kv[0]))),
        )
    return None


def _check_evidence(positions: dict[Layer, LayerPosition]) -> ConflictFinding | None:
    if len(positions) < 2:  # pragma: no cover - guarded by classify_conflict pre-check
        return None
    layers_sorted = sorted(positions.keys(), key=Layer.ordinal)
    decisions = {l: positions[l].decision for l in layers_sorted if positions[l].decision in ("allow", "deny")}
    if len(set(decisions.values())) <= 1:
        return None
    # Disagreeing layers with non-overlapping evidence sets
    disagreeing = list(decisions.keys())
    sets = [positions[l].evidence_ref_set for l in disagreeing]
    if any(a & b for i, a in enumerate(sets) for b in sets[i+1:]):
        return None
    return ConflictFinding(
        axis=ConflictAxis.EVIDENCE,
        layers_in_conflict=tuple(disagreeing),
        severity=Severity.MODERATE,
        detail="; ".join(f"{l.value}=evidence:{sorted(positions[l].evidence_ref_set)}" for l in disagreeing),
    )


def _check_authority(positions: dict[Layer, LayerPosition]) -> ConflictFinding | None:
    layers = sorted(positions.keys(), key=Layer.ordinal)
    refs = [(l, positions[l].authority_ref) for l in layers if positions[l].authority_ref]
    if len({r for _, r in refs}) > 1:
        return ConflictFinding(
            axis=ConflictAxis.AUTHORITY,
            layers_in_conflict=tuple(l for l, _ in refs),
            severity=Severity.ELEVATED,
            detail="; ".join(f"{l.value}=authority:{r}" for l, r in refs),
        )
    return None


def _check_jurisdiction(positions: dict[Layer, LayerPosition]) -> ConflictFinding | None:
    layers = sorted(positions.keys(), key=Layer.ordinal)
    juris = [(l, positions[l].jurisdiction) for l in layers if positions[l].jurisdiction]
    if len({j for _, j in juris}) > 1:
        return ConflictFinding(
            axis=ConflictAxis.JURISDICTION,
            layers_in_conflict=tuple(l for l, _ in juris),
            severity=Severity.ELEVATED,
            detail="; ".join(f"{l.value}=jurisdiction:{j}" for l, j in juris),
        )
    return None


def _check_consent(positions: dict[Layer, LayerPosition]) -> ConflictFinding | None:
    has_none = [l for l, p in positions.items() if p.consent_ref is None]
    has_some = [l for l, p in positions.items() if p.consent_ref is not None]
    if not has_none or not has_some:
        return None
    decisions = {positions[l].decision for l in positions if positions[l].decision in ("allow", "deny")}
    if len(decisions) <= 1:
        return None
    layers = tuple(sorted(list(has_none) + list(has_some), key=Layer.ordinal))
    return ConflictFinding(
        axis=ConflictAxis.CONSENT,
        layers_in_conflict=layers,
        severity=Severity.MODERATE,
        detail=f"missing_consent_in={[l.value for l in has_none]} present_in={[l.value for l in has_some]}",
    )


def _check_timing(positions: dict[Layer, LayerPosition]) -> ConflictFinding | None:
    if len(positions) < 2:  # pragma: no cover - guarded by classify_conflict pre-check
        return None
    decisions = {positions[l].decision for l in positions if positions[l].decision in ("allow", "deny")}
    if len(decisions) <= 1:
        return None
    times = [_parse_iso(p.decided_at) for p in positions.values()]
    gap = (max(times) - min(times)).total_seconds()
    if gap <= 86400:
        return None
    layers = tuple(sorted(positions.keys(), key=Layer.ordinal))
    return ConflictFinding(
        axis=ConflictAxis.TIMING,
        layers_in_conflict=layers,
        severity=Severity.LOW,
        detail=f"gap_seconds={int(gap)}",
    )


def classify_conflict(
    action: GovernedAction,
    layer_positions: Mapping[Layer, LayerPosition],
) -> ConflictClassification:
    present = _present(dict(layer_positions))
    if len(present) < 2:
        return ConflictClassification(findings=(), summary_severity=Severity.NONE, is_blocking=False)

    findings: list[ConflictFinding] = []
    for check in (_check_policy, _check_evidence, _check_authority,
                  _check_jurisdiction, _check_consent, _check_timing):
        f = check(present)
        if f is not None:
            findings.append(f)

    if not findings:
        return ConflictClassification(findings=(), summary_severity=Severity.NONE, is_blocking=False)

    summary = Severity(max_severity(*(f.severity.value for f in findings)))
    is_blocking = any(
        f.axis in _BLOCKING_AXES and f.severity >= Severity.ELEVATED
        for f in findings
    )
    return ConflictClassification(
        findings=tuple(findings), summary_severity=summary, is_blocking=is_blocking,
    )
