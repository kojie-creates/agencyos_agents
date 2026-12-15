"""Rule-based classifier v1 (design §3).

The classifier is a pure function of (intake_signal, packs). Determinism
is a hard contract: identical inputs produce identical regime ordering.

Rule predicates are simple declarative dicts:
    {"field": "<intake_field>", "op": "<eq|in|contains|true|false>",
     "value": <literal>}

`MLClassifierStub.classify(...)` exists as a slot reservation per design §3
secondary-mode line, but is unimplemented in v1 and raises
NotImplementedError when called.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Tuple

from .pack import RegulatoryPack


_SUPPORTED_OPS = {"eq", "in", "contains", "true", "false"}


def _eval_predicate(pred: Dict[str, Any], intake: Dict[str, Any]) -> bool:
    op = pred.get("op")
    if op not in _SUPPORTED_OPS:
        raise ValueError(
            f"Unsupported predicate op {op!r}; supported: {sorted(_SUPPORTED_OPS)}"
        )
    field = pred.get("field")
    if field is None:
        raise ValueError("Predicate missing 'field'")
    actual = intake.get(field)
    if op == "true":
        return bool(actual) is True
    if op == "false":
        return bool(actual) is False
    if op == "eq":
        return actual == pred.get("value")
    if op == "in":
        choices = pred.get("value") or []
        return actual in choices
    if op == "contains":
        value = pred.get("value")
        if actual is None:
            return False
        try:
            return value in actual
        except TypeError:
            return False
    # Unreachable: _SUPPORTED_OPS guard above covers all branches.
    raise AssertionError("unreachable")  # pragma: no cover


class RuleClassifier:
    """Deterministic rule-based classifier."""

    def matches(self, pack: RegulatoryPack, intake: Dict[str, Any]) -> bool:
        """Return True iff every predicate in pack.applicability_rules holds.

        A pack with zero predicates never matches (a pack must declare at
        least one applicability rule to be considered).
        """
        if not pack.applicability_rules:
            return False
        for pred in pack.applicability_rules:
            if not _eval_predicate(pred, intake):
                return False
        return True

    def classify(
        self,
        intake: Dict[str, Any],
        packs: Iterable[RegulatoryPack],
    ) -> List[RegulatoryPack]:
        """Return the deterministic list of matching packs.

        Ordering: by (jurisdiction, regime_family, pack_id) ascending.
        """
        matched: List[RegulatoryPack] = [p for p in packs if self.matches(p, intake)]
        matched.sort(key=lambda p: (p.jurisdiction, p.regime_family, p.pack_id))
        return matched


class MLClassifierStub:
    """Reserved slot for the future ML-hint classifier (design §3).

    v1 contract: any call raises NotImplementedError. The slot exists so
    callers can detect the eventual upgrade path without import churn.
    """

    def classify(
        self,
        intake: Dict[str, Any],
        packs: Iterable[RegulatoryPack],
    ) -> List[Tuple[RegulatoryPack, float]]:
        raise NotImplementedError(
            "ML-hint classifier is reserved but unimplemented in v1 "
            "(see design §3 secondary mode)."
        )
