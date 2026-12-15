"""
Impact Detector — WQ-258.

Detects rules whose framework_tags or constraints reference an updated
regulatory framework, flagging them as impacted.

Integrates with the existing rule_engine registry without modifying it.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .regulatory_framework import RegulatoryFrameworkStore


@dataclass(frozen=True)
class ImpactedRule:
    """A rule that is impacted by an update to a regulatory framework."""
    rule_id: str
    framework_id: str
    reason: str


def detect_impacted_rules(
    framework_id: str,
    store: RegulatoryFrameworkStore,
    rules_registry: dict[str, Any],
) -> list[ImpactedRule]:
    """
    Identify rules impacted by an update to the given framework.

    Checks each rule in rules_registry for references to framework_id in:
      - rule.framework_tags  (list[str] or set[str], if present)
      - rule.source_governance (str, if it contains the framework_id)
      - rule.condition.metadata values (any str containing framework_id)

    Args:
        framework_id: The ID of the updated regulatory framework.
        store: RegulatoryFrameworkStore (used to confirm framework exists).
        rules_registry: dict mapping rule_id -> Rule (from rule_engine.registry).

    Returns:
        List of ImpactedRule entries, one per matched rule.
    """
    framework = store.get_current(framework_id)
    if framework is None:
        return []

    impacted: list[ImpactedRule] = []

    for rule_id, rule in rules_registry.items():
        reasons: list[str] = []

        # Check framework_tags attribute
        framework_tags = getattr(rule, "framework_tags", None)
        if framework_tags:
            if isinstance(framework_tags, (list, set, tuple)):
                if framework_id in framework_tags:
                    reasons.append(f"framework_tags references '{framework_id}'")
            elif isinstance(framework_tags, str) and framework_id in framework_tags:
                reasons.append(f"framework_tags contains '{framework_id}'")

        # Check source_governance
        source_governance = getattr(rule, "source_governance", None)
        if isinstance(source_governance, str) and framework_id in source_governance:
            reasons.append(f"source_governance references '{framework_id}'")

        # Check condition.metadata values
        condition = getattr(rule, "condition", None)
        if condition is not None:
            metadata = getattr(condition, "metadata", None)
            if isinstance(metadata, dict):
                for k, v in metadata.items():
                    if isinstance(v, str) and framework_id in v:
                        reasons.append(
                            f"condition.metadata['{k}'] references '{framework_id}'"
                        )

        if reasons:
            impacted.append(
                ImpactedRule(
                    rule_id=rule_id,
                    framework_id=framework_id,
                    reason="; ".join(reasons),
                )
            )

    return impacted
