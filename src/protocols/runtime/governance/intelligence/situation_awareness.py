"""WQ-UNI-3286 — Situation Awareness Layer.

See team/handoffs/cluster_5a_governance_intelligence_unified_architect_design.md section 3.1.

classify_situation(action, *, ai_systems, scopes) -> SituationClassification.

Deterministic, pure-function: same input -> same output. No I/O.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field
from enum import Enum
from typing import Iterable, Mapping, Any

from src.protocols.runtime.governance.data_classification import DataClassification
from .envelope import GovernedAction


class Intent(str, Enum):
    READ = "read"
    WRITE = "write"
    DECIDE = "decide"
    NOTIFY = "notify"
    ESCALATE = "escalate"
    DELETE = "delete"
    EXPORT = "export"
    CONFIGURE = "configure"
    SIMULATE = "simulate"
    UNKNOWN = "unknown"


class ActionType(str, Enum):
    QUERY = "query"
    MUTATION = "mutation"
    SIDE_EFFECT_EXTERNAL = "side_effect_external"
    SIDE_EFFECT_INTERNAL = "side_effect_internal"
    META = "meta"


class RegulatoryDomain(str, Enum):
    EU_AI_ACT = "eu_ai_act"
    GDPR = "gdpr"
    UK_GDPR = "uk_gdpr"
    HIPAA = "hipaa"
    FCA_PRA = "fca_pra"
    SOC2 = "soc2"
    EIDAS = "eidas"
    NONE = "none"


# Intent rules: keyed by lowercased substring of raw_intent_hint
_INTENT_RULES: tuple[tuple[str, Intent], ...] = (
    ("delete", Intent.DELETE),
    ("export", Intent.EXPORT),
    ("configure", Intent.CONFIGURE),
    ("config", Intent.CONFIGURE),
    ("escalate", Intent.ESCALATE),
    ("notify", Intent.NOTIFY),
    ("decide", Intent.DECIDE),
    ("approve", Intent.DECIDE),
    ("simulate", Intent.SIMULATE),
    ("dry-run", Intent.SIMULATE),
    ("read", Intent.READ),
    ("get", Intent.READ),
    ("list", Intent.READ),
    ("write", Intent.WRITE),
    ("create", Intent.WRITE),
    ("update", Intent.WRITE),
)


# Action-type rules derived from Intent
_INTENT_TO_ACTION_TYPE: dict[Intent, ActionType] = {
    Intent.READ: ActionType.QUERY,
    Intent.WRITE: ActionType.MUTATION,
    Intent.DECIDE: ActionType.MUTATION,
    Intent.NOTIFY: ActionType.SIDE_EFFECT_EXTERNAL,
    Intent.ESCALATE: ActionType.SIDE_EFFECT_INTERNAL,
    Intent.DELETE: ActionType.MUTATION,
    Intent.EXPORT: ActionType.SIDE_EFFECT_EXTERNAL,
    Intent.CONFIGURE: ActionType.META,
    Intent.SIMULATE: ActionType.META,
    Intent.UNKNOWN: ActionType.META,
}


@dataclass(frozen=True)
class AISystem:
    """Lightweight adapter for the ai_system registry without circular import."""
    system_id: str
    system_class: str
    regulatory_domains: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Scope:
    """Lightweight adapter for scope registry without circular import."""
    scope_id: str
    target_system_id: str | None = None
    regulatory_domains: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class SituationClassification:
    intent: Intent
    target_system_id: str | None
    target_system_class: str
    data_class: DataClassification
    action_type: ActionType
    regulatory_domains: frozenset[RegulatoryDomain]
    classification_reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent": self.intent.value,
            "target_system_id": self.target_system_id,
            "target_system_class": self.target_system_class,
            "data_class": self.data_class.value,
            "action_type": self.action_type.value,
            "regulatory_domains": sorted(d.value for d in self.regulatory_domains),
            "classification_reason": self.classification_reason,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SituationClassification":
        return cls(
            intent=Intent(data["intent"]),
            target_system_id=data.get("target_system_id"),
            target_system_class=data["target_system_class"],
            data_class=DataClassification(data["data_class"]),
            action_type=ActionType(data["action_type"]),
            regulatory_domains=frozenset(
                RegulatoryDomain(d) for d in data.get("regulatory_domains", [])
            ),
            classification_reason=data["classification_reason"],
        )


def _classify_intent(hint: str | None) -> Intent:
    if not hint:
        return Intent.UNKNOWN
    h = hint.lower()
    for needle, intent in _INTENT_RULES:
        if needle in h:
            return intent
    return Intent.UNKNOWN


def _resolve_target(
    target_hint: str | None,
    ai_systems: Iterable[AISystem],
) -> tuple[str | None, str, tuple[RegulatoryDomain, ...]]:
    if not target_hint:
        return None, "unknown", ()
    for sys_ in ai_systems:
        if sys_.system_id == target_hint:
            doms = tuple(_to_domain(d) for d in sys_.regulatory_domains)
            return sys_.system_id, sys_.system_class, doms
    return target_hint, "unknown", ()


def _to_domain(name: str) -> RegulatoryDomain:
    try:
        return RegulatoryDomain(name)
    except ValueError:
        return RegulatoryDomain.NONE


def _resolve_data_class(action: GovernedAction) -> DataClassification:
    # Deterministic default: if any data_refs present, treat as INTERNAL; else PUBLIC.
    # Real data classification is performed elsewhere; this layer derives a lower-bound
    # signal used for routing only.
    if action.data_refs:
        return DataClassification.INTERNAL
    return DataClassification.PUBLIC


def _resolve_scope_domains(
    action: GovernedAction,
    scopes: Iterable[Scope],
) -> tuple[RegulatoryDomain, ...]:
    out: list[RegulatoryDomain] = []
    for scope in scopes:
        if scope.target_system_id and scope.target_system_id == action.target_hint:
            for d in scope.regulatory_domains:
                out.append(_to_domain(d))
    return tuple(out)


def classify_situation(
    action: GovernedAction,
    *,
    ai_systems: Iterable[AISystem] = (),
    scopes: Iterable[Scope] = (),
) -> SituationClassification:
    intent = _classify_intent(action.raw_intent_hint)
    target_id, target_class, sys_domains = _resolve_target(action.target_hint, ai_systems)
    scope_domains = _resolve_scope_domains(action, scopes)

    all_domains = frozenset(d for d in (sys_domains + scope_domains) if d != RegulatoryDomain.NONE)
    if not all_domains:
        all_domains = frozenset({RegulatoryDomain.NONE})

    action_type = _INTENT_TO_ACTION_TYPE[intent]
    data_class = _resolve_data_class(action)

    reasons: list[str] = []
    reasons.append(f"intent={intent.value}({'rule' if intent is not Intent.UNKNOWN else 'unknown'})")
    reasons.append(f"target={target_class}")
    reasons.append(f"action_type={action_type.value}")
    reasons.append(f"data_class={data_class.value}")
    reasons.append(f"domains={sorted(d.value for d in all_domains)}")
    reason = "; ".join(reasons)

    return SituationClassification(
        intent=intent,
        target_system_id=target_id,
        target_system_class=target_class,
        data_class=data_class,
        action_type=action_type,
        regulatory_domains=all_domains,
        classification_reason=reason,
    )
