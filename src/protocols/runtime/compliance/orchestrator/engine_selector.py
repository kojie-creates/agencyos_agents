"""
WQ-UNI-3110 — Three-stage engine selector.

Stages (all three must pass):
  1. Tenant opt-in: framework_id ∈ tenant_config.enabled_frameworks
  2. Jurisdiction match: registry-declared jurisdictions ∩ context.jurisdiction
  3. Engine-level applicability predicate (default `lambda *_: True` if absent)

Selection results are deterministic given identical inputs (same registry +
same predicates).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping, Optional

from src.protocols.runtime.compliance.orchestrator.decision_context import (
    ComplianceDecisionContext,
    TenantComplianceConfig,
)
from src.protocols.runtime.compliance.orchestrator.jurisdiction_registry import (
    jurisdictions_for,
)


# Predicate signature: (decision_payload, domain_tags) -> bool
ApplicabilityPredicate = Callable[[Mapping[str, Any], tuple[str, ...]], bool]


def _always_applicable(_payload: Mapping[str, Any], _tags: tuple[str, ...]) -> bool:
    return True


@dataclass(frozen=True)
class EngineDescriptor:
    """Sibling-of-engine wrapper carrying the orchestrator-facing metadata.

    The orchestrator never reaches into engine internals. It calls
    `evaluate(context)` which returns a `FrameworkDecision`-shaped result
    OR raises. The orchestrator wraps the call (timeout + try/except).
    """

    framework_id: str
    engine_class: str
    evaluate: Callable[[ComplianceDecisionContext], "FrameworkDecisionLike"]
    predicate: ApplicabilityPredicate = field(default=_always_applicable)


# Loose protocol: anything with .verdict + .framework_id + .engine_class
# (we keep this duck-typed to avoid a hard dep)
FrameworkDecisionLike = Any


class EngineSelector:
    """Three-stage filter producing the engines that will run for a decision."""

    def __init__(self, descriptors: Iterable[EngineDescriptor]) -> None:
        self._descriptors: tuple[EngineDescriptor, ...] = tuple(descriptors)

    def select(
        self,
        *,
        context: ComplianceDecisionContext,
        tenant_config: TenantComplianceConfig,
    ) -> tuple[EngineDescriptor, ...]:
        """Return descriptors that pass all three filter stages."""
        selected: list[EngineDescriptor] = []
        for descriptor in self._descriptors:
            # Stage 1 — tenant opt-in
            if descriptor.framework_id not in tenant_config.enabled_frameworks:
                continue
            # Stage 2 — jurisdiction intersect
            registered = jurisdictions_for(descriptor.framework_id)
            if not context.jurisdiction or context.jurisdiction not in registered:
                continue
            # Stage 3 — engine-level applicability predicate
            try:
                if not descriptor.predicate(context.decision_payload, context.domain_tags):
                    continue
            except Exception:
                # Predicate failure ⇒ treat as not-applicable (NOT engine error).
                # Engine error semantics only trigger when the engine itself
                # raises during evaluate(), per design §5.
                continue
            selected.append(descriptor)
        return tuple(selected)
