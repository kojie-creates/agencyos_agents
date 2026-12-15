"""Regulatory Discovery Gate entrypoint (design §2, §8).

Hard contract:
    - The gate NEVER returns an empty regime set silently.
    - If no packs are registered at all -> InsufficientPacksError.
    - If packs are registered but none match -> NoRegimeApplicableError.
    - Otherwise -> DiscoveryResult with at least one regime.

Composition:
    - RuleClassifier: produces deterministic ordered match list.
    - PrecedenceResolver: applies union semantics; delegates strictness
      conflicts to runtime.compliance.jurisdiction_conflict_engine.
    - PackRegistry: source of installed packs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from .classifier import RuleClassifier
from .pack import RegulatoryPack
from .precedence import PrecedenceResolver
from .registry import PackRegistry


class InsufficientPacksError(RuntimeError):
    """No packs are loaded in the registry — gate cannot decide.

    Per design §8, this MUST block intake rather than silently degrade.
    """


class NoRegimeApplicableError(RuntimeError):
    """Packs are loaded but none match the intake.

    Per design §8, empty-by-design is itself an explicit decision that
    must be raised, never returned as a silent empty list.
    """


@dataclass(frozen=True)
class DiscoveryResult:
    regimes: Tuple[str, ...]
    matched_packs: Tuple[RegulatoryPack, ...]

    def to_dict(self) -> dict:
        return {
            "regimes": list(self.regimes),
            "matched_packs": [
                {
                    "pack_id": p.pack_id,
                    "version": str(p.pack_version),
                    "jurisdiction": p.jurisdiction,
                    "regime_family": p.regime_family,
                }
                for p in self.matched_packs
            ],
        }


class RegulatoryDiscoveryGate:
    """In-process Regulatory Discovery Gate (design §2 placement)."""

    def __init__(
        self,
        registry: Optional[PackRegistry] = None,
        classifier: Optional[RuleClassifier] = None,
        precedence: Optional[PrecedenceResolver] = None,
    ) -> None:
        self._registry = registry or PackRegistry()
        self._classifier = classifier or RuleClassifier()
        self._precedence = precedence or PrecedenceResolver()

    @property
    def registry(self) -> PackRegistry:
        return self._registry

    def discover(self, intake_facts: Dict[str, Any]) -> DiscoveryResult:
        if not isinstance(intake_facts, dict):
            raise TypeError("intake_facts must be a dict")

        all_packs = self._registry.all_packs()
        if not all_packs:
            raise InsufficientPacksError(
                "No regulatory packs are loaded. Gate cannot determine "
                "applicable regimes; intake must be blocked (design §8)."
            )

        matched = self._classifier.classify(intake_facts, all_packs)
        if not matched:
            raise NoRegimeApplicableError(
                "Packs are loaded but none matched the intake. This is an "
                "explicit NO_REGIME_APPLICABLE decision (design §8); "
                "callers must surface it, not silently default to empty."
            )

        ordered = self._precedence.order_matched_packs(matched)
        regimes = tuple(p.regime_id() for p in ordered)
        return DiscoveryResult(regimes=regimes, matched_packs=tuple(ordered))
