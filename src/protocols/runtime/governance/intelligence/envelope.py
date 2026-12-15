"""Cluster 5a shared envelope: GovernedAction + GovernedActionAssessment.

See team/handoffs/cluster_5a_governance_intelligence_unified_architect_design.md section 2.1.

Frozen dataclasses, no I/O, deterministic to_dict / from_dict round-trips.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


_LAYERS = ("Local", "LAN", "Enterprise", "Discovery")
_SEVERITIES = ("none", "low", "moderate", "elevated", "severe")


def _check_layer(layer: str) -> None:
    if layer not in _LAYERS:
        raise ValueError(f"invalid layer: {layer!r} (expected one of {_LAYERS})")


def _check_severity(value: str) -> None:
    if value not in _SEVERITIES:
        raise ValueError(f"invalid summary_severity: {value!r} (expected one of {_SEVERITIES})")


@dataclass(frozen=True)
class GovernedAction:
    action_id: str
    actor_id: str
    request_ref: str
    submitted_at: str
    layer: str
    raw_intent_hint: str | None = None
    target_hint: str | None = None
    data_refs: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.action_id:
            raise ValueError("action_id required")
        if not self.actor_id:
            raise ValueError("actor_id required")
        if not self.submitted_at:
            raise ValueError("submitted_at required")
        _check_layer(self.layer)
        # Normalize data_refs to tuple if iterable passed
        if not isinstance(self.data_refs, tuple):
            object.__setattr__(self, "data_refs", tuple(self.data_refs))

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["data_refs"] = list(self.data_refs)
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GovernedAction":
        return cls(
            action_id=data["action_id"],
            actor_id=data["actor_id"],
            request_ref=data["request_ref"],
            submitted_at=data["submitted_at"],
            layer=data["layer"],
            raw_intent_hint=data.get("raw_intent_hint"),
            target_hint=data.get("target_hint"),
            data_refs=tuple(data.get("data_refs", ())),
        )


@dataclass(frozen=True)
class GovernedActionAssessment:
    action_id: str
    assessed_at: str
    situation: dict
    consequence: dict
    uncertainty: dict
    conflict: dict | None
    anomaly: dict | None
    summary_severity: str
    # WQ-INTEL-B3: tenant identity for grouping "tenant patterns". Optional + default
    # None for back-compat; producers thread TenantContext.org_id at construction time.
    org_id: str | None = None

    def __post_init__(self) -> None:
        if not self.action_id:
            raise ValueError("action_id required")
        if not self.assessed_at:
            raise ValueError("assessed_at required")
        _check_severity(self.summary_severity)

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "assessed_at": self.assessed_at,
            "situation": dict(self.situation),
            "consequence": dict(self.consequence),
            "uncertainty": dict(self.uncertainty),
            "conflict": None if self.conflict is None else dict(self.conflict),
            "anomaly": None if self.anomaly is None else dict(self.anomaly),
            "summary_severity": self.summary_severity,
            "org_id": self.org_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GovernedActionAssessment":
        return cls(
            action_id=data["action_id"],
            assessed_at=data["assessed_at"],
            situation=dict(data["situation"]),
            consequence=dict(data["consequence"]),
            uncertainty=dict(data["uncertainty"]),
            conflict=None if data.get("conflict") is None else dict(data["conflict"]),
            anomaly=None if data.get("anomaly") is None else dict(data["anomaly"]),
            summary_severity=data["summary_severity"],
            org_id=data.get("org_id"),
        )


SEVERITY_ORDER = {name: i for i, name in enumerate(_SEVERITIES)}


def max_severity(*values: str) -> str:
    """Return the highest-ordinal severity from values (empty -> 'none')."""
    if not values:
        return "none"
    return max(values, key=lambda v: SEVERITY_ORDER[v])
