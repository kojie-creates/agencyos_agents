"""
Policy-to-Decision Binding Schema — WQ-265.

Defines PolicyControlMapping: the atomic unit that links a single rule evaluation
to the policy that owns it and the framework control(s) it satisfies.

Design constraints:
    - Frozen dataclass — immutable after construction.
    - Serialisable to plain dict via dataclasses.asdict() for JSONL trace log.
    - control_references is a tuple (hashable) of ControlReference items, one per
      (framework, control_id) pair. A rule may satisfy multiple controls across
      multiple frameworks.
    - policy_id and policy_version mirror the rule_id / version fields in
      context/governance/rule_framework_mappings.json — they do not introduce a
      new naming scheme.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class ControlReference:
    """
    A single framework-control pair.

    Fields:
        framework:  Framework identifier (e.g. "EU-AI-ACT", "NIST-AI-RMF").
        control_id: Framework-specific control identifier
                    (e.g. "EU-AIA-ART-9", "NIST-AI-RMF-3.1").
    """

    framework: str
    control_id: str


@dataclass(frozen=True)
class PolicyControlMapping:
    """
    Links a runtime rule evaluation to its originating policy and framework controls.

    Fields:
        rule_id:             Governance rule identifier (e.g. "GOV-R004").
                             Matches rule_id in context/governance/rules/ and
                             rule_framework_mappings.json.
        policy_id:           Human-readable policy name or identifier sourced from
                             the governance rule definition. Defaults to rule_id when
                             no explicit policy_id is defined on the rule.
        policy_version:      Semver string of the rule version at evaluation time
                             (e.g. "1.0.0"). Sourced from RuleVersionStore.
        control_references:  Tuple of ControlReference, one per (framework, control_id)
                             pair in the governance mapping. Empty tuple is valid only
                             when no mappings exist for this rule_id; Engineering must
                             log a warning in that case.
        mapped_at:           ISO8601 UTC timestamp of when this mapping was resolved
                             (i.e. when the registry lookup ran), not when the mapping
                             was authored.
    """

    rule_id: str
    policy_id: str
    policy_version: str
    control_references: Tuple[ControlReference, ...]
    mapped_at: str

    def to_dict(self) -> dict:
        """
        Return a plain dict safe for JSON serialisation.

        control_references is expanded to a list of dicts so it survives
        json.dumps without a custom encoder.
        """
        return {
            "rule_id": self.rule_id,
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "control_references": [
                {"framework": cr.framework, "control_id": cr.control_id}
                for cr in self.control_references
            ],
            "mapped_at": self.mapped_at,
        }
