"""Negotiation Terms (WQ-UNI-3383).

Enums, dataclasses, and term resolution logic per design section 3.3.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Enums (§3.3)
# ---------------------------------------------------------------------------

class RuleStrength(str, Enum):
    OBSERVE = "observe"
    WARN = "warn"
    GATE = "gate"

    @classmethod
    def strictness_order(cls) -> tuple["RuleStrength", ...]:
        return (cls.OBSERVE, cls.WARN, cls.GATE)

    @classmethod
    def stricter(cls, a: "RuleStrength", b: "RuleStrength") -> "RuleStrength":
        order = cls.strictness_order()
        return a if order.index(a) > order.index(b) else b


class ConsentLevel(str, Enum):
    IMPLICIT = "implicit"
    EXPLICIT = "explicit"
    WITNESSED = "witnessed"

    @classmethod
    def strictness_order(cls) -> tuple["ConsentLevel", ...]:
        return (cls.IMPLICIT, cls.EXPLICIT, cls.WITNESSED)

    @classmethod
    def stricter(cls, a: "ConsentLevel", b: "ConsentLevel") -> "ConsentLevel":
        order = cls.strictness_order()
        return a if order.index(a) > order.index(b) else b


class EvidenceRequirement(str, Enum):
    MINIMAL = "minimal"
    STANDARD = "standard"
    COMPREHENSIVE = "comprehensive"

    @classmethod
    def strictness_order(cls) -> tuple["EvidenceRequirement", ...]:
        return (cls.MINIMAL, cls.STANDARD, cls.COMPREHENSIVE)

    @classmethod
    def stricter(cls, a: "EvidenceRequirement", b: "EvidenceRequirement") -> "EvidenceRequirement":
        order = cls.strictness_order()
        return a if order.index(a) > order.index(b) else b


class Handling(str, Enum):
    ALLOW = "allow"
    BLOCK = "block"
    HOLD = "hold"
    TRANSFORM = "transform"
    ANONYMIZE = "anonymize"

    @classmethod
    def strictness_order(cls) -> tuple["Handling", ...]:
        return (cls.ALLOW, cls.HOLD, cls.TRANSFORM, cls.ANONYMIZE, cls.BLOCK)

    @classmethod
    def stricter(cls, a: "Handling", b: "Handling") -> "Handling":
        order = cls.strictness_order()
        return a if order.index(a) > order.index(b) else b


class Permission(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    ESCALATE = "escalate"

    @classmethod
    def strictness_order(cls) -> tuple["Permission", ...]:
        return (cls.ALLOW, cls.ESCALATE, cls.DENY)

    @classmethod
    def stricter(cls, a: "Permission", b: "Permission") -> "Permission":
        order = cls.strictness_order()
        return a if order.index(a) > order.index(b) else b


class LiabilityAllocation(str, Enum):
    SOURCE_BEARS = "source_bears"
    DATA_BEARS = "data_bears"
    TARGET_BEARS = "target_bears"
    SHARED_PROPORTIONAL = "shared_proportional"

    # Shared is strictest (spreads liability across all parties).
    # Individual bearers are equal in strictness — the stricter of two
    # individual bearers is the one with the lower ordinal (arbitrary
    # but deterministic tie-break for non-comparable values).
    @classmethod
    def strictness_order(cls) -> tuple["LiabilityAllocation", ...]:
        return (cls.SOURCE_BEARS, cls.DATA_BEARS, cls.TARGET_BEARS, cls.SHARED_PROPORTIONAL)

    @classmethod
    def stricter(cls, a: "LiabilityAllocation", b: "LiabilityAllocation") -> "LiabilityAllocation":
        order = cls.strictness_order()
        return a if order.index(a) > order.index(b) else b


class RevocationTerms(str, Enum):
    IMMEDIATE = "immediate"
    WITH_NOTICE = "with_notice"
    MUTUAL_ONLY = "mutual_only"

    @classmethod
    def strictness_order(cls) -> tuple["RevocationTerms", ...]:
        return (cls.IMMEDIATE, cls.WITH_NOTICE, cls.MUTUAL_ONLY)

    @classmethod
    def stricter(cls, a: "RevocationTerms", b: "RevocationTerms") -> "RevocationTerms":
        order = cls.strictness_order()
        return a if order.index(a) > order.index(b) else b


# ---------------------------------------------------------------------------
# DurationSpec (§3.3)
# ---------------------------------------------------------------------------

class DurationKind(str, Enum):
    ONE_SHOT = "one_shot"
    SESSION = "session"
    STANDING = "standing"


@dataclass(frozen=True)
class DurationSpec:
    kind: DurationKind
    max_actions: int | None = None

    def __post_init__(self) -> None:
        if self.kind == DurationKind.SESSION and self.max_actions is None:
            raise ValueError("max_actions required when kind is 'session'")
        if self.kind != DurationKind.SESSION and self.max_actions is not None:
            raise ValueError(
                f"max_actions must be None for kind={self.kind.value!r}"
            )

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"kind": self.kind.value}
        if self.max_actions is not None:
            d["max_actions"] = self.max_actions
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DurationSpec":
        return cls(
            kind=DurationKind(data["kind"]),
            max_actions=data.get("max_actions"),
        )


# ---------------------------------------------------------------------------
# NegotiationTerms (§3.3)
# ---------------------------------------------------------------------------


class Impasse(Exception):
    """Raised when term resolution cannot produce an agreement."""

    def __init__(self, field: str, initiator_value: Any, responder_value: Any, detail: str = ""):
        self.field = field
        self.initiator_value = initiator_value
        self.responder_value = responder_value
        self.detail = detail
        super().__init__(
            f"Impasse on {field!r}: initiator={initiator_value!r}, "
            f"responder={responder_value!r}"
            + (f" — {detail}" if detail else "")
        )


@dataclass(frozen=True)
class NegotiationTerms:
    rule_strength: RuleStrength | None = None
    consent_level: ConsentLevel | None = None
    evidence_requirements: EvidenceRequirement | None = None
    data_class_handling: dict[str, Handling] | None = None
    action_class_permissions: dict[str, Permission] | None = None
    liability_allocation: LiabilityAllocation | None = None
    duration: DurationSpec | None = None
    revocation_terms: RevocationTerms | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.rule_strength is not None:
            d["rule_strength"] = self.rule_strength.value
        if self.consent_level is not None:
            d["consent_level"] = self.consent_level.value
        if self.evidence_requirements is not None:
            d["evidence_requirements"] = self.evidence_requirements.value
        if self.data_class_handling is not None:
            d["data_class_handling"] = dict(self.data_class_handling)
        if self.action_class_permissions is not None:
            d["action_class_permissions"] = dict(self.action_class_permissions)
        if self.liability_allocation is not None:
            d["liability_allocation"] = self.liability_allocation.value
        if self.duration is not None:
            d["duration"] = self.duration.to_dict()
        if self.revocation_terms is not None:
            d["revocation_terms"] = self.revocation_terms.value
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NegotiationTerms":
        return cls(
            rule_strength=RuleStrength(data["rule_strength"]) if "rule_strength" in data else None,
            consent_level=ConsentLevel(data["consent_level"]) if "consent_level" in data else None,
            evidence_requirements=(
                EvidenceRequirement(data["evidence_requirements"])
                if "evidence_requirements" in data
                else None
            ),
            data_class_handling=(
                {k: Handling(v) for k, v in data["data_class_handling"].items()}
                if "data_class_handling" in data
                else None
            ),
            action_class_permissions=(
                {k: Permission(v) for k, v in data["action_class_permissions"].items()}
                if "action_class_permissions" in data
                else None
            ),
            liability_allocation=(
                LiabilityAllocation(data["liability_allocation"])
                if "liability_allocation" in data
                else None
            ),
            duration=(
                DurationSpec.from_dict(data["duration"])
                if "duration" in data
                else None
            ),
            revocation_terms=(
                RevocationTerms(data["revocation_terms"])
                if "revocation_terms" in data
                else None
            ),
        )


# ---------------------------------------------------------------------------
# Term resolution (§3.3)
# ---------------------------------------------------------------------------

_STRICTER_FN = {
    "rule_strength": RuleStrength.stricter,
    "consent_level": ConsentLevel.stricter,
    "evidence_requirements": EvidenceRequirement.stricter,
    "liability_allocation": LiabilityAllocation.stricter,
    "revocation_terms": RevocationTerms.stricter,
}


def resolve_terms(proposed: NegotiationTerms, counter: NegotiationTerms) -> NegotiationTerms:
    """Resolve proposed terms and a counter-proposal into agreed terms.

    Rules (per design §3.3):
    - Null terms are not contested.
    - When both parties set the same term to different values, the stricter
      value wins (deny-by-default principle).
    - Neither party may be forced to accept a weaker value than their
      opening position.  (Stricter-wins already guarantees this for scalar
      enums, but we also check dict-valued terms.)

    Raises Impasse when resolution cannot produce an agreement.
    """
    return NegotiationTerms(
        rule_strength=_resolve_scalar(
            "rule_strength",
            proposed.rule_strength,
            counter.rule_strength,
            RuleStrength.stricter,
            RuleStrength.strictness_order(),
        ),
        consent_level=_resolve_scalar(
            "consent_level",
            proposed.consent_level,
            counter.consent_level,
            ConsentLevel.stricter,
            ConsentLevel.strictness_order(),
        ),
        evidence_requirements=_resolve_scalar(
            "evidence_requirements",
            proposed.evidence_requirements,
            counter.evidence_requirements,
            EvidenceRequirement.stricter,
            EvidenceRequirement.strictness_order(),
        ),
        data_class_handling=_resolve_dict(
            "data_class_handling",
            proposed.data_class_handling,
            counter.data_class_handling,
            Handling.stricter,
            Handling.strictness_order(),
        ),
        action_class_permissions=_resolve_dict(
            "action_class_permissions",
            proposed.action_class_permissions,
            counter.action_class_permissions,
            Permission.stricter,
            Permission.strictness_order(),
        ),
        liability_allocation=_resolve_scalar(
            "liability_allocation",
            proposed.liability_allocation,
            counter.liability_allocation,
            LiabilityAllocation.stricter,
            LiabilityAllocation.strictness_order(),
        ),
        duration=_resolve_duration(proposed.duration, counter.duration),
        revocation_terms=_resolve_scalar(
            "revocation_terms",
            proposed.revocation_terms,
            counter.revocation_terms,
            RevocationTerms.stricter,
            RevocationTerms.strictness_order(),
        ),
    )


def _resolve_scalar(
    field: str,
    initiator_value: Any,
    responder_value: Any,
    stricter_fn: Any,
    order: tuple[Any, ...],
) -> Any:
    if initiator_value is None and responder_value is None:
        return None
    if initiator_value is None:
        return responder_value
    if responder_value is None:
        return initiator_value
    if initiator_value == responder_value:
        return initiator_value

    resolved = stricter_fn(initiator_value, responder_value)

    # "Neither party may be forced to accept a weaker value than their
    # opening position."  The stricter-wins rule already guarantees this
    # for comparable values (the resolved value is always >= both inputs
    # on the strictness scale).  We still verify the invariant.
    if order.index(resolved) < order.index(initiator_value):  # pragma: no cover — stricter-wins guarantees resolved >= both inputs
        raise Impasse(field, initiator_value, responder_value,
                      f"resolved {resolved.value!r} is weaker than initiator opening {initiator_value.value!r}")
    if order.index(resolved) < order.index(responder_value):  # pragma: no cover — stricter-wins guarantees resolved >= both inputs
        raise Impasse(field, initiator_value, responder_value,
                      f"resolved {resolved.value!r} is weaker than responder opening {responder_value.value!r}")

    return resolved


def _resolve_dict(
    field: str,
    initiator_dict: dict[str, Any] | None,
    responder_dict: dict[str, Any] | None,
    stricter_fn: Any,
    order: tuple[Any, ...],
) -> dict[str, Any] | None:
    if initiator_dict is None and responder_dict is None:
        return None
    if initiator_dict is None:
        return dict(responder_dict) if responder_dict is not None else None
    if responder_dict is None:
        return dict(initiator_dict)

    all_keys = set(initiator_dict.keys()) | set(responder_dict.keys())
    resolved: dict[str, Any] = {}

    for key in sorted(all_keys):
        a = initiator_dict.get(key)
        b = responder_dict.get(key)
        if a is None:
            resolved[key] = b
        elif b is None:
            resolved[key] = a
        elif a == b:
            resolved[key] = a
        else:
            chosen = stricter_fn(a, b)
            if order.index(chosen) < order.index(a):  # pragma: no cover — stricter-wins guarantees chosen >= both inputs
                raise Impasse(field, a, b,
                              f"key={key!r}: resolved {chosen.value!r} is weaker than initiator opening {a.value!r}")
            if order.index(chosen) < order.index(b):  # pragma: no cover — stricter-wins guarantees chosen >= both inputs
                raise Impasse(field, a, b,
                              f"key={key!r}: resolved {chosen.value!r} is weaker than responder opening {b.value!r}")
            resolved[key] = chosen

    return resolved if resolved else None


def _resolve_duration(
    proposed: DurationSpec | None,
    counter: DurationSpec | None,
) -> DurationSpec | None:
    if proposed is None and counter is None:
        return None
    if proposed is None:
        return counter
    if counter is None:
        return proposed
    if proposed == counter:
        return proposed

    # Stricter duration = the one with fewer max_actions, or STANDING is
    # stricter than SESSION, which is stricter than ONE_SHOT.
    kind_order = {DurationKind.ONE_SHOT: 0, DurationKind.SESSION: 1, DurationKind.STANDING: 2}

    proposed_rank = kind_order[proposed.kind]
    counter_rank = kind_order[counter.kind]

    if proposed_rank > counter_rank:
        return proposed
    if counter_rank > proposed_rank:
        return counter

    # Same kind — compare max_actions if SESSION
    if proposed.kind == DurationKind.SESSION:
        # Stricter = fewer actions
        resolved_max = min(proposed.max_actions, counter.max_actions)  # type: ignore[type-var]
        return DurationSpec(kind=DurationKind.SESSION, max_actions=resolved_max)

    return proposed  # pragma: no cover — non-SESSION same-kind durations are always == equal
